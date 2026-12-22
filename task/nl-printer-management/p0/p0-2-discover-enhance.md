# p0-2 `printer discover` 增强

- 状态: done
- 阶段: P0
- 依赖: p0-1
- 方案章节: §4.2、§5.1、§7

## 目标

保持 `local` / `network` / `warnings` 原字段不变,向后兼容地增加指纹、分组、登记状态与登记建议。

## 实现要点

- `discover.discover(timeout=5.0, network=True)` 或新增参数:
  - `--timeout <秒>` 透传给 `discover_network`(当前硬编码 5 s)
  - `--no-network` 只做 `lpstat`,跳过 `ippfind`/`avahi-browse`
- `local[]` 每项新增字段:
  - `fingerprint`、`physical_device`
  - `status`:`registered`(注册表能找到对应条目)/`new`
  - `registered_as`:对应 slot 或 `null`
  - `suggested_add`:`slot`、`args`(可直接拼进 `printer add` 的 argv)、`raw_format`、`evidence`、`confidence`
    - raw_format 判定顺序:PPD(`detect.stream_from_ppd`)→ `detect.model_candidates(model)` → `"cups"`/`"pdf"`
    - slot 生成复用 `registry.make_slot`
- 顶层新增 `physical_devices[]`(p0-1 分组结果)
- JSON 老字段不删不改;只增
- 人类输出 `_human_discover` 增加按物理设备分组展示与“已登记/未登记”

## 验收

- [x] `discover --json` 含 `physical_devices[]`,`local[]` 每项含上述新增字段
- [x] `--no-network` 不调用 `ippfind`/`avahi-browse`(mock 断言)
- [x] `--timeout 2` 传给 `discover_network`
- [x] 演示数据(4 队列)输出 2 台物理设备;已登记项 `status=registered`,`registered_as` 正确
- [x] 现有 discover 相关测试不回归
