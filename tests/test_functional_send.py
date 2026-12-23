"""Functional tests for preview/confirmation/send and print transports.

Every send path is either --dry-run or intercepted by a fake transport.  No
test in this module can submit a job to a real CUPS queue or raw socket.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import compose
import discover
import detect
import ph
import transport
from errors import SendError

pytestmark = [pytest.mark.functional, pytest.mark.no_print]


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def _fake_calibration_spec(pdf_path: Path):
    return {
        "job_id": "calibration-job",
        "title": "printing-helper-skill calibration",
        "printer": {
            "slot": "net-192-168-1-42",
            "host": "192.168.1.42",
            "port": 9100,
            "transport": "socket",
            "queue": None,
            "raw_format": "pdf",
            "pjl": False,
            "paper": "A4",
        },
        "paper": {"name": "A4", "size_pt": [595.276, 841.89]},
        "margin": {"mode": "normal", "pt": {"top": 72.0, "right": 72.0,
                                            "bottom": 72.0, "left": 72.0}},
        "orientation": "portrait",
        "copies": 1,
        "duplex": False,
        "raw_format": "pdf",
        "pjl": False,
        "outputs": [],
        "estimated_pages": 1,
        "fidelity": "high",
        "warnings": [],
        "pdf_path": str(pdf_path),
        "preview_png": str(pdf_path),
    }


# -------------------------------------------------------- CF: preview/confirm

def test_cf01_cf02_plan_and_preview_generate_files_without_sending(
        ph_cli, fake_send, capsys, sample_images):
    source = sample_images[0]
    assert ph_cli("plan", str(source), "--printer", "办公室", "--json") == 0
    spec = _json(capsys)["spec"]
    assert Path(spec["pdf_path"]).is_file()
    assert Path(spec["preview_png"]).is_file()
    assert spec["estimated_pages"] == 1
    assert fake_send == []

    assert ph_cli("preview", str(source), "--printer", "办公室", "--json") == 0
    preview = _json(capsys)
    assert Path(preview["preview_png"]).is_file()
    assert fake_send == []


def test_cf03_send_without_yes_needs_confirmation(ph_cli, fake_send, capsys, sample_images):
    assert ph_cli("plan", str(sample_images[0]), "--printer", "办公室", "--json") == 0
    job_id = _json(capsys)["spec"]["job_id"]
    assert ph_cli("send", "--job", job_id, "--json") == 7
    payload = _json(capsys)
    assert payload["ok"] is False
    assert payload["job_id"] == job_id
    assert fake_send == []


def test_cf04_dry_run_never_sends(ph_cli, fake_send, capsys, sample_images, sample_pdf, monkeypatch):
    assert ph_cli("plan", str(sample_images[0]), "--printer", "办公室", "--json") == 0
    job_id = _json(capsys)["spec"]["job_id"]
    assert ph_cli("send", "--job", job_id, "--dry-run", "--json") == 0
    assert _json(capsys)["result"]["dry_run"] is True

    assert ph_cli("run", str(sample_images[0]), "--printer", "办公室",
                  "--dry-run", "--json") == 0
    assert _json(capsys)["send"]["dry_run"] is True

    monkeypatch.setattr(compose, "build_job",
                        lambda inputs, options, printer: _fake_calibration_spec(sample_pdf))
    assert ph_cli("calibrate", "--printer", "办公室", "--dry-run", "--json") == 0
    assert _json(capsys)["send"]["dry_run"] is True
    assert all(call.get("dry_run") for call in fake_send)


def test_cf05_cf09_yes_sends_once_and_shows_copies(ph_cli, fake_send, capsys, sample_pdf):
    assert ph_cli("plan", str(sample_pdf), "--printer", "办公室",
                  "--copies", "2", "--json") == 0
    job_id = _json(capsys)["spec"]["job_id"]
    assert ph_cli("send", "--job", job_id, "--json") == 7
    confirmation = _json(capsys)
    assert confirmation["copies"] == 2
    assert fake_send == []

    assert ph_cli("send", "--job", job_id, "--yes", "--json") == 0
    sent = _json(capsys)
    assert sent["result"]["sent"] is True
    assert len(fake_send) == 1
    assert fake_send[0]["copies"] == 2


def test_cf06_direct_pdf_send_and_missing_printer(ph_cli, fake_send, capsys, sample_pdf):
    assert ph_cli("send", str(sample_pdf), "--printer", "办公室", "--yes", "--json") == 0
    assert _json(capsys)["result"]["sent"] is True
    assert len(fake_send) == 1

    assert ph_cli("send", str(sample_pdf), "--yes", "--json") == 2
    assert _json(capsys)["ok"] is False


def test_cf07_calibration_dry_run_and_yes(ph_cli, fake_send, capsys, sample_pdf, monkeypatch):
    monkeypatch.setattr(compose, "build_job",
                        lambda inputs, options, printer: _fake_calibration_spec(sample_pdf))
    assert ph_cli("calibrate", "--printer", "办公室", "--dry-run", "--json") == 0
    assert _json(capsys)["send"]["dry_run"] is True
    assert fake_send[-1]["dry_run"] is True

    assert ph_cli("calibrate", "--printer", "办公室", "--yes", "--json") == 0
    payload = _json(capsys)
    assert payload["send"]["sent"] is True
    assert fake_send[-1]["dry_run"] is False


def test_cf08_no_wait_is_forwarded(ph_cli, fake_send, capsys, sample_images):
    assert ph_cli("run", str(sample_images[0]), "--printer", "办公室",
                  "--yes", "--no-wait", "--json") == 0
    assert _json(capsys)["send"]["sent"] is True
    assert fake_send[-1]["no_wait"] is True


# ------------------------------------------------------- TR: transport / raw

def test_tr01_tr02_socket_formats_and_pjl_are_dry_run(
        sample_pdf, monkeypatch):
    calls = []

    def fake_raw(pdf_path, raw_format, **kwargs):
        calls.append((Path(pdf_path), raw_format, kwargs))
        return b"%PDF-FAKE-" + raw_format.encode()

    monkeypatch.setattr(transport, "_pdf_to_raw", fake_raw)
    printer = {"transport": "socket", "host": "192.0.2.1", "port": 9100,
               "paper": "A4", "raw_format": "pdf", "pjl": False}
    for fmt in ("pdf", "pcl", "pcl-color", "ps", "zjs"):
        result = transport.send_socket(
            sample_pdf, printer, copies=1, dry_run=True, title="test",
            raw_format=fmt, pjl=True, paper_name="A4")
        assert result["dry_run"] is True
        assert result["sent"] is False
        assert result["format"] == fmt
        if fmt == "zjs":
            assert result["pjl"] is False
        else:
            assert result["pjl"] is True
            assert result["magic"].startswith("1b25")


def test_tr03_tr04_cups_and_remote_cups_command_construction(sample_pdf):
    printer = {"transport": "cups", "queue": "Queue-A", "paper": "A4",
               "capabilities": {"duplex": True}}
    result = transport.send_pdf(sample_pdf, printer, copies=2, duplex=True,
                                quality="draft", dry_run=True, title="test")
    cmd = result["command"]
    assert cmd[:2] == ["lp", "-d"]
    assert "Queue-A" in cmd
    assert "NupPages=1up" in cmd
    assert "sides=two-sided-long-edge" in cmd
    assert "Quality=draft" in cmd
    assert cmd[cmd.index("-n") + 1] == "2"

    remote = {**printer, "transport": "cups-remote", "host": "10.0.0.5",
              "port": 631}
    result = transport.send_pdf(sample_pdf, remote, dry_run=True)
    assert "-h" in result["command"]
    assert "10.0.0.5:631" in result["command"]


def test_tr05_printer_detect_recommends_zjs(ph_cli, capsys, monkeypatch):
    monkeypatch.setattr(discover, "local_cups", lambda: [{
        "queue": "xiaobai-1020", "uri": "socket://192.168.1.42:9100",
        "state": "idle", "transport": "cups",
    }])
    monkeypatch.setattr(detect, "read_ppd", lambda queue: {
        "path": "/etc/cups/ppd/xiaobai-1020.ppd",
        "NickName": "HP LaserJet 1020 Foomatic/foo2zjs-z1",
        "FoomaticRIPCommandLine": "foo2zjs-wrapper",
        "filters": [],
    })
    assert ph_cli("printer", "detect", "办公室", "--json") == 0
    payload = _json(capsys)
    stream = (payload.get("recommendation") or {}).get("stream")
    assert stream == "zjs"


def test_tr06_stream_status_is_persisted(ph_cli, capsys):
    assert ph_cli("printer", "stream", "办公室", "zjs", "verified", "--json") == 0
    payload = _json(capsys)
    assert payload["record"]["status"] == "verified"
    assert ph_cli("printer", "show", "办公室", "--json") == 0
    shown = _json(capsys)
    assert shown["printer"]["streams"]["zjs"]["status"] == "verified"


def test_tr08_send_failure_is_reported_without_retry(ph_cli, capsys, sample_pdf, monkeypatch):
    attempts = []

    def failing_send(*args, **kwargs):
        attempts.append(kwargs)
        raise SendError("模拟发送失败")

    monkeypatch.setattr(transport, "send_pdf", failing_send)
    assert ph_cli("send", str(sample_pdf), "--printer", "办公室",
                  "--yes", "--json") == 6
    payload = _json(capsys)
    assert payload["ok"] is False
    assert "模拟发送失败" in payload["error"]
    assert len(attempts) == 1


def test_tr09_direct_ipp_is_rejected(sample_pdf):
    with pytest.raises(SendError) as exc:
        transport.send_pdf(sample_pdf, {"transport": "ipp",
                                        "uri": "ipp://10.0.0.9/ipp/print"})
    assert "CUPS" in str(exc.value)
