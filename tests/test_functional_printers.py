"""Functional tests for printer registration, discovery/search, aliases and defaults.

No test in this module contacts a real printer, CUPS server or network device.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import discover
import ph
import registry
import system_default

pytestmark = [pytest.mark.functional, pytest.mark.no_print]


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def _snapshot(root: Path) -> dict:
    if not root.exists():
        return {}
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _canned_discovery(*, new_queue: str = "HP-LaserJet-1020"):
    return {
        "local": [
            {
                "queue": new_queue,
                "uri": "usb://HP/LaserJet%201020?serial=FN2E7D0",
                "fingerprint": "usb:HP:LaserJet1020:FN2E7D0",
                "physical_device": "dev-fn2e7d0",
                "status": "new",
                "registered_as": None,
                "suggested_add": {
                    "slot": "cups-hp-laserjet-1020",
                    "raw_format": "zjs",
                    "evidence": "PPD=foo2zjs",
                },
            },
            {
                "queue": "Office-New",
                "uri": "socket://10.0.0.20:9100",
                "fingerprint": "net:10.0.0.20:9100",
                "physical_device": "dev-net",
                "status": "new",
                "registered_as": None,
                "suggested_add": {"slot": "office-new", "raw_format": "pdf"},
            },
        ],
        "network": [
            {"uri": "ipp://10.0.0.30/ipp/print", "name": "Network IPP"},
        ],
        "physical_devices": [
            {"id": "dev-fn2e7d0", "queues": [new_queue]},
        ],
        "warnings": [],
    }


# ----------------------------------------------------------- PR: registration

def test_pr01_pr04_socket_register_list_and_resolve(ph_cli, capsys):
    assert ph_cli("printer", "add", "--uri", "socket://10.0.0.9:9100",
                  "--alias", "测试打印机", "--no-default", "--json") == 0
    added = _json(capsys)
    slot = added["slot"]
    assert added["printer"]["transport"] == "socket"
    assert "测试打印机" in added["printer"]["aliases"]

    assert ph_cli("printer", "list", "--json") == 0
    listing = _json(capsys)
    assert slot in {item["slot"] for item in listing["printers"]}

    assert ph_cli("printer", "resolve", "测试打印机", "--json") == 0
    assert _json(capsys)["chosen"] == slot


def test_pr02_pr03_cups_and_remote_cups_registration(ph_cli, capsys):
    assert ph_cli("printer", "add", "--queue", "Test-Queue", "--alias", "本机队列",
                  "--raw-format", "pdf", "--no-default", "--json") == 0
    local = _json(capsys)
    assert local["printer"]["transport"] == "cups"
    assert local["printer"]["queue"] == "Test-Queue"

    assert ph_cli("printer", "add", "--transport", "cups-remote",
                  "--host", "10.0.0.5", "--port", "631", "--queue", "Remote-Queue",
                  "--alias", "远端队列", "--raw-format", "pdf", "--no-default",
                  "--json") == 0
    remote = _json(capsys)
    assert remote["printer"]["transport"] == "cups-remote"
    assert remote["printer"]["queue"] == "Remote-Queue"


def test_pr05_ambiguous_reference_lists_candidates(ph_cli, capsys):
    assert ph_cli("printer", "add", "--uri", "socket://10.0.0.10:9100",
                  "--alias", "办公室-分部", "--no-default", "--json") == 0
    capsys.readouterr()
    assert ph_cli("printer", "resolve", "办公", "--json") == 0
    payload = _json(capsys)
    assert payload["chosen"] is None
    assert len(payload["matches"]) >= 2
    assert "多个候选" in payload["reason"]


def test_pr06_last_and_default_resolution(ph_cli, fake_send, capsys, sample_pdf):
    assert ph_cli("printer", "add", "--uri", "socket://10.0.0.11:9100",
                  "--alias", "书房", "--no-default", "--json") == 0
    added = _json(capsys)
    study = added["slot"]
    assert ph_cli("printer", "default", "书房", "--scope", "registry", "--json") == 0
    capsys.readouterr()

    assert ph_cli("printer", "resolve", "默认", "--json") == 0
    assert _json(capsys)["chosen"] == study

    assert ph_cli("run", str(sample_pdf), "--printer", "书房", "--yes", "--json") == 0
    capsys.readouterr()
    assert fake_send and fake_send[-1]["printer"]["queue"] is None

    assert ph_cli("printer", "resolve", "上次", "--json") == 0
    assert _json(capsys)["chosen"] == study


def test_pr07_remove_printer(ph_cli, capsys):
    assert ph_cli("printer", "remove", "办公室", "--json") == 0
    removed = _json(capsys)
    assert removed["removed"]
    assert ph_cli("printer", "resolve", "办公室", "--json") == 0
    assert _json(capsys)["chosen"] is None


def test_pr09_unknown_printer_does_not_create_job(ph_cli, data_dir, capsys, sample_pdf):
    assert ph_cli("plan", str(sample_pdf), "--printer", "火星打印机", "--json") == 4
    payload = _json(capsys)
    assert payload["ok"] is False
    assert not (data_dir / "jobs").exists()


# ------------------------------------------------------------- SR: discovery

def test_sr01_sr02_search_is_readonly_and_queries(ph_cli, data_dir, capsys, monkeypatch):
    monkeypatch.setattr(discover, "discover", lambda **kwargs: _canned_discovery())
    monkeypatch.setattr(ph.discover, "discover", lambda **kwargs: _canned_discovery())
    before = _snapshot(data_dir)
    assert ph_cli("printer", "search", "--query", "HP", "--json") == 0
    payload = _json(capsys)
    assert payload["matches"]
    assert all("HP" in item["name"] or "HP" in (item["queue"] or "") for item in payload["matches"])
    assert _snapshot(data_dir) == before


def test_sr03_sr04_sr05_search_filters(ph_cli, capsys, monkeypatch):
    def fake_search(**kwargs):
        result = _canned_discovery()
        result["local"][1]["suggested_add"]["raw_format"] = "zjs"
        if not kwargs.get("network", True):
            result["network"] = []
        return result

    monkeypatch.setattr(discover, "discover", fake_search)
    monkeypatch.setattr(ph.discover, "discover", fake_search)

    assert ph_cli("printer", "search", "--local", "--json") == 0
    local = _json(capsys)
    assert all(item["transport"] == "cups" for item in local["matches"])

    assert ph_cli("printer", "search", "--status", "new", "--json") == 0
    new = _json(capsys)
    assert all(item["status"] == "new" for item in new["matches"])

    assert ph_cli("printer", "search", "--stream", "zjs", "--local", "--json") == 0
    zjs = _json(capsys)
    assert zjs["matches"] and all(item["preferred_stream"] == "zjs" for item in zjs["matches"])

    assert ph_cli("printer", "search", "--reachable", "--json") == 0
    reachable = _json(capsys)
    assert all(item["reachable"] for item in reachable["matches"])


def test_sr06_sr09_search_reports_warnings_and_no_network(ph_cli, capsys, monkeypatch):
    called = {}

    def fake_search(**kwargs):
        called.update(kwargs)
        result = _canned_discovery()
        result["warnings"] = ["network discovery timed out"]
        return result

    monkeypatch.setattr(discover, "discover", fake_search)
    monkeypatch.setattr(ph.discover, "discover", fake_search)
    assert ph_cli("printer", "search", "--no-network", "--json") == 0
    payload = _json(capsys)
    assert called["network"] is False
    assert payload["warnings"] == ["network discovery timed out"]


def test_sr07_add_from_discovery_dry_run_then_confirm(ph_cli, capsys, monkeypatch):
    monkeypatch.setattr(discover, "discover", lambda **kwargs: _canned_discovery())
    monkeypatch.setattr(ph.discover, "discover", lambda **kwargs: _canned_discovery())

    assert ph_cli("printer", "add", "--from-discovery", "HP-LaserJet-1020",
                  "--alias", "书房", "--no-default", "--dry-run", "--json") == 0
    preview = _json(capsys)
    assert preview["dry_run"] is True
    assert "printers.json" in preview["would_write"]

    assert ph_cli("printer", "add", "--from-discovery", "HP-LaserJet-1020",
                  "--alias", "书房", "--no-default", "--json") == 0
    added = _json(capsys)
    assert added["printer"]["queue"] == "HP-LaserJet-1020"
    assert added["printer"]["raw_format"] == "zjs"


def test_sr08_unknown_discovery_candidate_is_rejected(ph_cli, capsys, monkeypatch):
    monkeypatch.setattr(discover, "discover", lambda **kwargs: _canned_discovery())
    monkeypatch.setattr(ph.discover, "discover", lambda **kwargs: _canned_discovery())
    assert ph_cli("printer", "add", "--from-discovery", "not-a-real-device",
                  "--no-default", "--json") == 4
    payload = _json(capsys)
    assert payload["ok"] is False
    assert "没有匹配" in payload["error"]


# ------------------------------------------------------ AL: alias and default

def test_al01_al02_al03_alias_add_remove_and_guard(ph_cli, capsys):
    assert ph_cli("printer", "alias", "办公室", "--add", "老办公室", "--json") == 0
    added = _json(capsys)
    assert "老办公室" in added["aliases"]
    assert ph_cli("printer", "resolve", "老办公室", "--json") == 0
    assert _json(capsys)["chosen"]

    assert ph_cli("printer", "alias", "办公室", "--remove", "老办公室", "--json") == 0
    _json(capsys)
    assert ph_cli("printer", "resolve", "老办公室", "--json") == 0
    assert _json(capsys)["chosen"] is None

    slot = added["slot"]
    assert ph_cli("printer", "alias", "办公室", "--remove", slot, "--json") == 2
    _json(capsys)


def test_al04_alias_conflict_does_not_overwrite(ph_cli, capsys):
    assert ph_cli("printer", "add", "--uri", "socket://10.0.0.12:9100",
                  "--alias", "另一台", "--no-default", "--json") == 0
    capsys.readouterr()
    assert ph_cli("printer", "alias", "另一台", "--add", "办公室", "--json") == 4
    payload = _json(capsys)
    assert payload["ok"] is False
    assert "办公室" in {c["alias"] for c in payload["conflicts"]}


def test_al05_al06_al07_default_show_and_scopes(ph_cli, capsys, monkeypatch):
    # Two CUPS printers make registry/system default comparisons meaningful.
    assert ph_cli("printer", "add", "--queue", "Queue-A", "--alias", "A",
                  "--raw-format", "pdf", "--no-default", "--json") == 0
    _json(capsys)
    assert ph_cli("printer", "add", "--queue", "Queue-B", "--alias", "B",
                  "--raw-format", "pdf", "--no-default", "--json") == 0
    _json(capsys)
    assert ph_cli("printer", "default", "A", "--scope", "registry", "--json") == 0
    _json(capsys)

    monkeypatch.setattr(system_default, "current_default",
                        lambda: {"queue": "Queue-B", "warnings": []})
    calls = []
    monkeypatch.setattr(system_default, "set_system_default",
                        lambda queue: calls.append(queue) or {"ok": True, "queue": queue})

    assert ph_cli("printer", "default", "--show", "--json") == 0
    shown = _json(capsys)
    assert shown["consistent"] is False
    assert shown["registry_default"] and shown["system_default"] == "Queue-B"

    assert ph_cli("printer", "default", "A", "--scope", "both", "--dry-run", "--json") == 0
    dry = _json(capsys)
    assert dry["dry_run"] is True
    assert calls == []

    assert ph_cli("printer", "default", "A", "--scope", "both", "--json") == 0
    applied = _json(capsys)
    assert applied["scope"] == "both"
    assert calls == ["Queue-A"]


def test_al08_socket_default_scope_degrades(ph_cli, capsys, monkeypatch, data_dir):
    monkeypatch.setattr(system_default, "current_default",
                        lambda: {"queue": None, "warnings": []})
    calls = []
    monkeypatch.setattr(system_default, "set_system_default",
                        lambda queue: calls.append(queue) or {"ok": True})
    assert ph_cli("printer", "default", "办公室", "--scope", "both", "--json") == 0
    payload = _json(capsys)
    assert payload["scope"] == "registry"
    assert payload["warnings"]
    assert calls == []


def test_al10_setup_dry_run_never_writes(ph_cli, data_dir, capsys, monkeypatch):
    before = _snapshot(data_dir)
    assert ph_cli("printer", "alias", "办公室", "--add", "临时别名",
                  "--dry-run", "--json") == 0
    assert _json(capsys)["dry_run"] is True
    assert _snapshot(data_dir) == before

    monkeypatch.setattr(system_default, "current_default",
                        lambda: {"queue": None, "warnings": []})
    assert ph_cli("printer", "default", "办公室", "--scope", "both",
                  "--dry-run", "--json") == 0
    assert _json(capsys)["dry_run"] is True
    assert _snapshot(data_dir) == before
