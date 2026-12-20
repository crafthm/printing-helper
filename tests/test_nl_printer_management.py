"""Tests for NL printer management: fingerprint, discover, search, alias, default scope."""

import json
from pathlib import Path

import pytest

import detect
import discover
import fingerprint
import ph
import registry
import system_default


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def _snapshot(path: Path) -> dict:
    if not path.exists():
        return {}
    return {str(p.relative_to(path)): p.read_bytes()
            for p in sorted(path.rglob("*")) if p.is_file()}


LJ1020_QUEUES = [
    ("Hewlett-Packard-HP-LaserJet-1020", "usb://HP/LaserJet%201020?serial=FN2E7D0"),
    ("HP-LaserJet-1020", "usb://HP/LaserJet%201020?serial=FN2E7D0"),
    ("HP_LaserJet_1020", "hp:/usb/HP_LaserJet_1020?serial=FN2E7D0"),
]
SOCKET_QUEUE = ("xiaobai-1020", "socket://192.168.1.42:9100")
PPD_ZJS = {"NickName": "HP LaserJet 1020 Foomatic/foo2zjs-z1",
           "FoomaticRIPCommandLine": "foo2zjs-wrapper", "filters": []}


def _fake_local_cups():
    return [{"queue": q, "uri": u, "state": "idle. enabled",
             "transport": "cups"}
            for q, u in [*LJ1020_QUEUES, SOCKET_QUEUE]]


@pytest.fixture
def fake_system(monkeypatch):
    """Mock lpstat/lpoptions/ippfind and PPD reads; record lpoptions writes."""
    calls = {"lpoptions": [], "ippfind": []}

    monkeypatch.setattr(discover, "local_cups", _fake_local_cups)

    def fake_network(timeout=5.0):
        calls["ippfind"].append(timeout)
        return []

    monkeypatch.setattr(discover, "discover_network", fake_network)

    def fake_read_ppd(queue):
        return dict(PPD_ZJS) if queue == "HP-LaserJet-1020" else None

    monkeypatch.setattr(detect, "read_ppd", fake_read_ppd)
    monkeypatch.setattr(discover, "probe_queue",
                        lambda queue, *a, **k: {"ok": True, "media": ["A4"],
                                               "duplex": False, "color": None,
                                               "resolution": [], "options": {}})
    monkeypatch.setattr(discover, "probe_socket",
                        lambda host, port, timeout=3.0: {"ok": True, "reachable": True,
                                                         "host": host, "port": port})

    state = {"queue": "xiaobai-1020", "fail": False}

    def fake_run(cmd, timeout=8.0):
        if cmd[0] == "lpstat" and cmd[1:] == ["-d"]:
            if state["queue"]:
                return 0, f"system default destination: {state['queue']}\n", ""
            return 0, "no system default destination\n", ""
        if cmd[0] == "lpoptions":
            calls["lpoptions"].append(list(cmd))
            if state["fail"]:
                return 1, "", "lpoptions: Forbidden"
            state["queue"] = cmd[2]
            return 0, "", ""
        return 127, "", "not found"

    monkeypatch.setattr(system_default, "_run", fake_run)
    return calls, state


# ----------------------------------------------------------------- p0-1 unit

def test_derive_fingerprint_variants():
    a = fingerprint.derive_fingerprint("usb://HP/LaserJet%201020?serial=FN2E7D0")
    b = fingerprint.derive_fingerprint("hp:/usb/HP_LaserJet_1020?serial=FN2E7D0")
    assert a["fingerprint"] == b["fingerprint"] == "usb:HP:LaserJet1020:FN2E7D0"
    assert fingerprint.device_id(a["fingerprint"]) == "dev-fn2e7d0"

    net = fingerprint.derive_fingerprint("socket://192.168.1.42:9100")
    assert net["fingerprint"] == "net:192.168.1.42:9100"

    q = fingerprint.derive_fingerprint(queue="Office")
    assert q["fingerprint"] == "queue:Office"

    idf = fingerprint.derive_fingerprint(
        "usb://Brother/HL-2270?serial=SERN:E123&MFG:Brother&MDL:Brother%20HL-2270")
    assert idf["fingerprint"] == "usb:Brother:HL2270:E123"
    idf2 = fingerprint.derive_fingerprint(
        "ipp://10.0.0.5/ipp/print", identity={"device_id": "MFG:Brother;MDL:HL-2270;SERN:E123"})
    assert idf2["fingerprint"] == "usb:Brother:HL2270:E123"


