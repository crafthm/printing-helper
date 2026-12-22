# p1-1 `--dry-run` 预演统一形状与确认门禁工具

- 状态: done
- 阶段: P1
- 依赖: p0-5(退出码 7 语义已写入 SKILL.md)
- 方案章节: §2.3、§5.3、§6、§11

## 目标

让 `printer add` / `printer alias` / `printer default` 共用一套“预演 → 展示 would_write → 确认后执行”的契约。

## 实现要点

- 在 `ph.py` 提供公共 helper,统一 `--dry-run` 输出形状(§5.3):
  ```json
  {
    "ok": true, "dry_run": true, "action": "default",
    "would_write": {"printers.json": {...}, "cups_system_default": {"queue": "...", "command": ["lpoptions", "-d", "..."]}},
    "scope": "both",
    "current": {...}, "warnings": [],
    "confirm_command": "python3 $PH printer default xiaobai-1020 --scope both --json"
  }
  ```
- `confirm_command` 由参数重建(不含 `--dry-run`)
- 写操作命令(`add`/`alias`/`default` 改状态时)支持 `--dry-run`,`--dry-run` 路径下**不调用** `save_printers`/`jobs.audit` 等任何落盘函数
- 探测类只读动作(如 socket TCP connect、lpoptions -l)允许在 dry-run 中执行
- 已有 `send`/`run`/`calibrate` 的 `--dry-run` 语义不动

## 验收

- [x] 新 helper 有单元测试: dry-run 前后 `PH_DATA_DIR` 文件字节不变
- [x] `would_write` 形状与 §5.3 一致
- [x] 现有 `send/run/calibrate --dry-run` 测试不回归
