# printing-helper-skill marketplace

AI 打印助手：识别并记忆打印机，支持 txt/docx/pdf/图片、边距与多图拼版，通过 CUPS/IPP 或 raw socket 9100 发送。

版本: `1.2.0` · 技能目录: `skills/printing-helper-skill`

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
