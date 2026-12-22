# p1-4 设置类动作审计

- 状态: done
- 阶段: P1
- 依赖: p1-2, p1-3
- 方案章节: §9、§10

## 目标

登记/别名/设默认/系统默认同步都进 `jobs.jsonl`,与打印审计共用日志格式。

## 实现要点

- 写操作成功(非 dry-run)时调用 `jobs.audit`,记录:
  - `action`: `setup`(add)/`alias`(printer alias)/`default`(printer default)
  - `printer`: slot
  - `before` / `after`: 变更的关键字段(`aliases`、`default`、`raw_format` 等)
  - `scope`(default 命令)、`dry_run`(恒为 false 的记录;dry-run 不写审计)
- `ph.py jobs --limit N` 的人类输出兼容非打印 action(`pages`/`copies` 为空时显示 `-`)
- 可增加 `jobs` 过滤参数(可选,非必须;不破坏现有输出)

## 验收

- [x] add/alias/default 后 `jobs.jsonl` 各新增一条对应 action 记录,含 before/after
- [x] `ph.py jobs --json` 能列出这些记录
- [x] dry-run 不写审计
- [x] 现有 jobs 测试不回归
