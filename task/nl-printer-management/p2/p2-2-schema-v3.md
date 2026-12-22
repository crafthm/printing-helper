# p2-2 注册表 schema v3 迁移

- 状态: done
- 阶段: P2
- 依赖: p0-1
- 方案章节: §9、§10

## 目标

注册表条目携带设备指纹,支持后续状态比对与系统默认作用域记录。

## 实现要点

- `registry.SCHEMA_VERSION` 2 → 3
- 每个条目新增可选字段:
  - `fingerprint`: `derive_fingerprint` 对条目现有 `uri`/`queue`/`host:port` 的派生结果
  - `physical_device`: 由 fingerprint 派生的 `dev-<...>` id
  - `default_scope`: 记录默认作用域(`registry`/`system`/`both`),缺省 `null` 或 `registry`,与 p2-1 对齐
- `_migrate` 对缺字段的旧条目调用纯函数 `derive_fingerprint` 内存补全,**不写回磁盘**,下次写操作才持久化
- `add` 写入时带上 `fingerprint`/`physical_device`;`default` 命令写 `default_scope`
- 隐私:指纹含序列号,只存本机 `printers.json`
- 核对方案中的“待用户确认 3”:是否持久化 `physical_device`(方案建议只存 `fingerprint` 每次派生 → 如确认,则不落 `physical_device` 字段)

## 验收

- [x] 旧 v2 `printers.json` 加载后内存条目含 `fingerprint`,磁盘文件不变
- [x] 下次写操作后磁盘出现 schema v3 字段
- [x] 现有 `schema_version`/迁移相关测试更新并通过
- [x] fingerprint 派生为纯函数,可单测
