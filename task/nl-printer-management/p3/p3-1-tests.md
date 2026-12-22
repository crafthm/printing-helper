# p3-1 测试补齐与验收

- 状态: done
- 阶段: P3
- 依赖: p0-*, p1-*, p2-*
- 方案章节: §13

## 目标

测试覆盖方案验收标准 1~7,全部用例不执行 `send/run/calibrate --yes`。

## 实现要点

- **单元**:
  - `derive_fingerprint` 4 种 URI 提取
  - `physical_devices` 分组与 `preferred_queue` 选择
  - `status` 判定(registered/new/stale)
  - `scope` 降级逻辑
  - 别名冲突检测
  - `--dry-run` 不落盘
  - schema v2→v3 内存迁移
- **CLI 契约**(`tests/test_cli.py` 风格,`PH_DATA_DIR` 隔离 + monkeypatch `lpstat`/`lpoptions`/`ippfind`):
  - `printer search` 各筛选参数与只读契约
  - `printer add --from-discovery/--no-default/--dry-run`
  - `printer alias` 增删与冲突
  - `printer default --show/--scope/--dry-run`
- **系统默认 mock**:假 `lpoptions` 捕获 `-d`,断言 `both|registry|system` 调用次数
- 逐条对照 §13.2 验收标准 1~7 写测试或手动脚本;确认现有全部用例通过

## 验收

- [x] 现有 126 用例全部通过(baseline: `python3 -m pytest -q` → 126 passed)
- [x] 新增用例覆盖上述全部单元与契约点
- [x] 验收标准 1~7 每一条都有对应测试或记录(写在本任务“完成说明”)
- [x] `--json` 老字段不删不改(回归断言)
