"""End-to-end CLI tests through ph.main() with an isolated data dir.

No real printer is ever contacted: socket probes are monkeypatched and all
sends stay in --dry-run mode.
"""

import json
import shutil

import pytest

import discover
import ph
import registry


@pytest.fixture
def cli(data_dir, monkeypatch):
    """Add one fake socket printer and return an invoker helper."""
    monkeypatch.setattr(discover, "probe_socket",
                        lambda host, port, timeout=3.0: {
                            "ok": True, "reachable": True, "host": host,
                            "port": port})
    monkeypatch.setattr(ph.discover, "probe_socket",
                        lambda host, port, timeout=3.0: {
                            "ok": True, "reachable": True, "host": host,
                            "port": port})
    registry.add_printer(registry.load_printers(), aliases=["办公室"],
                         transport="socket", host="192.168.1.42", port=9100)

    def run(*args):
        return ph.main(list(args))

    return run


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def test_version(cli, capsys):
    assert cli("version", "--json") == 0
    payload = _json(capsys)
    assert payload["ok"] is True
    assert payload["version"]


def test_printer_add_list_resolve_default_remove(cli, capsys):
    assert cli("printer", "add", "--uri", "socket://192.168.1.42:9100",
               "--alias", "办公室", "--json") == 0
    added = _json(capsys)
    assert added["slot"] == "net-192-168-1-42"
    assert added["printer"]["aliases"][:2] == ["net-192-168-1-42", "办公室"]

    assert cli("printer", "list", "--json") == 0
    listing = _json(capsys)
    assert listing["default"] == "net-192-168-1-42"
    assert len(listing["printers"]) == 1

    assert cli("printer", "resolve", "办公室", "--json") == 0
    assert _json(capsys)["chosen"] == "net-192-168-1-42"

    assert cli("printer", "default", "办公室", "--json") == 0
    assert _json(capsys)["default"] == "net-192-168-1-42"

    assert cli("printer", "remove", "办公室", "--json") == 0
    assert _json(capsys)["removed"] == "net-192-168-1-42"

    # unknown printer -> PrinterError exit code 4
    assert cli("printer", "resolve", "火星", "--json") == 0  # resolve never fails
    assert cli("plan", "whatever.txt", "--printer", "火星", "--json") == 4


def test_prefs_roundtrip(cli, capsys):
    assert cli("prefs", "set", "margin", "narrow") == 0
    capsys.readouterr()
    assert cli("prefs", "get", "--json") == 0
    assert _json(capsys)["preferences"]["margin"] == "narrow"
    assert cli("prefs", "set", "copies", "9") == 0
    capsys.readouterr()
    assert cli("prefs", "get", "--json") == 0
    assert _json(capsys)["preferences"]["copies"] == 9


def test_plan_images_one_per_page(cli, capsys, sample_images):
    code = cli("plan", *[str(p) for p in sample_images], "--printer", "办公室",
               "--json")
    assert code == 0
    spec = _json(capsys)["spec"]
    assert spec["estimated_pages"] == 6
    assert spec["outputs"][0]["layout"] == "one-per-page"
    assert spec["copies"] == 1
    from pathlib import Path
    assert Path(spec["pdf_path"]).exists()
    assert Path(spec["preview_png"]).exists()


def test_plan_images_nup_grid(cli, capsys, sample_images):
    code = cli("plan", *[str(p) for p in sample_images], "--printer", "办公室",
               "--images", "nup", "--grid", "2x2", "--gap", "5", "--caption",
               "--margin", "narrow", "--copies", "2", "--json")
    assert code == 0
    spec = _json(capsys)["spec"]
    assert spec["outputs"][0]["pages"] == 2
    assert spec["copies"] == 2
    assert spec["margin"]["mode"] == "narrow"


def test_send_dry_run_and_confirmation(cli, capsys, sample_images):
    code = cli("plan", str(sample_images[0]), "--printer", "办公室", "--json")
    assert code == 0
    job_id = _json(capsys)["spec"]["job_id"]

    # without --yes and without --dry-run: must ask for confirmation (exit 7)
    assert cli("send", "--job", job_id, "--json") == 7
    payload = _json(capsys)
    assert payload["ok"] is False
    assert payload["job_id"] == job_id

    # dry-run never sends and does not require --yes
    assert cli("send", "--job", job_id, "--dry-run", "--json") == 0
    result = _json(capsys)["result"]
    assert result["dry_run"] is True
    assert result["sent"] is False


def test_send_unknown_job(cli, capsys):
    assert cli("send", "--job", "20260101-000000-dead", "--dry-run",
               "--json") == 3


def test_run_dry_run(cli, capsys, sample_images):
    code = cli("run", str(sample_images[0]), "--printer", "办公室",
               "--images", "one-per-page", "--dry-run", "--json")
    assert code == 0
    payload = _json(capsys)
    assert payload["send"]["dry_run"] is True
    assert payload["spec"]["estimated_pages"] == 1


def test_run_without_yes_needs_confirmation(cli, capsys, sample_images):
    assert cli("run", str(sample_images[0]), "--printer", "办公室", "--json") == 7


def test_jobs_lists_dry_runs(cli, capsys, sample_images):
    assert cli("run", str(sample_images[0]), "--printer", "办公室",
               "--dry-run", "--json") == 0
    capsys.readouterr()
    assert cli("jobs", "--json") == 0
    records = _json(capsys)["jobs"]
    assert any(r["action"] == "dry-run" for r in records)


def test_stream_status(cli, capsys):
    assert cli("printer", "stream", "办公室", "zjs", "verified", "--json") == 0
    payload = _json(capsys)
    assert payload["status"] == "verified"
    assert payload["record"]["status"] == "verified"


chrome_available = bool(shutil.which("google-chrome")
                        or shutil.which("google-chrome-stable")
                        or shutil.which("chromium")
                        or shutil.which("chromium-browser"))


@pytest.mark.skipif(not chrome_available,
                    reason="需要 Chrome/Chromium 渲染文本 PDF")
class TestTextRendering:
    def test_plan_txt(self, cli, capsys, tmp_path):
        source = tmp_path / "note.txt"
        source.write_text("打印测试 hello", encoding="utf-8")
        assert cli("plan", str(source), "--printer", "办公室",
                   "--margin", "narrow", "--page-numbers", "--json") == 0
        spec = _json(capsys)["spec"]
        assert spec["outputs"][0]["kind"] == "text"
        assert spec["outputs"][0]["method"] == "chrome"
        assert spec["estimated_pages"] >= 1

    def test_calibrate_dry_run(self, cli, capsys):
        assert cli("calibrate", "--printer", "办公室", "--dry-run",
                   "--json") == 0
        payload = _json(capsys)
        assert payload["send"]["dry_run"] is True
