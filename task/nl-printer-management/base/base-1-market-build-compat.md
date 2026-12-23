# base-1 `market.py` 兼容通用版 `SKILL.md`

- 状态: done
- 阶段: 前置
- 来源: 未列入方案;因源 `SKILL.md` 已同步为通用版本,`scripts/market.py build` 锚点失配导致 4 个测试失败,必须先修复

## 背景

`skill/printing-helper-skill/SKILL.md` 已与 `dist/` 通用版本一致(含 `metadata.hermes.tags`、
`SKILL_DIR="${CLAUDE_SKILL_DIR:-...}"` 定位块、"安装与分发"一节)。`market.py` 的
`augment_skill_md` 仍假设源文件是旧版(硬编码 `~/.claude`、无 metadata),`_replace_once` 找不到锚点直接报 `MarketError`。

## 范围

- `scripts/market.py`:
  - frontmatter metadata:已有则替换(按 `allowed-tools:` 前定位),否则插入
  - 跨 Agent 说明行 / `SKILL_DIR` 定位块 / "安装与分发"节:已存在则跳过
  - `augment_printer_uri`:锚点已替换时幂等返回
- 不改 `dist/` 产物内容;不改测试期望

## 验收

- [x] `python3 -m pytest -q` 全绿(126 passed)
- [x] `market.build(tmp)` 与已提交 `dist/` 字节一致

## 完成说明

已修改 `scripts/market.py`(新增 `_upsert_hermes_metadata`,各注入点改为幂等判断)。
