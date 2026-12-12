#!/usr/bin/env python3
"""构建多 Agent marketplace 分发包(dist/)。

以 skill/printing-helper 为单一事实来源,生成同一份内容的三种分发形态:

- Claude Code marketplace:.claude-plugin/marketplace.json + plugin.json
- Codex marketplace:      .agents/plugins/marketplace.json + .codex-plugin/plugin.json
- Hermes Agent tap:       skills/printing-helper/SKILL.md

用法:

    python3 scripts/market.py build --out dist        # 生成市场产物
    python3 scripts/market.py install-commands        # 查看三个 Agent 的安装命令

版本号从 skill/printing-helper/scripts/ph.py 的 ``VERSION`` 读取,
并写入 dist/VERSION、各 manifest 与 SKILL.md frontmatter,保持全部一致。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_SKILL = REPO_ROOT / "skill" / "printing-helper"

MARKET_NAME = "printing-helper-market"
SKILL_NAME = "printing-helper"
OWNER = {"name": "printing-helper contributors", "url": "https://github.com/example"}
DESCRIPTION = (
    "Printer discovery, layout preview, and safe printing for AI agents. "
    "Supports txt/docx/pdf/images, margins, N-up, CUPS/IPP and raw socket 9100."
)
TAGS = ["printing", "printer", "cups", "ipp", "pdf", "docx", "n-up", "打印"]
HOMEPAGE = f"https://github.com/example/{MARKET_NAME}"


class MarketError(Exception):
    pass


def _read_version() -> str:
    """从技能源码的 ph.py 读取版本号(单一事实来源)。"""
    text = (SRC_SKILL / "scripts" / "ph.py").read_text(encoding="utf-8")
    match = re.search(r'^VERSION = "([^"]+)"', text, re.MULTILINE)
    if not match:
        raise MarketError(f"无法从 {SRC_SKILL / 'scripts' / 'ph.py'} 读取 VERSION")
    return match.group(1)


def _replace_once(text: str, anchor: str, replacement: str, where: str) -> str:
    """anchor 必须存在且只出现一次,否则视为源码漂移,直接报错。"""
    if text.count(anchor) != 1:
        raise MarketError(
            f"{where}: 锚点出现 {text.count(anchor)} 次(要求恰好 1 次): {anchor[:60]!r}"
        )
    return text.replace(anchor, replacement)


# SKILL.md:分发包需要的注入内容 --------------------------------------------

SKILL_DIR_BLOCK = '''## 位置与数据

先定位技能目录。Agent 会给出本 SKILL.md 的路径;Claude Code 还可用 `${CLAUDE_SKILL_DIR}`。

```bash
# 首选:本 SKILL.md 所在目录(marketplace/plugin 安装时同样适用)
SKILL_DIR="${CLAUDE_SKILL_DIR:-<把这里换成 SKILL.md 的父目录>}"
PH="$SKILL_DIR/scripts/ph.py"

# 兜底 1:常见全局安装位置
if [ ! -f "$PH" ]; then
  for d in \\
    "$HOME/.claude/skills/printing-helper" \\
    "$HOME/.codex/skills/printing-helper" \\
    "$HOME/.hermes/skills/printing-helper" \\
    "$HOME/.agents/skills/printing-helper"; do
    if [ -f "$d/scripts/ph.py" ]; then PH="$d/scripts/ph.py"; break; fi
  done
fi

# 兜底 2:插件缓存等非标准位置
if [ ! -f "$PH" ]; then
  PH="$(find "$HOME/.claude" "$HOME/.codex" "$HOME/.hermes" \\
    -type f -path '*/printing-helper/scripts/ph.py' 2>/dev/null | head -n1)"
fi
```

> 从插件市场安装时,技能位于插件缓存目录;直接使用 Agent 加载到的目录,不要硬编码 `~/.claude`。'''

SOURCE_LOCATION_SECTION = '''## 位置与数据

```bash
PH="$HOME/.claude/skills/printing-helper/scripts/ph.py"
```'''

INSTALL_SECTION = """

## 安装与分发

