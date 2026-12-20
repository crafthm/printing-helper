"""Tests for the idempotent L1 bootstrap into a private venv."""

from __future__ import annotations

import json
import sys

import pytest

import bootstrap
import doctor
import ph
from errors import PhError


def _report(*l1_missing):
    missing = [{"name": name, "layer": "l1", "severity": "required",
                "status": "missing", "impact": "", "detail": ""}
               for name in l1_missing]
    return {"ok": not missing, "layers": {"l1": [], "l2": [], "l3": []},
            "missing": missing, "fix_commands": [], "needs_bootstrap": bool(missing),
            "needs_user_action": [], "env": {}}


def test_plan_is_read_only(tmp_path, monkeypatch):
    target = tmp_path / "fresh"
    monkeypatch.setenv("PH_DATA_DIR", str(target))
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report("PyMuPDF", "Pillow"))
    preview = bootstrap.plan()
    assert preview["would_write"]["venv"] == str(target / "venv")
    assert preview["would_write"]["packages"] == ["PyMuPDF", "Pillow"]
    assert preview["confirm_command"].endswith("bootstrap --yes")
    assert not target.exists()


def test_cli_confirmation_gate(capsys, data_dir):
    assert ph.main(["bootstrap", "--json"]) == 7
    payload = json.loads(capsys.readouterr().out)
    assert payload["code"] == 7
    assert payload["dry_run"] is True
    assert payload["action"] == "bootstrap"
    assert "would_write" in payload
    assert not (data_dir / "venv").exists()


def test_apply_when_nothing_missing(monkeypatch, data_dir):
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report())
    calls = []
    monkeypatch.setattr(bootstrap.subprocess, "run",
                        lambda *a, **k: calls.append(a))
    result = bootstrap.apply()
    assert result["changed"] is False
    assert result["installed"] == []
    assert calls == []


def test_apply_success(monkeypatch, data_dir):
    venv = data_dir / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("", encoding="utf-8")
    reports = iter([_report("PyMuPDF"), _report(), _report()])
    monkeypatch.setattr(doctor, "run_doctor", lambda: next(reports))
    monkeypatch.setattr(bootstrap, "ensure_venv_in_path", lambda: True)
    commands = []

    class Done:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(bootstrap.subprocess, "run",
                        lambda cmd, **k: (commands.append(cmd), Done())[1])
    result = bootstrap.apply()
    assert result["changed"] is True
    assert result["installed"] == ["PyMuPDF"]
    assert commands[0][-1] == str(doctor.REQUIREMENTS)
    assert commands[0][0] == str(venv / "bin" / "python")


def test_apply_reports_venv_failure(monkeypatch, data_dir):
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report("PyMuPDF"))

    class Failed:
        returncode = 1
        stdout = ""
        stderr = "ensurepip missing"

    monkeypatch.setattr(bootstrap.subprocess, "run", lambda *a, **k: Failed())
    with pytest.raises(PhError) as err:
        bootstrap.apply()
    assert "创建 venv 失败" in err.value.message
    assert err.value.payload["fix_commands"]


def test_apply_reports_pip_failure(monkeypatch, data_dir):
    venv = data_dir / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("", encoding="utf-8")
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report("PyMuPDF"))

    class Failed:
        returncode = 1
        stdout = ""
        stderr = "Could not connect"

    monkeypatch.setattr(bootstrap.subprocess, "run", lambda *a, **k: Failed())
    with pytest.raises(PhError) as err:
        bootstrap.apply()
    assert "安装依赖失败" in err.value.message


def test_apply_reports_timeout(monkeypatch, data_dir):
    venv = data_dir / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("", encoding="utf-8")
    monkeypatch.setattr(doctor, "run_doctor", lambda: _report("PyMuPDF"))

    def _hang(*a, **k):
        raise bootstrap.subprocess.TimeoutExpired(cmd="pip", timeout=180)

    monkeypatch.setattr(bootstrap.subprocess, "run", _hang)
    with pytest.raises(PhError) as err:
        bootstrap.apply()
    assert "安装依赖超时" in err.value.message


def test_ensure_venv_in_path_injects_only_when_needed(monkeypatch, data_dir):
    venv = data_dir / "venv"
    expected = f"python{sys.version_info.major}.{sys.version_info.minor}"
    site = venv / "lib" / expected / "site-packages"
    site.mkdir(parents=True)
    monkeypatch.setattr(doctor, "_check_l1",
                        lambda: [{"name": "PyMuPDF", "layer": "l1",
                                  "severity": "required", "status": "missing",
                                  "impact": "", "detail": ""}])
    before = list(sys.path)
    try:
        assert bootstrap.ensure_venv_in_path() is True
        assert str(site) in sys.path
    finally:
        sys.path[:] = before


def test_site_packages_ignores_other_python_version(tmp_path):
    wrong = tmp_path / "lib" / "python0.0" / "site-packages"
    wrong.mkdir(parents=True)
    assert doctor.site_packages(tmp_path) is None
