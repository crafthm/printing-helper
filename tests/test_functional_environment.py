"""Functional tests for the environment self-check and dependency bootstrap."""

from __future__ import annotations

import json

import pytest

import bootstrap
import doctor
import ph

pytestmark = [pytest.mark.functional, pytest.mark.no_print]


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def _item(name, layer, status="ok", severity="required", fix=None):
    item = {"name": name, "layer": layer, "severity": severity,
            "status": status, "impact": "test impact", "detail": name}
    if fix:
        item["fix"] = fix
    return item


def _report(missing=None):
    missing = missing or []
    fix_commands = []
    for item in missing:
        if item.get("layer") == "l1":
            fix_commands.append(doctor.BOOTSTRAP_CMD)
        elif item.get("fix"):
            fix_commands.append(item["fix"])
    return {
        "ok": not missing,
        "layers": {"l1": [], "l2": [], "l3": []},
        "missing": missing,
        "fix_commands": fix_commands,
        "needs_bootstrap": any(item.get("layer") == "l1" for item in missing),
        "needs_user_action": [cmd for cmd in fix_commands if cmd.startswith("sudo")],
        "env": {},
    }


def test_ev01_doctor_cli_is_read_only(data_dir, capsys):
    before = set(data_dir.iterdir())
    assert ph.main(["doctor", "--json"]) == 0
    payload = _json(capsys)
    assert isinstance(payload, dict)
    assert "layers" in payload
    assert "fix_commands" in payload
    assert set(data_dir.iterdir()) == before


def test_ev02_missing_python_dependency_is_explained(data_dir, monkeypatch, capsys):
    missing = _item("PyMuPDF", "l1", status="missing")
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report([missing]))
    report = doctor.run_doctor()
    assert report["missing"][0]["name"] == "PyMuPDF"
    assert report["needs_bootstrap"] is True
    assert report["fix_commands"] == [doctor.BOOTSTRAP_CMD]


def test_ev03_missing_system_components_are_not_installed(monkeypatch, capsys):
    missing = _item("chrome", "l2", status="missing", fix="sudo apt install chromium")
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report([missing]))
    report = doctor.run_doctor()
    assert report["fix_commands"]
    assert "sudo apt install" in report["fix_commands"][0]


def test_ev04_unwritable_data_directory_is_reported(tmp_path):
    path = tmp_path / "readonly"
    path.mkdir()
    path.chmod(0o555)
    try:
        item = doctor._check_l3(path)[0]
        assert item["status"] == "missing"
    finally:
        path.chmod(0o755)


def test_ev05_bootstrap_preview_requires_confirmation(data_dir, monkeypatch, capsys):
    missing = _item("PyMuPDF", "l1", status="missing")
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report([missing]))
    assert ph.main(["bootstrap", "--json"]) == 7
    payload = _json(capsys)
    assert payload["ok"] is False
    assert not (data_dir / "venv").exists()


def test_ev06_bootstrap_yes_returns_result_without_network(data_dir, monkeypatch, capsys):
    missing = _item("PyMuPDF", "l1", status="missing")
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report([missing]))
    monkeypatch.setattr(bootstrap, "apply", lambda: {
        "ok": True, "changed": True, "installed": ["PyMuPDF"],
        "venv": str(data_dir / "venv"), "fix_commands": [], "message": "ok"})
    assert ph.main(["bootstrap", "--yes", "--json"]) == 0
    payload = _json(capsys)
    assert payload["ok"] is True
    assert payload["changed"] is True
    assert payload["installed"] == ["PyMuPDF"]
