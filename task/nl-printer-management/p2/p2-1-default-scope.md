# p2-1 `printer default --scope` 与 CUPS 系统默认同步

- 状态: done
- 阶段: P2
- 依赖: p0-4, p1-1
- 方案章节: §4.5、§8、§10
- 待确认: `--scope` 默认值 `both`(推荐)还是 `registry`(保守)

## 目标

“以后默认用书房那台”同时生效于工具默认与 CUPS 系统默认;两侧不一致可见。

## 实现要点

```
ph.py printer default <reference> [--scope registry|system|both]
                      [--dry-run] [--json]
```

- 新增系统默认模块函数(如 `system_default.py` 或放 `discover.py`/`transport.py`):
  - 读:`lpstat -d` / `lpoptions -d`
  - 写:`lpoptions -d <queue>`(仅 `transport=cups` 且有条目 `queue` 时)
  - 全部 `subprocess.run([...], shell=False)`;权限不足不自动提权,输出待执行命令
- `--scope both`:先原子写 `printers.json`(`registry.py` 的 tmp+replace),再调 `lpoptions -d`;
  第二步失败 → 保留第一步、`warnings` 记录不一致、`consistent: false`,并给出重试命令
- `--scope registry` / `system`:只改一侧
- 目标是 `socket` 且无 CUPS 队列 → `scope` 降级 `registry` + `warnings` 说明;提示
  `lpadmin -p <name> -E -v socket://... -m everywhere` 后再同步
- `--dry-run`:p1-1 形状,`would_write` 含 `printers.json` 与 `cups_system_default.command`
- 系统变更即使由 Agent 发起,也需经确认门禁(语义见 p0-5)

## 验收

- [x] mock `lpoptions` 捕获 `-d`,断言 `scope both|registry|system` 的调用次数
- [x] `both` 下第二步失败时注册表已写、`consistent: false`、给重试命令、退出码非 0(按 §11 为 4 或带 warnings;实现时明确并记录)
- [x] socket 无队列 → 降级 + warnings
- [x] 权限失败不调用 sudo、不自动执行
- [x] dry-run 零落盘、零系统改动