本技能自带跨 Agent 安装器 `scripts/install_agent.py`，可从任意一个 Agent 安装到另外两个：

```bash
python3 "$SKILL_DIR/scripts/install_agent.py" --target all
python3 "$SKILL_DIR/scripts/install_agent.py" --target codex --mode copy
python3 "$SKILL_DIR/scripts/install_agent.py" --target hermes --hermes-profile all
```

在源码仓库中还可以构建分发市场（marketplace）：

```bash
python3 scripts/market.py build --out dist        # 生成 Claude/Codex/Hermes 市场产物
python3 scripts/market.py install-commands        # 查看三个 Agent 的安装命令
```

分发设计见仓库 `docs/marketplace.md`。
"""


def augment_skill_md(text: str, version: str) -> str:
    """在源码 SKILL.md 基础上注入 frontmatter 元数据、跨 Agent 说明与分发章节。"""
    text = _replace_once(
        text,
        "allowed-tools: Bash, Read",
        f'metadata:\n  version: "{version}"\n  hermes:\n'
        f"    tags: [{', '.join(TAGS)}]\n"
        "allowed-tools: Bash, Read",
        "SKILL.md(frontmatter)",
    )
    text = _replace_once(
        text,
        "把文件排版后交给用户已登记的打印机。脚本负责确定性工作;你负责理解意图、"
        "解析打印机别名、展示摘要并取得确认。\n",
        "把文件排版后交给用户已登记的打印机。脚本负责确定性工作;你负责理解意图、"
        "解析打印机别名、展示摘要并取得确认。\n\n"
        "本技能同时支持 **Claude Code、Codex 与 Hermes Agent**。"
        "脚本始终位于本 SKILL.md 同级的 `scripts/` 目录。\n",
        "SKILL.md(跨 Agent 说明)",
    )
    text = _replace_once(text, SOURCE_LOCATION_SECTION, SKILL_DIR_BLOCK, "SKILL.md(位置与数据)")
    return _replace_once(
        text,
        "更多排错见 `references/troubleshooting.md`。",
        "更多排错见 `references/troubleshooting.md`。" + INSTALL_SECTION,
        "SKILL.md(安装与分发)",
    )


def augment_printer_uri(text: str) -> str:
    return _replace_once(
        text,
        'PH="$HOME/.claude/skills/printing-helper/scripts/ph.py"',
        "# SKILL_DIR = 本技能目录(见 SKILL.md「位置与数据」)\n"
        'PH="$SKILL_DIR/scripts/ph.py"',
        "printer-uri.md",
    )


# 各 Agent 的 manifest -------------------------------------------------------

def claude_marketplace(version: str) -> dict:
    return {
        "$schema": "https://anthropic.com/claude-code/marketplace.schema.json",
        "name": MARKET_NAME,
        "description": DESCRIPTION,
        "owner": OWNER,
        "metadata": {"description": DESCRIPTION, "version": version},
        "plugins": [
            {
                "name": SKILL_NAME,
                "description": DESCRIPTION,
                "source": "./",
                "version": version,
                "author": OWNER,
                "category": "productivity",
                "tags": TAGS,
            }
        ],
    }


def agents_marketplace(version: str) -> dict:
    return {
        "name": MARKET_NAME,
        "description": DESCRIPTION,
        "owner": OWNER,
        "plugins": [
            {
                "name": SKILL_NAME,
                "description": DESCRIPTION,
                "source": "./",
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "version": version,
                "category": "productivity",
                "tags": TAGS,
            }
        ],
    }


def claude_plugin(version: str) -> dict:
    return {
        "name": SKILL_NAME,
        "description": DESCRIPTION,
        "version": version,
        "author": OWNER,
        "skills": "./skills",
        "homepage": HOMEPAGE,
        "repository": HOMEPAGE,
    }


def codex_plugin(version: str) -> dict:
    return {
        "name": SKILL_NAME,
        "description": DESCRIPTION,
        "version": version,
        "author": OWNER,
        "homepage": HOMEPAGE,
    }


DIST_README = """# printing-helper marketplace

AI 打印助手：识别并记忆打印机，支持 txt/docx/pdf/图片、边距与多图拼版，通过 CUPS/IPP 或 raw socket 9100 发送。

