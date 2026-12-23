"""Functional installation/uninstallation checks for Claude, Codex and Hermes.

These tests use temporary agent homes and local dist/ content.  They never
invoke a print command and never contact a printer.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.functional, pytest.mark.no_print]

ROOT = Path(__file__).resolve().parent.parent


def _run(cmd, env=None):
    return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)


def _json_stdout(result):
    # Some CLIs print a read-only PATH warning before their JSON document.
    lines = result.stdout.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("{"):
            return json.loads("\n".join(lines[index:]))
    return {}


@pytest.mark.skipif(shutil.which("claude") is None, reason="Claude CLI not installed")
def test_ag01_ag02_claude_local_marketplace_install_uninstall(tmp_path):
    env = os.environ.copy()
    env["CLAUDE_CONFIG_DIR"] = str(tmp_path / "claude")
    assert _run(["claude", "plugin", "marketplace", "add", "./dist", "--json"], env).returncode == 0
    assert _run(["claude", "plugin", "install", "printing-helper-skill@printing-helper-skill-market",
                 "--json", "--yes"], env).returncode == 0
    listed = _run(["claude", "plugin", "list", "--json"], env)
    assert listed.returncode == 0
    assert any(item.get("id") == "printing-helper-skill@printing-helper-skill-market"
               for item in json.loads(listed.stdout))
    assert _run(["claude", "plugin", "uninstall", "printing-helper-skill@printing-helper-skill-market",
                 "--json", "--yes"], env).returncode == 0
    assert _run(["claude", "plugin", "marketplace", "remove", "printing-helper-skill-market",
                 "--json"], env).returncode == 0


@pytest.mark.skipif(shutil.which("codex") is None, reason="Codex CLI not installed")
def test_ag03_ag04_codex_local_marketplace_install_uninstall(tmp_path):
    env = os.environ.copy()
    (tmp_path / "codex").mkdir()
    env["CODEX_HOME"] = str(tmp_path / "codex")
    added = _run(["codex", "plugin", "marketplace", "add", "./dist", "--json"], env)
    assert added.returncode == 0
    installed = _run(["codex", "plugin", "add", "printing-helper-skill@printing-helper-skill-market",
                      "--json"], env)
    assert installed.returncode == 0
    listed = _run(["codex", "plugin", "list", "--json"], env)
    assert listed.returncode == 0
    payload = _json_stdout(listed)
    assert any(item.get("name") == "printing-helper-skill"
               for item in payload.get("installed", []))
    assert _run(["codex", "plugin", "remove", "printing-helper-skill@printing-helper-skill-market",
                 "--json"], env).returncode == 0
    assert _run(["codex", "plugin", "marketplace", "remove", "printing-helper-skill-market",
                 "--json"], env).returncode == 0


def test_ag05_ag06_hermes_install_wrapper_install_uninstall(tmp_path):
    home = tmp_path / "hermes"
    installed = _run([sys.executable, str(ROOT / "scripts" / "install.py"),
                      "--target", "hermes", "--hermes-home", str(home),
                      "--mode", "copy", "--json"])
    assert installed.returncode == 0
    skill_dir = home / "skills" / "printing-helper-skill"
    assert (skill_dir / "SKILL.md").is_file()
    assert (skill_dir / "scripts" / "ph.py").is_file()

    # The installed skill exposes the same non-printing CLI entry point.
    version = _run([sys.executable, str(skill_dir / "scripts" / "ph.py"),
                    "version", "--json"])
    assert version.returncode == 0
    assert json.loads(version.stdout)["version"]

    uninstalled = _run([sys.executable, str(ROOT / "scripts" / "install.py"),
                        "--target", "hermes", "--hermes-home", str(home),
                        "--uninstall", "--json"])
    assert uninstalled.returncode == 0
    assert not skill_dir.exists()


def test_ag07_ag08_local_dist_contains_skill_and_trigger_metadata():
    dist_skill = ROOT / "dist" / "skills" / "printing-helper-skill"
    assert (dist_skill / "SKILL.md").is_file()
    text = (dist_skill / "SKILL.md").read_text("utf-8")
    assert "printing-helper-skill" in text
    assert "打印" in text and "printer discovery" in text
    assert (dist_skill / "scripts" / "ph.py").is_file()
    assert (dist_skill / "references" / "troubleshooting.md").is_file()
