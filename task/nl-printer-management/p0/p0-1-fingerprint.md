# p0-1 设备指纹 `derive_fingerprint` 与物理设备分组

- 状态: done
- 阶段: P0
- 依赖: 无
- 方案章节: §7、§9、§13.1

## 目标

让发现结果能按物理设备归并:本机 3 个 LJ1020 CUPS 队列(同 serial `FN2E7D0`)归为 1 台物理设备。

## 实现要点

1. 新增纯函数 `derive_fingerprint(uri_or_fields) -> dict`,放在 `discover.py` 或独立模块(如 `fingerprint.py`),按优先级取第一个可用:
   - `serial`:从 `usb://...?serial=`、`hp:/...?serial=` 提取 → `usb:<vendor>:<model>:<serial>`
   - `device_id`:`lpinfo -v` / IEEE 1284 字符串中的 `SERN:` / `MFG:` / `MDL:`
   - `host:port`:`socket://` / `ipp://` → `net:<host>:<port>`
   - 兜底:`queue:<队列名>`
2. 物理设备 id:`dev-<serial 或 host-port 的小写摘要>`,例 `dev-fn2e7d0`
3. 分组 `group_physical_devices(local, network) -> list[dict]`:
   - 同 `serial` 的多个 CUPS 队列归并
   - `preferred_queue`:PPD 含 `foo2zjs`/驱动链完整优先 → `idle` 状态 → 名称最短
   - 输出结构见方案 §5.1 `physical_devices[]`:`id`/`fingerprint`/`model`/`serial`/`queues`/`preferred_queue`/`reason`
   - 只影响展示与建议,不自动删除/合并注册表条目
4. 读取队列 PPD 可复用 `detect.read_ppd(queue)`

## 验收

- [x] `derive_fingerprint` 对 `usb://HP/LaserJet%201020?serial=FN2E7D0`、`hp:/usb/HP_LaserJet_1020?serial=FN2E7D0` 输出同一 `fingerprint`
- [x] `socket://192.168.1.42:9100` → `net:192.168.1.42:9100`
- [x] 无任何可用线索 → `queue:<name>`
- [x] 3 个 LJ1020 队列 + 1 个 socket 设备 → 2 个 `physical_devices`,`preferred_queue` 选到含 foo2zjs 的队列
- [x] 单元测试覆盖 4 种 URI(见 p3-1)