def test_group_physical_devices():
    local = _fake_local_cups()
    groups = fingerprint.group_physical_devices(local, [])
    assert len(groups) == 2
    lj = next(g for g in groups if g["fingerprint"].startswith("usb:"))
    assert lj["id"] == "dev-fn2e7d0"
    assert len(lj["queues"]) == 3
    assert lj["preferred_queue"] == "HP-LaserJet-1020"
    assert lj["model"] == "HP LaserJet 1020"
    socket_group = next(g for g in groups if g["fingerprint"].startswith("net:"))
    assert socket_group["preferred_queue"] == "xiaobai-1020"


# ------------------------------------------------------------ p0-2 discover

def test_discover_enhanced_fields(data_dir, fake_system, capsys):
    assert ph.main(["printer", "discover", "--json"]) == 0
    payload = _json(capsys)
    assert len(payload["physical_devices"]) == 2
    assert len(payload["local"]) == 4
    by_queue = {item["queue"]: item for item in payload["local"]}
    lj = by_queue["HP-LaserJet-1020"]
    assert lj["status"] == "new" and lj["registered_as"] is None
    assert lj["fingerprint"] == "usb:HP:LaserJet1020:FN2E7D0"
    assert lj["suggested_add"]["raw_format"] == "zjs"
    assert lj["suggested_add"]["slot"] == "cups-hp-laserjet-1020"
    assert "--queue" in lj["suggested_add"]["args"]
    assert lj["suggested_add"]["confidence"] >= 0.99
    # old fields preserved
    assert {"queue", "uri", "state", "transport"} <= set(lj)
    assert payload["network"] == [] and payload["warnings"] == []


def test_discover_no_network_and_timeout(data_dir, fake_system, capsys):
    calls, _ = fake_system
    assert ph.main(["printer", "discover", "--no-network", "--timeout", "2", "--json"]) == 0
    _json(capsys)
    assert calls["ippfind"] == []
    assert ph.main(["printer", "discover", "--timeout", "3", "--json"]) == 0
    _json(capsys)
    assert calls["ippfind"] == [3.0]


def test_discover_registered_status(data_dir, fake_system, capsys):
    data = registry.load_printers()
    registry.add_printer(data, aliases=["楼下"], transport="cups", queue="HP-LaserJet-1020",
                         uri="usb://HP/LaserJet%201020?serial=FN2E7D0")
    assert ph.main(["printer", "discover", "--no-network", "--json"]) == 0
    payload = _json(capsys)
    by_queue = {item["queue"]: item for item in payload["local"]}
    assert by_queue["HP-LaserJet-1020"]["status"] == "registered"
    assert by_queue["HP-LaserJet-1020"]["registered_as"] == "cups-hp-laserjet-1020"


# -------------------------------------------------------------- p0-3 search

SEARCH_KEYS = {"ok", "query", "filters", "chosen", "matches", "physical_devices",
               "stale", "reason", "warnings"}


def test_printer_search_basic_and_readonly(data_dir, fake_system, capsys):
    before = _snapshot(data_dir)
    assert ph.main(["printer", "search", "--no-network", "--json"]) == 0
    payload = _json(capsys)
    assert SEARCH_KEYS <= set(payload)
    assert len(payload["matches"]) == 4
    assert payload["chosen"] is None  # multiple candidates -> never guess
    assert _snapshot(data_dir) == before

    assert ph.main(["printer", "search", "--query", "USB", "--no-network", "--json"]) == 0
    payload = _json(capsys)
    assert len(payload["matches"]) == 3
    assert payload["chosen"] is None

    assert ph.main(["printer", "search", "--query", "FN2E7D0", "--transport", "cups",
                    "--stream", "zjs", "--status", "new", "--no-network", "--json"]) == 0
    payload = _json(capsys)
    assert [m["queue"] for m in payload["matches"]] == ["HP-LaserJet-1020", "HP_LaserJet_1020"]
    assert payload["chosen"] is None  # still ambiguous: two queues share the serial

    assert ph.main(["printer", "search", "--query", "HP-LaserJet-1020", "--transport",
                    "cups", "--stream", "zjs", "--status", "new", "--no-network",
                    "--json"]) == 0
    payload = _json(capsys)
    assert [m["queue"] for m in payload["matches"]] == ["HP-LaserJet-1020"]
    assert payload["chosen"] == "usb:HP:LaserJet1020:FN2E7D0"


