# NL 打印机管理任务拆解

> 来源方案:`docs/nl-printer-management.md`(2026-12-20,状态:待实现)
> 拆解日期:2026-12-20

## 文档约定

- 每个任务一个文件,文件名即任务 ID:`<阶段>-<序号>-<slug>.md`
- 状态:`todo` / `doing` / `done`;完成时在任务文件头部改为 `done`,并回填“完成说明”
- 阶段依赖:`base` 必须最先完成;`p0` → `p1` / `p2` 可部分并行;`p3` 收尾
- 代码路径均相对仓库根;`skill/scripts/` = `skill/printing-helper-skill/scripts/`

## 任务总览

| ID | 阶段 | 任务 | 主要文件 | 依赖 |
|---|---|---|---|---|
| [base-1](base/base-1-market-build-compat.md) | 前置 | 修复 `market.py` 对通用版 `SKILL.md` 的构建锚点 | `scripts/market.py` | — |
| [p0-1](p0/p0-1-fingerprint.md) | P0 | 设备指纹 `derive_fingerprint` 与分组 `physical_devices` | `skill/scripts/discover.py`(或新模块) | — |
| [p0-2](p0/p0-2-discover-enhance.md) | P0 | `printer discover` 增强:`status`/`suggested_add`/`--timeout`/`--no-network` | `discover.py`, `ph.py` | p0-1 |
| [p0-3](p0/p0-3-printer-search.md) | P0 | 新增 `printer search`(统一只读搜索) | 新模块 `search.py`(或 `registry.py`+`ph.py`) | p0-1, p0-2 |
| [p0-4](p0/p0-4-default-show.md) | P0 | `printer default --show`:读取注册表/CUPS 系统默认与一致性 | `ph.py`, `discover.py` | — |
| [p0-5](p0/p0-5-skill-md-triggers.md) | P0 | `SKILL.md` 触发词补充、说法映射表、退出码 7 语义扩展 | `skill/printing-helper-skill/SKILL.md` | — |
| [p1-1](p1/p1-1-dryrun-helper.md) | P1 | 统一 `--dry-run` 预演(`would_write` 形状)与确认门禁工具 | `ph.py`(新 helper) | p0-5(语义) |
| [p1-2](p1/p1-2-printer-alias.md) | P1 | 新增 `printer alias`(增删别名、冲突检测) | `registry.py`, `ph.py` | p1-1 |
| [p1-3](p1/p1-3-add-enhance.md) | P1 | `printer add` 增强:`--from-discovery`/`--no-default`/`--dry-run`/`auto_default` | `ph.py`, `registry.py`, `discover.py` | p0-2, p1-1 |
| [p1-4](p1/p1-4-setup-audit.md) | P1 | 设置类动作审计(`jobs.jsonl`: `action=setup/alias/default`) | `ph.py`, `registry.py`, `jobs.py` | p1-2, p1-3 |
| [p1-5](p1/p1-5-skill-md-workflow.md) | P1 | `SKILL.md` 补 setup / default 工作流、确认摘要必含字段 | `SKILL.md` | p0-5, p1-1 |
| [p2-1](p2/p2-1-default-scope.md) | P2 | `printer default --scope registry\|system\|both` 与 CUPS 系统默认同步 | `registry.py`, `ph.py`, 新模块(系统默认) | p0-4, p1-1 |
| [p2-2](p2/p2-2-schema-v3.md) | P2 | 注册表 schema v3 迁移:`fingerprint`/`physical_device`/`default_scope` | `registry.py` | p0-1 |
| [p2-3](p2/p2-3-default-consistency.md) | P2 | `--show` 一致性告警与 `recommendation`;`add --default` 与 `scope both` 等价 | `ph.py`, `registry.py` | p2-1 |
| [p3-1](p3/p3-1-tests.md) | P3 | 测试补齐(单元 / CLI 契约 / 系统默认 mock)与验收标准逐条验证 | `tests/` | p0-*, p1-*, p2-* |
| [p3-2](p3/p3-2-docs-dist.md) | P3 | README、`references/printer-uri.md`、`dist/` 重构建、方案文档状态更新 | `README.md`, `references/`, `dist/` | 全部完成 |

## 阶段说明

- **base**:解除构建链路阻塞(上次同步 `SKILL.md` 后 `market.py build` 锚点失败,4 个测试红)
- **P0**:搜索可用、发现结果可解释(`p0-1`~`p0-5`)
- **P1**:设置与命名可用(`p1-1`~`p1-5`)
- **P2**:默认语义统一(`p2-1`~`p2-3`)
- **P3**:可交付(`p3-1`~`p3-2`)

## 待用户确认(阻塞 p2-1 / p1-3 / p2-2 的细节,不阻塞 P0)

1. `--scope` 默认值:`both`(方案推荐)还是 `registry`(更保守)。
2. "把刚才找到的都登记一下"是否允许 Agent 批量执行(建议:逐个 `--dry-run` 汇总后一次确认)。
3. `physical_device` 归并结果是否持久化到注册表(建议:只存 `fingerprint`,分组每次派生)。
