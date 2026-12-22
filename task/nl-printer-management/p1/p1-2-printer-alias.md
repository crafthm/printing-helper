# p1-2 新增 `printer alias`

- 状态: done
- 阶段: P1
- 依赖: p1-1
- 方案章节: §4.4、§10

## 目标

支持“以后管它叫书房”这类追加/移除别名的操作。

## 实现要点

```
ph.py printer alias <reference> [--add <词> ...] [--remove <词> ...]
                    [--dry-run] [--json]
```

- `registry.py` 新增 `add_alias`/`remove_alias`(或带 `add`/`remove` 参数的单函数),复用 `add_printer` 中的去重合并逻辑
- 拒绝删除 `slot` 本身与最后一个别名 → `UsageError`(退出码 2)或按既有约定,记录在任务完成说明
- 别名冲突(该词已被另一 slot 占用,经 `_norm` 归一化比较)→ `PrinterError`(退出码 4)+ `payload` 带冲突 slot
- 新别名校验:`slugify` 同款字符集/长度规则,空字符串拒绝
- 支持 `--dry-run`(p1-1 统一形状,`would_write` 给出 `printers.json.<slot>.aliases` 前后值)
- 审计留到 p1-4

## 验收

- [x] 追加别名后 `printer resolve <新别名>` 命中该 slot
- [x] 冲突词返回退出码 4 并列出占用 slot,原注册表不变
- [x] 删除不存在的别名给出提示且退出码 0(保持幂等)或按实现约定,写入任务完成说明
- [x] `--dry-run` 不落盘
- [x] 单元测试 + CLI 契约测试

## 完成说明

- 删除不存在的别名:退出码 0(幂等),`warnings` 中给出 `别名不存在,无需删除: <alias>` 提示。
- 删除 slot 本身或最后一个别名:`UsageError`(退出码 2)。
- 别名冲突:`PrinterError`(退出码 4),`payload.conflicts` 列出 `[{"alias", "slot"}]`,注册表不变。