def test_printer_search_status_and_stale(data_dir, fake_system, capsys):
    data = registry.load_printers()
    registry.add_printer(data, aliases=["幽灵"], transport="cups", queue="Ghost-Queue")
    registry.add_printer(data, aliases=["书房"], transport="cups", queue="HP-LaserJet-1020",
                         uri="usb://HP/LaserJet%201020?serial=FN2E7D0")
    assert ph.main(["printer", "search", "--status", "registered", "--no-network",
                    "--json"]) == 0
    payload = _json(capsys)
    assert all(m["status"] == "registered" for m in payload["matches"])
    assert [m["queue"] for m in payload["matches"]] == [
        "Hewlett-Packard-HP-LaserJet-1020", "HP-LaserJet-1020", "HP_LaserJet_1020"]
    assert {m["registered_as"] for m in payload["matches"]} == {"cups-hp-laserjet-1020"}
    assert ph.main(["printer", "search", "--status", "stale", "--no-network", "--json"]) == 0
    payload = _json(capsys)
    assert [s["slot"] for s in payload["stale"]] == ["cups-ghost-queue"]
    # not found is never an error
    assert ph.main(["printer", "search", "--query", "火星", "--no-network", "--json"]) == 0
    payload = _json(capsys)
    assert payload["chosen"] is None and payload["reason"]


def test_printer_search_network_candidates(data_dir, fake_system, capsys, monkeypatch):
    monkeypatch.setattr(discover, "discover_network",
                        lambda timeout=5.0: [{"uri": "ipp://192.168.1.50:631/ipp/print",
                                              "name": "Office", "source": "avahi"}])
    assert ph.main(["printer", "search", "--network", "--transport", "ipp", "--json"]) == 0
    payload = _json(capsys)
    assert len(payload["matches"]) == 1
    assert payload["matches"][0]["transport"] == "ipp"


# -------------------------------------------------------------- p1-1 dry-run

def test_dry_run_never_writes(data_dir, fake_system, capsys):
    data = registry.load_printers()
    registry.add_printer(data, aliases=["办公室"], transport="socket",
                         host="192.168.1.42", port=9100)
    before = _snapshot(data_dir)
    assert ph.main(["printer", "add", "--alias", "新机", "--uri",
                    "socket://192.168.2.2:9100", "--dry-run", "--json"]) == 0
    payload = _json(capsys)
    assert payload["dry_run"] is True and payload["action"] == "setup"
    assert "--dry-run" not in payload["confirm_command"]
    assert "printers.json" in payload["would_write"]
    assert ph.main(["printer", "alias", "办公室", "--add", "书房", "--dry-run", "--json"]) == 0
    payload = _json(capsys)
    assert payload["would_write"]["printers.json"]["net-192-168-1-42"]["aliases"]
    assert ph.main(["printer", "default", "办公室", "--scope", "both", "--dry-run",
                    "--json"]) == 0
    payload = _json(capsys)
    assert payload["action"] == "default"
    assert _snapshot(data_dir) == before


# -------------------------------------------------------------- p1-2 alias

def test_printer_alias_add_remove_conflict(data_dir, fake_system, capsys):
    data = registry.load_printers()
    registry.add_printer(data, aliases=["办公室"], transport="socket",
                         host="192.168.1.42", port=9100)
    registry.add_printer(data, aliases=["楼下"], transport="cups", queue="HP-LaserJet-1020")
    assert ph.main(["printer", "alias", "办公室", "--add", "书房", "--json"]) == 0
    assert _json(capsys)["aliases"][-1] == "书房"
    assert ph.main(["printer", "resolve", "书房", "--json"]) == 0
    assert _json(capsys)["chosen"] == "net-192-168-1-42"

    before = registry._printers_path().read_bytes()
    assert ph.main(["printer", "alias", "楼下", "--add", "书房", "--json"]) == 4
    payload = _json(capsys)
    assert payload["conflicts"] == [{"alias": "书房", "slot": "net-192-168-1-42"}]
    assert registry._printers_path().read_bytes() == before

    assert ph.main(["printer", "alias", "办公室", "--remove", "书房", "--json"]) == 0
    assert "书房" not in _json(capsys)["aliases"]
    assert ph.main(["printer", "alias", "办公室", "--remove", "不存在", "--json"]) == 0
    assert any("不存在" in w for w in _json(capsys)["warnings"])
    assert ph.main(["printer", "alias", "办公室", "--remove", "net-192-168-1-42",
                    "--json"]) == 2
    capsys.readouterr()


# ----------------------------------------------------------- p1-3 add enhance

