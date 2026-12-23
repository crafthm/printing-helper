"""Tests for scripts/market.py, scripts/install.py and version consistency.

Covers the marketplace bundle build (dist/), the repository-level install
wrapper, and a drift check that fails when version strings diverge between
skill/, dist/ and the packaging manifests.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import market  # noqa: E402

DIST = ROOT / "dist"
SKILL_PH = ROOT / "skill" / "printing-helper-skill" / "scripts" / "ph.py"


def run_script(name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / name), *args],
        capture_output=True, text=True,
    )


def _ph_version(path: Path) -> str:
    match = re.search(r'^VERSION = "([^"]+)"', path.read_text(encoding="utf-8"),
                      re.MULTILINE)
    assert match, f"no VERSION in {path}"
    return match.group(1)


def _bundle_versions() -> dict[str, str]:
    """Collect every committed version string that must agree."""
    claude_market = json.loads((DIST / ".claude-plugin" / "marketplace.json").read_text())
    agents_market = json.loads((DIST / ".agents" / "plugins" / "marketplace.json").read_text())
    claude_plugin = json.loads((DIST / ".claude-plugin" / "plugin.json").read_text())
    codex_plugin = json.loads((DIST / ".codex-plugin" / "plugin.json").read_text())
    skill_md = (DIST / "skills" / "printing-helper-skill" / "SKILL.md").read_text()
    meta = re.search(r'^  version: "([^"]+)"', skill_md, re.MULTILINE)
    assert meta, "no metadata.version in dist SKILL.md"
    return {
        "dist/VERSION": (DIST / "VERSION").read_text().strip(),
        "skill ph.py": _ph_version(SKILL_PH),
        "dist ph.py": _ph_version(DIST / "skills" / "printing-helper-skill" / "scripts" / "ph.py"),
        "claude marketplace": claude_market["metadata"]["version"],
        "agents marketplace": agents_market["plugins"][0]["version"],
        "claude plugin": claude_plugin["version"],
        "codex plugin": codex_plugin["version"],
        "dist SKILL.md": meta.group(1),
    }


def _tree_files(base: Path) -> dict[str, bytes]:
    files = {}
    for path in sorted(base.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts \
                and path.suffix != ".pyc":
            files[str(path.relative_to(base))] = path.read_bytes()
    return files


class TestVersionConsistency:
    def test_all_version_strings_agree(self):
        versions = _bundle_versions()
        assert len(set(versions.values())) == 1, versions

    def test_build_version_follows_source(self):
        assert market._read_version() == (DIST / "VERSION").read_text().strip()


class TestMarketBuild:
    def test_build_matches_committed_dist(self, tmp_path):
        """market.py build must reproduce dist/ byte-for-byte (drift check)."""
        out = tmp_path / "dist"
        market.build(out)
        assert _tree_files(out) == _tree_files(DIST)

    def test_build_manifests(self, tmp_path):
        out = tmp_path / "dist"
        market.build(out)
        claude_market = json.loads(
            (out / ".claude-plugin" / "marketplace.json").read_text())
        assert claude_market["name"] == "printing-helper-skill-market"
        plugin = claude_market["plugins"][0]
        assert plugin["name"] == "printing-helper-skill"
        assert plugin["source"] == "./"
        assert plugin["version"] == (out / "VERSION").read_text().strip()
        assert "printing" in plugin["tags"]
        claude_plugin = json.loads((out / ".claude-plugin" / "plugin.json").read_text())
        assert claude_plugin["skills"] == "./skills"
        agents_market = json.loads(
            (out / ".agents" / "plugins" / "marketplace.json").read_text())
        assert agents_market["plugins"][0]["policy"]["installation"] == "AVAILABLE"

    def test_build_skill_md_injections(self, tmp_path):
        out = tmp_path / "dist"
        summary = market.build(out)
        text = (out / "skills" / "printing-helper-skill" / "SKILL.md").read_text()
        assert f'version: "{summary["version"]}"' in text
        assert "hermes:" in text and "tags:" in text
        assert "本技能同时支持 **Claude Code、Codex 与 Hermes Agent**" in text
        assert "SKILL_DIR=" in text
        assert "## 安装与分发" in text
        assert "install_agent.py" in text
        uri = (out / "skills" / "printing-helper-skill" / "references" / "printer-uri.md").read_text()
        assert 'PH="$SKILL_DIR/scripts/ph.py"' in uri
        assert "$HOME/.claude/skills" not in uri.split("```bash")[1]

    def test_build_excludes_pycache(self, tmp_path):
        out = tmp_path / "dist"
        market.build(out)
        assert not list(out.rglob("__pycache__"))
        assert not list(out.rglob("*.pyc"))

    def test_missing_anchor_raises(self):
        with pytest.raises(market.MarketError):
            market._replace_once("hello", "nonexistent", "x", "test")


class TestInstallCommands:
    def test_lists_all_three_agents(self):
        result = run_script("market.py", "install-commands")
        assert result.returncode == 0
        for expected in ("Claude Code:", "Codex:", "Hermes Agent:",
                         "/plugin install printing-helper-skill@printing-helper-skill-market",
                         "codex plugin add printing-helper-skill@printing-helper-skill-market",
                         "hermes skills tap add example/printing-helper-skill-market"):
            assert expected in result.stdout


@pytest.fixture
def agent_homes(tmp_path):
    homes = {agent: tmp_path / agent for agent in ("claude", "codex", "hermes")}
    for path in homes.values():
        path.mkdir()
    return homes


def _home_args(homes) -> list[str]:
    return ["--claude-home", str(homes["claude"]),
            "--codex-home", str(homes["codex"]),
            "--hermes-home", str(homes["hermes"])]


class TestInstallWrapper:
    def test_dry_run_installs_all_agents(self, agent_homes):
        result = run_script("install.py", "--dry-run", "--json",
                            *_home_args(agent_homes))
        assert result.returncode == 0
        payload = json.loads(result.stdout)
        assert payload["ok"] is True and payload["dry_run"] is True
        assert [item["agent"] for item in payload["results"]] == \
            ["claude", "codex", "hermes"]
        assert all(item["action"] == "would-install" for item in payload["results"])
        assert not any((home / "skills").exists() for home in agent_homes.values())

    def test_copy_install_then_uninstall(self, agent_homes):
        result = run_script("install.py", "--mode", "copy",
                            "--json", *_home_args(agent_homes))
        assert result.returncode == 0
        payload = json.loads(result.stdout)
        assert payload["ok"] is True
        assert payload["source"] == str(ROOT / "skill" / "printing-helper-skill")
        for agent, home in agent_homes.items():
            installed = home / "skills" / "printing-helper-skill"
            assert (installed / "SKILL.md").is_file()
            assert (installed / "scripts" / "ph.py").is_file()
            assert (installed / "scripts" / "install_agent.py").is_file()
            assert (installed / ".printing-helper-skill-install.json").is_file()

        result = run_script("install.py", "--uninstall", "--json",
                            *_home_args(agent_homes))
        assert result.returncode == 0
        payload = json.loads(result.stdout)
        assert payload["ok"] is True
        assert all(item["action"] == "removed" for item in payload["results"])
        for home in agent_homes.values():
            assert not (home / "skills" / "printing-helper-skill").exists()

    def test_reinstall_without_force_refuses(self, agent_homes):
        run_script("install.py", "--mode", "copy", *_home_args(agent_homes))
        result = run_script("install.py", "--mode", "copy", "--json",
                            *_home_args(agent_homes))
        assert result.returncode == 1
        payload = json.loads(result.stdout)
        assert payload["ok"] is False
        assert all(item["action"] == "exists" for item in payload["results"])

    def test_missing_installer_fails(self, tmp_path):
        """The wrapper must fail cleanly when the skill installer is gone."""
        script = tmp_path / "install.py"
        script.write_text(
            (ROOT / "scripts" / "install.py").read_text(encoding="utf-8"),
            encoding="utf-8")
        result = subprocess.run([sys.executable, str(script)],
                                capture_output=True, text=True)
        assert result.returncode == 1
        assert "找不到安装器" in result.stderr
