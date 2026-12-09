# printing-helper marketplace

AI 打印助手：识别并记忆打印机，支持 txt/docx/pdf/图片、边距与多图拼版，通过 CUPS/IPP 或 raw socket 9100 发送。

版本: `1.1.0` · 技能目录: `skills/printing-helper`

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