def test_add_from_discovery_dry_run_then_execute(data_dir, fake_system, capsys):
    assert ph.main(["printer", "add", "--from-discovery", "HP-LaserJet-1020",
                    "--alias", "书房", "--no-default", "--dry-run", "--json"]) == 0
    payload = _json(capsys)
    assert payload["dry_run"] is True
    entry = payload["would_write"]["printers.json"]["cups-hp-laserjet-1020"]
    assert entry["raw_format"] == "zjs"
    assert "书房" in entry["aliases"]
    assert not registry._printers_path().exists()

    assert ph.main(["printer", "add", "--from-discovery", "HP-LaserJet-1020",
                    "--alias", "书房", "--no-default", "--json"]) == 0
    payload = _json(capsys)
    assert payload["slot"] == "cups-hp-laserjet-1020"
    assert payload["printer"]["raw_format"] == "zjs"
    assert payload["auto_default"] is False
    assert registry.load_printers()["default"] is None
    assert ph.main(["printer", "resolve", "书房", "--json"]) == 0
    assert _json(capsys)["chosen"] == "cups-hp-laserjet-1020"

    # idempotent update: no duplicate entry, and dry-run shows field diff
    assert ph.main(["printer", "add", "--from-discovery", "HP-LaserJet-1020",
                    "--alias", "新书房", "--no-default", "--dry-run", "--json"]) == 0
    payload = _json(capsys)
    assert payload["new_entry"] is False
    assert "aliases" in payload["changed"]
    assert len(registry.load_printers()["printers"]) == 1


def test_add_from_discovery_unknown(data_dir, fake_system, capsys):
    assert ph.main(["printer", "add", "--from-discovery", "nope", "--json"]) == 4
    payload = _json(capsys)
    assert payload["available"]


def test_add_auto_default_flag(data_dir, fake_system, capsys):
    assert ph.main(["printer", "add", "--alias", "办公室", "--uri",
                    "socket://192.168.1.42:9100", "--json"]) == 0
    assert _json(capsys)["auto_default"] is True


# ------------------------------------------------------------------ p1-4 audit

def test_setup_alias_default_audited(data_dir, fake_system, capsys):
    assert ph.main(["printer", "add", "--alias", "办公室", "--uri",
                    "socket://192.168.1.42:9100", "--json"]) == 0
    capsys.readouterr()
    assert ph.main(["printer", "add", "--alias", "楼下", "--queue", "HP-LaserJet-1020",
                    "--json"]) == 0
    capsys.readouterr()
    assert ph.main(["printer", "alias", "办公室", "--add", "书房", "--json"]) == 0
    capsys.readouterr()
    assert ph.main(["printer", "default", "楼下", "--scope", "both", "--json"]) == 0
    capsys.readouterr()
    records = [r for r in json.loads((data_dir / "jobs.jsonl").read_text().splitlines()
                                     and "[" + ",".join((data_dir / "jobs.jsonl")
                                                        .read_text().splitlines()) + "]")
               if r.get("action") in {"setup", "alias", "default"}]
    actions = [r["action"] for r in records]
    assert actions == ["setup", "setup", "alias", "default"]
    assert all("before" in r and "after" in r and r["dry_run"] is False for r in records)
    assert records[-1]["scope"] == "both"
    assert ph.main(["jobs", "--json"]) == 0
    assert len(_json(capsys)["jobs"]) >= 4
    assert ph.main(["jobs"]) == 0
    assert "default" in capsys.readouterr().out


# ------------------------------------------------------- p2-1 / p2-3 default

def test_default_scope_syncs_system(data_dir, fake_system, capsys):
    calls, state = fake_system
    data = registry.load_printers()
    registry.add_printer(data, aliases=["书房"], transport="cups", queue="HP-LaserJet-1020",
                         uri="usb://HP/LaserJet%201020?serial=FN2E7D0")
    registry.add_printer(data, aliases=["小白"], transport="cups", queue="xiaobai-1020",
                         uri="socket://192.168.1.42:9100")
    state["queue"] = "xiaobai-1020"

    assert ph.main(["printer", "default", "书房", "--scope", "both", "--json"]) == 0
    payload = _json(capsys)
    assert payload["consistent"] is True
    assert payload["scope"] == "both"
    assert calls["lpoptions"] == [["lpoptions", "-d", "HP-LaserJet-1020"]]
    assert registry.load_printers()["default"] == "cups-hp-laserjet-1020"
    assert registry.load_printers()["printers"]["cups-hp-laserjet-1020"]["default_scope"] == "both"

    calls["lpoptions"].clear()
    assert ph.main(["printer", "default", "小白", "--scope", "registry", "--json"]) == 0
    _json(capsys)
    assert calls["lpoptions"] == []
    assert registry.load_printers()["default"] == "cups-xiaobai-1020"

    assert ph.main(["printer", "default", "书房", "--scope", "system", "--json"]) == 0
    _json(capsys)
    assert calls["lpoptions"] == [["lpoptions", "-d", "HP-LaserJet-1020"]]
    assert registry.load_printers()["default"] == "cups-xiaobai-1020"


