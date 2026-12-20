"""Tests for the read-only doctor self-check."""

from __future__ import annotations

import json
import sysconfig

import doctor
import ph


def _ok(name, layer, severity="required", **extra):
    return {"name": name, "layer": layer, "severity": severity,
            "status": "ok", "impact": "", "detail": "", **extra}


def _missing(name, layer, severity="optional", fix=None, **extra):
    item = _ok(name, layer, severity, **extra)
    item["status"] = "missing"
    if fix:
        item["fix"] = fix
    return item


def test_all_ok_contract(monkeypatch, data_dir):
    monkeypatch.setattr(doctor, "_check_l1", lambda: [_ok("PyMuPDF", "l1")])
    monkeypatch.setattr(doctor, "_check_l2", lambda: [_ok("chrome", "l2")])
    monkeypatch.setattr(doctor, "_check_l3", lambda _p: [_ok("data_dir", "l3")])
    result = doctor.run_doctor()
    assert result["ok"] is True
    assert result["missing"] == []
    assert result["fix_commands"] == []
    assert result["needs_bootstrap"] is False
    assert result["needs_user_action"] == []
    assert set(result["layers"]) == {"l1", "l2", "l3"}
    assert result["env"]["data_dir"] == str(data_dir)


def test_missing_bootstrap_and_sudo_commands(monkeypatch, data_dir):
    monkeypatch.setattr(doctor, "_check_l1", lambda: [
        _missing("PyMuPDF", "l1", "required"), _missing("mammoth", "l1")])
    monkeypatch.setattr(doctor, "_check_l2", lambda: [
        _ok("chrome", "l2"), _missing("cups", "l2", fix="sudo apt install cups-client")])
    monkeypatch.setattr(doctor, "_check_l3", lambda _p: [_ok("data_dir", "l3")])
    result = doctor.run_doctor()
    assert result["ok"] is False
    assert result["needs_bootstrap"] is True
    assert result["fix_commands"] == [doctor.BOOTSTRAP_CMD, "sudo apt install cups-client"]
    assert result["needs_user_action"] == ["sudo apt install cups-client"]
    assert {item["name"] for item in result["missing"]} == {"PyMuPDF", "mammoth", "cups"}
    assert all("fix" not in item for item in result["missing"])


def test_optional_missing_does_not_fail_ok(monkeypatch, data_dir):
    monkeypatch.setattr(doctor, "_check_l1", lambda: [_missing("mammoth", "l1")])
    monkeypatch.setattr(doctor, "_check_l2", lambda: [])
    monkeypatch.setattr(doctor, "_check_l3", lambda _p: [_ok("data_dir", "l3")])
    result = doctor.run_doctor()
    assert result["ok"] is True
    assert result["needs_bootstrap"] is True
    assert result["fix_commands"] == [doctor.BOOTSTRAP_CMD]


def test_pep668_flag(monkeypatch, tmp_path, data_dir):
    stdlib = tmp_path / "stdlib"
    stdlib.mkdir()
    (stdlib / "EXTERNALLY-MANAGED").write_text("", encoding="utf-8")
    monkeypatch.setattr(sysconfig, "get_path", lambda _name: str(stdlib))
    assert doctor.environment(data_dir)["externally_managed"] is True


def test_doctor_is_read_only(tmp_path, monkeypatch):
    target = tmp_path / "never-created"
    monkeypatch.setenv("PH_DATA_DIR", str(target))
    result = doctor.run_doctor()
    assert not target.exists()
    assert result["env"]["data_dir"] == str(target)


def test_l3_unwritable(tmp_path):
    path = tmp_path / "readonly"
    path.mkdir()
    path.chmod(0o555)
    try:
        item = doctor._check_l3(path)[0]
        assert item["status"] == "missing"
        assert "chmod" in item["fix"]
    finally:
        path.chmod(0o755)


def test_chrome_alias_any_hit(monkeypatch):
    monkeypatch.setattr(doctor.shutil, "which",
                        lambda name: "/usr/bin/chromium" if name == "chromium" else None)
    chrome = next(item for item in doctor._check_l2() if item["name"] == "chrome")
    assert chrome["status"] == "ok"
    assert chrome["detail"] == "chromium"


def test_requirements_names():
    assert doctor.requirements() == ["PyMuPDF", "Pillow", "markdown", "mammoth"]


def test_cli_doctor_json(capsys, data_dir):
    assert ph.main(["doctor", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload["ok"], bool)
    assert "layers" in payload and "fix_commands" in payload
    text = doctor.format_human(payload)
    assert "环境自检" in text and "L1 Python 包" in text
