#!/usr/bin/env python3
"""Install this printing-helper-skill skill into Claude Code, Codex, or Hermes Agent.

This script lives inside the skill, so an Agent that already has the skill can
cross-install it into the other Agent directories. The repository-level
``scripts/install.py`` is a thin wrapper around this file.

The same skill directory is consumed by all three agents:

* Claude Code  -> ``~/.claude/skills/printing-helper-skill``
* Codex        -> ``~/.codex/skills/printing-helper-skill``
* Hermes Agent -> ``~/.hermes/skills/printing-helper-skill``

Use ``--mode symlink`` during development so edits in this repository take
effect immediately, or ``--mode copy`` for a self-contained install.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_SRC = Path(__file__).resolve().parent.parent
SKILL_NAME = "printing-helper-skill"
MARKER_NAME = ".printing-helper-skill-install.json"
AGENTS = ("claude", "codex", "hermes")


class InstallError(Exception):
    pass


def _expand(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()


def _home_from_env(env_name: str, default: str) -> Path:
    return _expand(os.environ.get(env_name) or default)


def _active_hermes_profile(base: Path) -> str:
    marker = base / "active_profile"
    try:
        name = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return name if name and (base / "profiles" / name).is_dir() else ""


def _hermes_entries(args: argparse.Namespace) -> list[tuple[str, Path]]:
    base = _expand(args.hermes_home) if args.hermes_home else _home_from_env(
        "HERMES_HOME", "~/.hermes"
    )
    skill = Path("skills") / SKILL_NAME

    # Explicit --hermes-home means "use exactly this HERMES_HOME".
    if args.hermes_home:
        return [("hermes", base / skill)]

    profile = (args.hermes_profile or "").strip()
    if profile == "all":
        entries = [("hermes", base / skill)]
        profiles_dir = base / "profiles"
        if profiles_dir.is_dir():
            for child in sorted(profiles_dir.iterdir()):
                if child.is_dir():
                    entries.append((f"hermes:{child.name}", child / skill))
        return entries
    if profile and profile != "auto":
        return [("hermes", base / "profiles" / profile / skill)]

    active = _active_hermes_profile(base)
    if active:
        return [(f"hermes:{active}", base / "profiles" / active / skill)]
    return [("hermes", base / skill)]


def target_entries(args: argparse.Namespace) -> list[tuple[str, Path]]:
    claude_home = _expand(args.claude_home) if args.claude_home else _home_from_env(
        "CLAUDE_CONFIG_DIR", "~/.claude"
    )
    codex_home = _expand(args.codex_home) if args.codex_home else _home_from_env(
        "CODEX_HOME", "~/.codex"
    )

    entries: list[tuple[str, Path]] = []
    for agent in _parse_targets(args.target):
        if agent == "claude":
            entries.append(("claude", claude_home / "skills" / SKILL_NAME))
        elif agent == "codex":
            entries.append(("codex", codex_home / "skills" / SKILL_NAME))
        else:
            entries.extend(_hermes_entries(args))
    return entries


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _backup_path(dest: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = dest.with_name(f"{dest.name}.bak-{stamp}")
    counter = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = dest.with_name(f"{dest.name}.bak-{stamp}-{counter}")
        counter += 1
    return candidate


def _is_same_link(dest: Path, src: Path) -> bool:
    if not dest.is_symlink():
        return False
    try:
        return dest.resolve(strict=True) == src.resolve(strict=True)
    except (OSError, RuntimeError):
        return False


def _remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _make_symlink(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp-{os.getpid()}")
    if tmp.is_symlink() or tmp.exists():
        _remove_path(tmp)
    try:
        os.symlink(src, tmp, target_is_directory=True)
    except OSError as exc:  # Windows without developer mode, etc.
        raise InstallError(
            f"无法创建软链接 {dest} ({exc}); 请改用 --mode copy"
        ) from exc
    os.replace(tmp, dest)


def _make_copy(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp-{os.getpid()}")

    def ignore(_dir: str, names: list[str]) -> set[str]:
        return {name for name in names if name == "__pycache__" or name.endswith(".pyc")}

    if tmp.exists() or tmp.is_symlink():
        _remove_path(tmp)
    shutil.copytree(src, tmp, ignore=ignore)
    marker = {
        "name": SKILL_NAME,
        "mode": "copy",
        "source": str(src),
        "installed_at": _now(),
    }
    (tmp / MARKER_NAME).write_text(
        json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(tmp, dest)


def install_one(
    agent: str, dest: Path, *, src: Path, mode: str, force: bool, dry_run: bool
) -> dict:
    if not (src / "SKILL.md").is_file():
        raise InstallError(f"源目录缺少 SKILL.md: {src}")

    exists = dest.exists() or dest.is_symlink()
    if mode == "symlink" and exists and _is_same_link(dest, src):
        return {"agent": agent, "path": str(dest), "mode": mode, "action": "unchanged"}
    if exists and not dest.is_symlink():
        try:
            if dest.resolve() == src.resolve():
                return {"agent": agent, "path": str(dest), "mode": mode, "action": "unchanged"}
        except OSError:
            pass

    if exists and not force:
        return {
            "agent": agent,
            "path": str(dest),
            "mode": mode,
            "action": "exists",
            "error": "目标已存在; 使用 --force 覆盖(会先备份)",
        }

    if dry_run:
        return {
            "agent": agent,
            "path": str(dest),
            "mode": mode,
            "action": "would-replace" if exists else "would-install",
        }

    backup = None
    if exists:
        backup = _backup_path(dest)
        os.replace(dest, backup)

    try:
        if mode == "symlink":
            _make_symlink(src, dest)
        else:
            _make_copy(src, dest)
    except Exception:
        # Put the old install back if the new one could not be created.
        if backup is not None and not (dest.exists() or dest.is_symlink()):
            os.replace(backup, dest)
        raise

    return {
        "agent": agent,
        "path": str(dest),
        "mode": mode,
        "action": "replaced" if exists else "installed",
        "backup": str(backup) if backup else None,
    }


def uninstall_one(agent: str, dest: Path, *, force: bool, dry_run: bool) -> dict:
    exists = dest.exists() or dest.is_symlink()
    if not exists:
        return {"agent": agent, "path": str(dest), "action": "absent"}

    managed = dest.is_symlink()
    if not managed and (dest / MARKER_NAME).is_file():
        managed = True
    if not managed and not force:
        return {
            "agent": agent,
            "path": str(dest),
            "action": "refused",
            "error": "目标不是由本安装器创建的; 使用 --force 才会删除",
        }

    if dry_run:
        return {"agent": agent, "path": str(dest), "action": "would-remove"}

    _remove_path(dest)
    return {"agent": agent, "path": str(dest), "action": "removed"}


def _parse_targets(raw: list[str]) -> list[str]:
    values: list[str] = []
    for item in raw:
        for part in item.split(","):
            part = part.strip().lower()
            if not part:
                continue
            if part == "all":
                values.extend(AGENTS)
            elif part in AGENTS:
                values.append(part)
            else:
                raise InstallError(f"未知 target: {part} (可选: {', '.join(AGENTS)}, all)")
    # Preserve order, drop duplicates.
    return list(dict.fromkeys(values)) or list(AGENTS)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="把 printing-helper-skill 安装到 Claude Code / Codex / Hermes Agent"
    )
    parser.add_argument(
        "--target",
        action="append",
        default=[],
        help="claude|codex|hermes|all, 可重复或逗号分隔 (默认 all)",
    )
    parser.add_argument(
        "--mode",
        choices=("symlink", "copy"),
        default="symlink",
        help="symlink=开发用, copy=自包含 (默认 symlink)",
    )
    parser.add_argument("--force", action="store_true", help="覆盖已有安装(先备份)")
    parser.add_argument("--uninstall", action="store_true", help="卸载本安装器创建的技能")
    parser.add_argument("--dry-run", action="store_true", help="只显示将执行的操作")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    parser.add_argument("--claude-home", help="覆盖 Claude 配置目录 (默认 ~/.claude)")
    parser.add_argument("--codex-home", help="覆盖 Codex 目录 (默认 ~/.codex)")
    parser.add_argument("--hermes-home", help="覆盖 Hermes home (默认 ~/.hermes)")
    parser.add_argument(
        "--hermes-profile",
        help="指定 profile; all=根目录+全部 profile; 默认自动读取 ~/.hermes/active_profile",
    )
    parser.add_argument("--source", default=str(SKILL_SRC), help="技能源目录")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    src = _expand(args.source)
    entries = target_entries(args)

    results: list[dict] = []
    errors = 0
    for agent, dest in entries:
        try:
            if args.uninstall:
                result = uninstall_one(
                    agent, dest, force=args.force, dry_run=args.dry_run
                )
            else:
                result = install_one(
                    agent,
                    dest,
                    src=src,
                    mode=args.mode,
                    force=args.force,
                    dry_run=args.dry_run,
                )
        except Exception as exc:  # keep going for other agents
            result = {"agent": agent, "path": str(dest), "action": "error", "error": str(exc)}
            errors += 1
        if result.get("action") in {"exists", "error", "refused"}:
            errors += 1
        results.append(result)

    payload = {
        "ok": errors == 0,
        "source": str(src),
        "mode": args.mode,
        "dry_run": args.dry_run,
        "uninstall": args.uninstall,
        "results": results,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        verb = "卸载" if args.uninstall else "安装"
        print(f"printing-helper-skill {verb}结果（源: {src}）")
        for item in results:
            line = f"  {item['agent']:<7} {item['action']:<14} {item['path']}"
            if item.get("backup"):
                line += f"\n          备份: {item['backup']}"
            if item.get("error"):
                line += f"\n          错误: {item['error']}"
            print(line)
        if not args.uninstall and errors == 0:
            print("\n下一步: 重启对应的 Agent 或开启新会话,技能会自动加载。")

    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
