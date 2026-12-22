# p0-4 `printer default --show`

- 状态: done
- 阶段: P0
- 依赖: 无(p2-3 会扩展一致性告警)
- 方案章节: §4.5、§5.3、§8

## 目标

读出现状:注册表默认与 CUPS 系统默认分别是哪台、是否一致。

## 实现要点

- `ph.py printer default --show [--json]`(当前 `reference` 为必选位置参数,需改为可选并校验二选一)
- 读取:
  - `registry_default`:`printers.json` 的 `default`
  - `system_default`:读 `lpstat -d`(`system default destination: <queue>`)或 `lpoptions -d`,解析不到时 `null`
- 输出:`registry_default`、`system_default`、`consistent`(`registry_default` 对应条目的 `queue` 与 `system_default` 相等,或两者均为空)
- socket 传输条目与 CUPS 队列关联判断:用条目 `queue` 字段;无 `queue` 时 `consistent` 仅比较注册表侧并在 `warnings` 说明
- 只读,不写任何文件
- 注意:不引入 p2-1 的 `recommendation` 逻辑,留到 p2-3

## 验收

- [x] `printer default --show --json` 输出 `registry_default`/`system_default`/`consistent`
- [x] `lpstat` 不可用时 `system_default: null` + `warnings`,退出码 0
- [x] 不传 `--show` 也不传 `reference` 时报用法错误(退出码 2)
- [x] 不写任何文件
