#!/usr/bin/env python3
"""构建多 Agent marketplace 分发包(dist/)。

以 skill/printing-helper-skill 为单一事实来源,生成同一份内容的三种分发形态:

- Claude Code marketplace:.claude-plugin/marketplace.json + plugin.json
- Codex marketplace:      .agents/plugins/marketplace.json + .codex-plugin/plugin.json
- Hermes Agent tap:       skills/printing-helper-skill/SKILL.md

用法:

    python3 scripts/market.py build --out dist        # 生成市场产物
    python3 scripts/market.py install-commands        # 查看三个 Agent 的安装命令

版本号从 skill/printing-helper-skill/scripts/ph.py 的 ``VERSION`` 读取,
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
SRC_SKILL = REPO_ROOT / "skill" / "printing-helper-skill"

MARKET_NAME = "printing-helper-skill-market"
SKILL_NAME = "printing-helper-skill"
OWNER = {"name": "printing-helper-skill contributors", "url": "https://github.com/example"}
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
    "$HOME/.claude/skills/printing-helper-skill" \\
    "$HOME/.codex/skills/printing-helper-skill" \\
    "$HOME/.hermes/skills/printing-helper-skill" \\
    "$HOME/.agents/skills/printing-helper-skill"; do
    if [ -f "$d/scripts/ph.py" ]; then PH="$d/scripts/ph.py"; break; fi
  done
fi

# 兜底 2:插件缓存等非标准位置
if [ ! -f "$PH" ]; then
  PH="$(find "$HOME/.claude" "$HOME/.codex" "$HOME/.hermes" \\
    -type f -path '*/printing-helper-skill/scripts/ph.py' 2>/dev/null | head -n1)"
fi
```

> 从插件市场安装时,技能位于插件缓存目录;直接使用 Agent 加载到的目录,不要硬编码 `~/.claude`。'''

SOURCE_LOCATION_SECTION = '''## 位置与数据

```bash
PH="$HOME/.claude/skills/printing-helper-skill/scripts/ph.py"
```'''

# 新版源 SKILL.md 已自带通用目录定位,不再需要替换
_GENERIC_LOCATION_MARK = 'SKILL_DIR="${CLAUDE_SKILL_DIR:-'
_CROSS_AGENT_LINE = (
    "本技能同时支持 **Claude Code、Codex 与 Hermes Agent**。"
    "脚本始终位于本 SKILL.md 同级的 `scripts/` 目录。"
)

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


def _upsert_hermes_metadata(text: str, version: str) -> str:
    block = (f'metadata:\n  version: "{version}"\n  hermes:\n'
             f"    tags: [{', '.join(TAGS)}]\n")
    if "\nmetadata:\n" in text:
        pattern = re.compile(r"\nmetadata:\n(?:  [^\n]*\n){2,3}(?=allowed-tools:)")
        matches = list(pattern.finditer(text))
        if len(matches) == 1:
            start, end = matches[0].span()
            return text[:start] + "\n" + block + text[end:]
        raise MarketError(
            f"SKILL.md(frontmatter): 已有 metadata 块但无法唯一定位(匹配 {len(matches)} 次)"
        )
    return _replace_once(text, "allowed-tools: Bash, Read", block + "allowed-tools: Bash, Read",
                         "SKILL.md(frontmatter)")


def augment_skill_md(text: str, version: str) -> str:
    """在源码 SKILL.md 基础上注入 frontmatter 元数据、跨 Agent 说明与分发章节。

    兼容两代源文件:旧版硬编码 ``~/.claude`` 路径,需替换为通用目录定位块;
    新版源文件已是通用版本,对应位置直接跳过,只补 metadata。
    """
    text = _upsert_hermes_metadata(text, version)
    if _CROSS_AGENT_LINE not in text:
        text = _replace_once(
            text,
            "把文件排版后交给用户已登记的打印机。脚本负责确定性工作;你负责理解意图、"
            "解析打印机别名、展示摘要并取得确认。\n",
            "把文件排版后交给用户已登记的打印机。脚本负责确定性工作;你负责理解意图、"
            "解析打印机别名、展示摘要并取得确认。\n\n" + _CROSS_AGENT_LINE + "\n",
            "SKILL.md(跨 Agent 说明)",
        )
    if _GENERIC_LOCATION_MARK not in text:
        text = _replace_once(text, SOURCE_LOCATION_SECTION, SKILL_DIR_BLOCK,
                             "SKILL.md(位置与数据)")
    if "## 安装与分发" not in text:
        text = _replace_once(
            text,
            "更多排错见 `references/troubleshooting.md`。",
            "更多排错见 `references/troubleshooting.md`。" + INSTALL_SECTION,
            "SKILL.md(安装与分发)",
        )
    return text


def augment_printer_uri(text: str) -> str:
    anchor = 'PH="$HOME/.claude/skills/printing-helper-skill/scripts/ph.py"'
    if anchor not in text:
        if 'PH="$SKILL_DIR/scripts/ph.py"' in text:
            return text
        raise MarketError("printer-uri.md: 找不到 PH 定位锚点")
    return _replace_once(
        text,
        anchor,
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


DIST_README = """# printing-helper-skill marketplace