def test_default_both_system_failure_keeps_registry(data_dir, fake_system, capsys):
    _, state = fake_system
    data = registry.load_printers()
    registry.add_printer(data, aliases=["书房"], transport="cups", queue="HP-LaserJet-1020")
    state["fail"] = True
    assert ph.main(["printer", "default", "书房", "--scope", "both", "--json"]) == 0
    payload = _json(capsys)
    assert payload["consistent"] is False
    assert any("lpoptions -d HP-LaserJet-1020" in w for w in payload["warnings"])
    assert registry.load_printers()["default"] == "cups-hp-laserjet-1020"


def test_default_socket_degrades_to_registry(data_dir, fake_system, capsys):
    calls, _ = fake_system
    data = registry.load_printers()
    registry.add_printer(data, aliases=["办公室"], transport="socket",
                         host="192.168.9.9", port=9100)
    assert ph.main(["printer", "default", "办公室", "--scope", "both", "--json"]) == 0
    payload = _json(capsys)
    assert payload["scope"] == "registry"
    assert payload["warnings"] and "lpadmin" in payload["warnings"][0]
    assert calls["lpoptions"] == []


def test_default_show_consistent_and_mismatch(data_dir, fake_system, capsys):
    data = registry.load_printers()
    registry.add_printer(data, aliases=["书房"], transport="cups", queue="HP-LaserJet-1020")
    registry.add_printer(data, aliases=["小白"], transport="cups", queue="xiaobai-1020")
    assert ph.main(["printer", "default", "书房", "--scope", "registry", "--json"]) == 0
    capsys.readouterr()
    assert ph.main(["printer", "default", "--show", "--json"]) == 0
    payload = _json(capsys)
    assert payload["registry_default"] == "cups-hp-laserjet-1020"
    assert payload["system_default"] == "xiaobai-1020"
    assert payload["consistent"] is False
    assert "xiaobai-1020 --scope registry" in payload["recommendation"]
    assert registry.load_printers()["default"] == "cups-hp-laserjet-1020"  # not auto-aligned


def test_default_requires_reference_or_show(data_dir, fake_system, capsys):
    assert ph.main(["printer", "default", "--json"]) == 2
    capsys.readouterr()


def test_default_show_lpstat_unavailable(data_dir, capsys, monkeypatch):
    monkeypatch.setattr(system_default, "_run", lambda cmd, timeout=8.0: (127, "", "lpstat 未安装"))
    data = registry.load_printers()
    registry.add_printer(data, aliases=["书房"], transport="cups", queue="HP-LaserJet-1020")
    assert ph.main(["printer", "default", "--show", "--json"]) == 0
    payload = _json(capsys)
    assert payload["system_default"] is None
    assert payload["warnings"]


def test_add_default_equals_default_both(data_dir, fake_system, capsys):
    calls, _ = fake_system
    assert ph.main(["printer", "add", "--alias", "书房", "--queue", "HP-LaserJet-1020",
                    "--default-scope", "both", "--default", "--json"]) == 0
    payload = _json(capsys)
    assert calls["lpoptions"] == [["lpoptions", "-d", "HP-LaserJet-1020"]]
    assert "consistent" not in payload
    reloaded = registry.load_printers()
    assert reloaded["default"] == "cups-hp-laserjet-1020"


# --------------------------------------------------------- p2-2 schema v3

def test_schema_v3_migration_in_memory(data_dir):
    old = {"version": 1, "default": "net-1-2-3-4", "printers": {
        "net-1-2-3-4": {"aliases": ["net-1-2-3-4"], "transport": "socket",
                        "host": "1.2.3.4", "port": 9100, "uri": "socket://1.2.3.4:9100",
                        "queue": None, "model": None, "location": None, "paper": "A4",
                        "raw_format": "pdf"}}}
    path = data_dir / "printers.json"
    path.write_text(json.dumps(old), "utf-8")
    before = path.read_bytes()
    loaded = registry.load_printers()
    assert loaded["schema_version"] == 3
    entry = loaded["printers"]["net-1-2-3-4"]
    assert entry["fingerprint"] == "net:1.2.3.4:9100"
    assert entry["physical_device"].startswith("dev-")
    assert path.read_bytes() == before  # migration is memory-only

    registry.add_printer(loaded, aliases=["新"], transport="socket", host="9.9.9.9")
    saved = json.loads(path.read_text("utf-8"))
    assert saved["printers"]["net-1-2-3-4"]["fingerprint"] == "net:1.2.3.4:9100"
