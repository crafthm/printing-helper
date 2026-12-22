"""Functional tests for preferences, default precedence and job history."""

from __future__ import annotations

import json

import pytest

import ph
import registry
import transport
from errors import SendError

pytestmark = [pytest.mark.functional, pytest.mark.no_print]


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def test_pf01_all_preferences_roundtrip(ph_cli, capsys):
    values = [
        ("paper", "A5"),
        ("margin", "narrow"),
        ("image_layout", "nup"),
        ("copies", "3"),
        ("duplex", "true"),
        ("confirm_before_print", "false"),
        ("default_scope", "both"),
    ]
    for key, value in values:
        assert ph_cli("prefs", "set", key, value, "--json") == 0
        _json(capsys)
    assert ph_cli("prefs", "get", "--json") == 0
    prefs = _json(capsys)["preferences"]
    assert prefs["paper"] == "A5"
    assert prefs["margin"] == "narrow"
    assert prefs["image_layout"] == "nup"
    assert prefs["copies"] == 3
    assert prefs["duplex"] is True
    assert prefs["confirm_before_print"] is False
    assert prefs["default_scope"] == "both"


def test_pf02_pf03_pf04_precedence_chain(ph_cli, capsys, sample_images):
    # preferences supply margin/copies when the printer has no per-printer value
    assert ph_cli("prefs", "set", "margin", "narrow", "--json") == 0
    _json(capsys)
    assert ph_cli("prefs", "set", "copies", "4", "--json") == 0
    _json(capsys)

    assert ph_cli("plan", str(sample_images[0]), "--printer", "办公室",
                  "--margin", "none", "--copies", "1", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["margin"]["mode"] == "none"
    assert spec["copies"] == 1

    assert ph_cli("plan", str(sample_images[0]), "--printer", "办公室", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["margin"]["mode"] == "narrow"
    assert spec["copies"] == 4

    # printer profile paper beats user preference paper
    assert ph_cli("prefs", "set", "paper", "A5", "--json") == 0
    _json(capsys)
    assert ph_cli("printer", "add", "--uri", "socket://10.0.0.14:9100",
                  "--alias", "档案纸", "--paper", "Letter", "--no-default",
                  "--json") == 0
    _json(capsys)
    assert ph_cli("plan", str(sample_images[0]), "--printer", "档案纸", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["paper"]["name"] == "Letter"

    # command line wins over both
    assert ph_cli("plan", str(sample_images[0]), "--printer", "档案纸",
                  "--paper", "A3", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["paper"]["name"] == "A3"


def test_pf05_invalid_preferences_are_rejected(ph_cli, capsys):
    assert ph_cli("prefs", "set", "no_such_key", "x", "--json") == 2
    assert _json(capsys)["ok"] is False
    assert ph_cli("prefs", "set", "copies", "not-a-number", "--json") == 2
    assert _json(capsys)["ok"] is False
    assert ph_cli("prefs", "get", "--json") == 0
    assert _json(capsys)["preferences"]["copies"] == 1


@pytest.mark.xfail(reason="当前实现只保存 confirm_before_print，尚未影响 send 确认门禁")
def test_pf06_confirm_before_print_preference_affects_send(
        ph_cli, fake_send, capsys, sample_images):
    assert ph_cli("prefs", "set", "confirm_before_print", "false", "--json") == 0
    _json(capsys)
    assert ph_cli("plan", str(sample_images[0]), "--printer", "办公室", "--json") == 0
    job_id = _json(capsys)["spec"]["job_id"]
    # Expected: a disabled confirmation preference lets the job send directly.
    assert ph_cli("send", "--job", job_id, "--json") == 0
    assert len(fake_send) == 1


# ------------------------------------------------------------- AU: job history

def test_au01_au02_dry_run_and_success_are_recorded(
        ph_cli, fake_send, capsys, sample_images):
    assert ph_cli("run", str(sample_images[0]), "--printer", "办公室",
                  "--dry-run", "--json") == 0
    _json(capsys)
    assert ph_cli("run", str(sample_images[0]), "--printer", "办公室",
                  "--yes", "--json") == 0
    _json(capsys)

    assert ph_cli("jobs", "--json") == 0
    records = _json(capsys)["jobs"]
    assert any(item["action"] == "dry-run" for item in records)
    successes = [item for item in records if item["action"] == "print"]
    assert successes
    assert successes[-1]["result"] in {"completed", "sent", "submitted"}


def test_au03_failed_send_is_recorded(ph_cli, capsys, sample_images, monkeypatch):
    def failing_send(*args, **kwargs):
        raise SendError("模拟打印机故障")

    monkeypatch.setattr(transport, "send_pdf", failing_send)
    assert ph_cli("send", str(sample_images[0]), "--printer", "办公室",
                  "--yes", "--json") == 6
    _json(capsys)
    assert ph_cli("jobs", "--json") == 0
    records = _json(capsys)["jobs"]
    assert any(item["action"] == "print" and "模拟打印机故障" in item["result"]
               for item in records)


def test_au04_jobs_limit_and_persisted_records(ph_cli, capsys, sample_images):
    for _ in range(3):
        assert ph_cli("run", str(sample_images[0]), "--printer", "办公室",
                      "--dry-run", "--json") == 0
        _json(capsys)
    assert ph_cli("jobs", "--limit", "2", "--json") == 0
    records = _json(capsys)["jobs"]
    assert len(records) == 2
    # Same on-disk history is read by a fresh CLI invocation.
    assert ph.main(["jobs", "--limit", "2", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["jobs"]) == 2