AI 打印助手：识别并记忆打印机，支持 txt/docx/pdf/图片、边距与多图拼版，通过 CUPS/IPP 或 raw socket 9100 发送。

版本: `{version}` · 技能目录: `skills/printing-helper-skill`

这是由 `scripts/market.py build` 生成的多 Agent 分发仓库。同一份内容同时包含：

- Claude Code marketplace：`.claude-plugin/marketplace.json`
- Codex marketplace：`.agents/plugins/marketplace.json`
- Hermes Agent tap：`skills/printing-helper-skill/SKILL.md`

## 环境要求

**安装技能 ≠ 安装依赖**：上面三种安装方式都只是把 `skills/printing-helper-skill`
目录复制/链接到 Agent 的技能目录，安装时刻没有任何依赖安装步骤。

| 层 | 内容 | 由谁准备 |
|---|---|---|
| L1 Python 包 | PyMuPDF、Pillow、markdown、mammoth（见 `skills/printing-helper-skill/scripts/requirements.txt`） | **首次使用时自动补齐**：技能先跑 `ph.py doctor --json`，向您列出缺失项；确认后由 Agent 执行 `ph.py bootstrap --yes`，装到 `~/.local/share/printing-helper-skill/venv`（不改动系统 Python，绕开 PEP 668） |
| L2 系统组件 | Chrome/Chromium、CUPS、ghostscript、foo2zjs 驱动、avahi/ippfind | **需客户自行预装**（sudo + 包管理器，技能不会也不应提权）；缺失时 `doctor` 只输出命令 |
| L3 运行时数据 | `~/.local/share/printing-helper-skill/` 下的注册表、偏好、作业目录 | 已自动创建；可用 `PH_DATA_DIR` 覆盖 |

Ubuntu/Debian 上 L2 的示例（请自行执行）：

```bash
sudo apt install chromium cups-client ghostscript printer-driver-foo2zjs avahi-utils cups-browsed
```

- 无 Chrome/Chromium：txt/md/docx/html 排版失败（退出码 5）。
- 无 CUPS (`lpstat`/`lp`)：本机队列发现结果为空，无法经队列发送。
- 无 `foo2zjs-wrapper`：HP LaserJet 1020 等 host-based 机型无法转换 ZJS 原生流。
- `ippfind`/`avahi-browse` 只影响网络打印机发现，缺失仅记入 warnings。

Python 3 需自带 `venv`/`ensurepip`；客户机若无网络，请预先按 `requirements.txt` 装好 L1，
或在首次使用时让 Agent 给出离线安装清单。

## 安装

```text
Claude Code:
  /plugin marketplace add example/printing-helper-skill-market
  /plugin install printing-helper-skill@printing-helper-skill-market

Codex:
  codex plugin marketplace add example/printing-helper-skill-market
  codex plugin add printing-helper-skill@printing-helper-skill-market

Hermes Agent:
  hermes skills tap add example/printing-helper-skill-market
  hermes skills install example/printing-helper-skill-market/skills/printing-helper-skill
```

找不到可用仓库名时，把 `<owner>/printing-helper-skill-market` 换成实际仓库。

## 直接安装（不走 marketplace）

- Claude Code：把 `skills/printing-helper-skill` 链接/复制到 `~/.claude/skills/printing-helper-skill`
- Codex：把 `skills/printing-helper-skill` 链接/复制到 `~/.codex/skills/printing-helper-skill`
- Hermes Agent：`hermes skills install <owner>/<repo>/skills/printing-helper-skill`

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
    parser = argparse.ArgumentParser(description="构建 printing-helper-skill 多 Agent 分发包")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="从 skill/ 生成 marketplace 分发包")
    p_build.add_argument("--out", default=str(REPO_ROOT / "dist"), help="输出目录 (默认 dist)")

    sub.add_parser("install-commands", help="打印三个 Agent 的安装命令")

    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            summary = build(Path(args.out))
            print(f"已生成 {summary['out']} (版本 {summary['version']})")
            print("  .claude-plugin/  .agents/plugins/  .codex-plugin/  skills/printing-helper-skill")
        else:
            print(install_commands())
    except MarketError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
