# NL 打印机管理任务清单（TODO）

> 来源:`docs/nl-printer-management.md`(找打印机 → 登记/命名 → 设默认)
> 详细规格与验收见各任务文件;按阶段顺序推进。
> 实现期确认: `--scope` 默认 `registry`(保守);不做专门批量登记；`physical_device` 落盘；详见 `docs/nl-printer-management.md` §15

## 前置

- [x] base-1 `market.py` 兼容通用版 `SKILL.md` —— [详细](base/base-1-market-build-compat.md)

## P0 搜索可用、发现可解释

- [x] p0-1 设备指纹 `derive_fingerprint` 与物理设备分组 —— [详细](p0/p0-1-fingerprint.md)
- [x] p0-2 `printer discover` 增强(指纹/分组/status/suggested_add/--timeout/--no-network) —— [详细](p0/p0-2-discover-enhance.md)
- [x] p0-3 新增 `printer search`(统一只读搜索) —— [详细](p0/p0-3-printer-search.md)
- [x] p0-4 `printer default --show`(对比注册表与 CUPS 系统默认) —— [详细](p0/p0-4-default-show.md)
- [x] p0-5 `SKILL.md` 触发词、说法映射表、消歧规则、退出码 7 扩展 —— [详细](p0/p0-5-skill-md-triggers.md)

## P1 设置与命名可用

- [x] p1-1 `--dry-run` 预演统一形状与确认门禁 helper —— [详细](p1/p1-1-dryrun-helper.md)
- [x] p1-2 新增 `printer alias`(增删别名、冲突检测) —— [详细](p1/p1-2-printer-alias.md)
- [x] p1-3 `printer add` 增强(`--from-discovery` / `--no-default` / `--dry-run`) —— [详细](p1/p1-3-add-enhance.md)
- [x] p1-4 设置类动作写入 `jobs.jsonl` 审计 —— [详细](p1/p1-4-setup-audit.md)
- [x] p1-5 `SKILL.md` 工作流与确认摘要 —— [详细](p1/p1-5-skill-md-workflow.md)

## P2 默认语义统一

- [x] p2-1 `printer default --scope` 与 CUPS 系统默认同步 —— [详细](p2/p2-1-default-scope.md)
- [x] p2-2 注册表 schema v3 迁移(条目带 fingerprint) —— [详细](p2/p2-2-schema-v3.md)
- [x] p2-3 默认一致性告警与 `add --default` 等价 —— [详细](p2/p2-3-default-consistency.md)

## P3 测试与交付

- [x] p3-1 测试补齐与验收(对照方案 §13.2 验收标准 1~7) —— [详细](p3/p3-1-tests.md)
- [x] p3-2 文档、`dist/` 重构建与方案状态更新 —— [详细](p3/p3-2-docs-dist.md)

## 依赖关系

```
base-1 ─(已完成)
P0: p0-1 → p0-2 → p0-3 ; p0-4 ; p0-5
P1: p0-5 → p1-1 → p1-2 ; p0-2 → p1-3 → p1-4 ; p1-1 → p1-5
P2: p0-4,p1-1 → p2-1 → p2-3 ; p0-1 → p2-2
P3: 全部 → p3-1 → p3-2
```