版本: `{version}` · 技能目录: `skills/printing-helper`

这是由 `scripts/market.py build` 生成的多 Agent 分发仓库。同一份内容同时包含：

- Claude Code marketplace：`.claude-plugin/marketplace.json`
- Codex marketplace：`.agents/plugins/marketplace.json`
- Hermes Agent tap：`skills/printing-helper/SKILL.md`

## 安装

```text
Claude Code:
  /plugin marketplace add example/printing-helper-market
  /plugin install printing-helper@printing-helper-market

Codex:
  codex plugin marketplace add example/printing-helper-market
  codex plugin add printing-helper@printing-helper-market

Hermes Agent:
  hermes skills tap add example/printing-helper-market
  hermes skills install example/printing-helper-market/skills/printing-helper
```

找不到可用仓库名时，把 `<owner>/printing-helper-market` 换成实际仓库。

## 直接安装（不走 marketplace）

- Claude Code：把 `skills/printing-helper` 链接/复制到 `~/.claude/skills/printing-helper`
- Codex：把 `skills/printing-helper` 链接/复制到 `~/.codex/skills/printing-helper`
- Hermes Agent：`hermes skills install <owner>/<repo>/skills/printing-helper`

Agent 重启或开启新会话后生效。
"""


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def build(out: Path) -> dict:
    """生成完整的分发包,返回 {文件名: 版本} 摘要。"""
    if not SRC_SKILL.is_dir():
        raise MarketError(f"技能源码目录不存在: {SRC_SKILL}")
    version = _read_version()

    skill_out = out / "skills" / SKILL_NAME
    if skill_out.exists():
        shutil.rmtree(skill_out)
    shutil.copytree(SRC_SKILL, skill_out,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    skill_md = skill_out / "SKILL.md"
    skill_md.write_text(augment_skill_md(skill_md.read_text(encoding="utf-8"), version),
                        encoding="utf-8")
    printer_uri = skill_out / "references" / "printer-uri.md"
    printer_uri.write_text(augment_printer_uri(printer_uri.read_text(encoding="utf-8")),
                           encoding="utf-8")

    _write_json(out / ".claude-plugin" / "marketplace.json", claude_marketplace(version))
    _write_json(out / ".claude-plugin" / "plugin.json", claude_plugin(version))
    _write_json(out / ".agents" / "plugins" / "marketplace.json", agents_marketplace(version))
    _write_json(out / ".codex-plugin" / "plugin.json", codex_plugin(version))

    out.mkdir(parents=True, exist_ok=True)
    (out / "VERSION").write_text(version + "\n", encoding="utf-8")
    (out / "README.md").write_text(DIST_README.format(version=version), encoding="utf-8")
    return {"version": version, "out": str(out)}


def install_commands() -> str:
    return (
        "Claude Code:\n"
        f"  /plugin marketplace add example/{MARKET_NAME}\n"
        f"  /plugin install {SKILL_NAME}@{MARKET_NAME}\n"
        "\n"
        "Codex:\n"
        f"  codex plugin marketplace add example/{MARKET_NAME}\n"
        f"  codex plugin add {SKILL_NAME}@{MARKET_NAME}\n"
        "\n"
        "Hermes Agent:\n"
        f"  hermes skills tap add example/{MARKET_NAME}\n"
        f"  hermes skills install example/{MARKET_NAME}/skills/{SKILL_NAME}\n"
        "\n"
        "找不到可用仓库名时，把 example 换成实际的 <owner>。"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建 printing-helper 多 Agent 分发包")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="从 skill/ 生成 marketplace 分发包")
    p_build.add_argument("--out", default=str(REPO_ROOT / "dist"), help="输出目录 (默认 dist)")

    sub.add_parser("install-commands", help="打印三个 Agent 的安装命令")

    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            summary = build(Path(args.out))
            print(f"已生成 {summary['out']} (版本 {summary['version']})")
            print("  .claude-plugin/  .agents/plugins/  .codex-plugin/  skills/printing-helper")
        else:
            print(install_commands())
    except MarketError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
