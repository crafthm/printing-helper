#!/usr/bin/env python3
"""仓库级安装入口:把技能安装到 Claude Code / Codex / Hermes Agent。

这是 skill/printing-helper-skill/scripts/install_agent.py 的薄封装:所有参数原样
透传,默认从源码目录 skill/printing-helper-skill 安装(适合开发环境,配合
``--mode symlink`` 修改即时生效)。技能内也自带同一份安装器,已安装技能的
Agent 可以用它互相安装。

常用示例:

    python3 scripts/install.py                          # symlink 安装到全部 Agent
    python3 scripts/install.py --target codex --mode copy
    python3 scripts/install.py --hermes-profile all
    python3 scripts/install.py --uninstall --target claude
    python3 scripts/install.py --dry-run --json

完整参数说明见 install_agent.py --help。
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALLER = REPO_ROOT / "skill" / "printing-helper-skill" / "scripts" / "install_agent.py"


def main(argv: list[str] | None = None) -> int:
    if not INSTALLER.is_file():
        print(f"错误: 找不到安装器 {INSTALLER}", file=sys.stderr)
        return 1
    sys.argv = [str(INSTALLER), *(argv if argv is not None else sys.argv[1:])]
    runpy.run_path(str(INSTALLER), run_name="__main__")
    return 0  # 实际退出码由 install_agent.main 的 SystemExit 决定


if __name__ == "__main__":
    sys.exit(main())
