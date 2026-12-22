# 功能测试用例开发任务拆解

> 来源：`tests/functional-test-plan.md`
> 目标：把 README 功能测试方案拆解为可逐项开发、评审和勾选的测试任务。
> 关键约束：**所有测试用例均不做实际打印**。所有发送相关用例必须使用 `--dry-run`、模拟发送层或 fake `lp`/socket；`SMOKE-*` 实机冒烟不纳入本 TODO。

## 约定

- 功能测试文件统一放在 `tests/test_functional_*.py`，复用 `tests/conftest.py`。
- 每个用例在测试函数名或 docstring 中标注测试方案中的 Case ID，例如 `EV-01`、`CF-05`。
- 所有测试使用独立的 `PH_DATA_DIR`，不得读写真实打印机注册表、偏好和作业历史。
- 默认测试集禁止访问真实网络打印机、真实 CUPS 队列和真实 `lp`/socket 发送。
- 需要 Chrome 的用例在无 Chrome 环境中 `skip`；需要 CUPS 的用例使用 mock。
- 禁止新增任何会调用真实 `lp`、真实 CUPS 队列或真实 socket 打印机的测试。

## 建议文件组织

```text
tests/
├── conftest.py
├── functional-test-plan.md
├── test_functional_environment.py
├── test_functional_printers.py
├── test_functional_inputs_layout.py
├── test_functional_send.py
├── test_functional_prefs_jobs.py
├── test_functional_limits.py
└── test_functional_install.py
```

## 任务顺序

```text
FT-00 公共设施
  ├─ FT-01 环境自检
  ├─ FT-02 打印机登记与解析
  │   ├─ FT-03 搜索与发现
  │   └─ FT-04 别名与默认
  ├─ FT-05 多类型输入
  │   ├─ FT-06 排版控制
  │   └─ FT-07 图片与 N-up
  ├─ FT-08 预览、确认与发送
  │   └─ FT-09 传输与 raw 流
  ├─ FT-10 偏好与优先级
  ├─ FT-11 作业历史与审计
  ├─ FT-12 多 Agent 安装与卸载
  └─ FT-13 已知限制与异常
        └─ FT-14 回归与验收
```
