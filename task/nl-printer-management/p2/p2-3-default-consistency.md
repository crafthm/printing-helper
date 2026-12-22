# p2-3 默认一致性告警与 `add --default` 等价

- 状态: done
- 阶段: P2
- 依赖: p2-1
- 方案章节: §8、§4.5

## 目标

两侧默认不一致时给出建议但不自动对齐;`add --default` 与 `printer default --scope both` 行为一致。

## 实现要点

- `printer default --show --json` 增加 `recommendation`(通常建议把注册表对齐到系统默认),由用户决定,不自动对齐
- `printer default` 非 `--scope` 显式指定时的默认行为与 `--scope` 默认值(p2-1 待确认项)一致
- `add --default` 等价于 `printer default <slot> --scope both`,避免两条路径行为分叉;
  若同步系统默认失败,`add` 的 payload 带 `warnings` 与 `consistent: false`
- `physical_device` 分组每次从发现结果派生,不依赖注册表持久化

## 验收

- [x] 注册表默认与系统默认不一致时 `--show` 给出 `recommendation`,且不修改任何状态
- [x] `add --default` 与 `add` + `default --scope both` 结果一致(单测对比)
- [x] 系统默认同步失败时 `add` 仍成功登记并带 warnings
