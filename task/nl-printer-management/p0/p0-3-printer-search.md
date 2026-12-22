# p0-3 新增 `printer search`(统一只读搜索)

- 状态: done
- 阶段: P0
- 依赖: p0-1, p0-2
- 方案章节: §4.1、§5.2、§11

## 目标

给“找找有没有能打的”一个统一入口,合并注册表与发现结果,支持筛选与歧义收敛,**绝不写任何文件**。

## 实现要点

```
ph.py printer search [--query <词>] [--transport socket,cups,ipp]
                     [--local | --network] [--status registered,new,stale]
                     [--reachable] [--stream zjs,pdf,...]
                     [--refresh] [--json]
```

- 数据源:`registry.load_printers()` + `discover.discover()` 合并
- `--query`:复用 `registry.resolve` 的归一化匹配(`_norm`),作用于别名/队列/型号/位置/URI,
  并扩展到发现结果 `name`/`model`/`fingerprint`
- `--status`:
  - `registered`:已登记且在发现结果中可见
  - `new`:发现到但未登记
  - `stale`:已登记但发现不到(离线/队列被删)
- 每项 match 结构见 §5.2:`fingerprint`/`name`/`transport`/`queue`/`status`/`reachable`/`preferred_stream`/`registered_as`/`suggested_add`
- `chosen`:唯一命中时为 slot/fingerprint,否则 `null`;`reason` 给出原因;多候选不猜
- 永不因“没找到”返回非 0(返回 `chosen: null` + `reason`)
- 人类输出渲染 `physical_devices` 与 `status`

## 验收

- [x] `printer search --json` 输出含 `ok/query/filters/chosen/matches/physical_devices/stale/reason/warnings`
- [x] `--transport`、`--local`/`--network`、`--status`、`--reachable`、`--stream` 过滤生效
- [x] 多个候选时 `chosen: null`,单候选时 `chosen` 为该候选
- [x] 搜索前后 `PH_DATA_DIR` 下无文件被创建/修改(只读契约测试)
- [x] 未找到时退出码 0
