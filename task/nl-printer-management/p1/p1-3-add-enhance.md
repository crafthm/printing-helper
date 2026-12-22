# p1-3 `printer add` 增强

- 状态: done
- 阶段: P1
- 依赖: p0-2(`suggested_add`), p1-1(dry-run 形状)
- 方案章节: §4.3、§5.1、§6、§10

## 目标

让 Agent 能把 discovery 结果直接登记,且“没说默认就不设默认”。

## 实现要点

```
ph.py printer add ... [--from-discovery <fingerprint|queue>]
                      [--no-default] [--dry-run] [--json]
```

- `--from-discovery`:按 fingerprint 或 queue 从当前 discover 结果取出候选,自动填
  `--uri`/`--queue`/`--transport`/`--model`,采用 `suggested_add.raw_format`(如 LJ1020 → `zjs`);
  仍做 TCP/PPD 探测,仍走 `parse_uri` 白名单
  - 找不到候选 → `PrinterError`(退出码 4)并列出可用 fingerprint
- `--no-default`:抑制 `registry.py:313` 的自动默认(`make_default or not data.get("default")`),
  使其成为“未显式 `--default` 时不自动设默认”的语义
  - 注意:当前默认行为是“首个打印机自动设默认”;需确认是否改变默认语义(方案 §4.3 写的是抑制自动默认)。
    **实现前确认**:若改默认行为,现有 `test_printer_add_list_resolve_default_remove` 等期望 `add` 后成为默认的测试会受影响 → 此类行为变更点需在任务完成时说明
- `--dry-run`:返回 p1-1 统一形状,`would_write` 为完整档案 diff;命中已有 slot 时字段级 diff;不写盘
- 返回 payload 增加 `auto_default: true`(发生自动设默认时),人类输出明示
- `--from-discovery` 重复 add 幂等(更新别名/能力,不产生重复条目)

## 验收

- [x] `printer add --from-discovery usb:HP:LaserJet1020:FN2E7D0 --alias 书房 --no-default --dry-run --json` 返回 would_write 且 `raw_format=zjs`
- [x] 去掉 `--dry-run` 后 `printers.json` 出现新 slot,可被 `printer resolve 书房` 命中
- [x] 命中已有 slot 的 dry-run 给出字段 diff
- [x] `--no-default` 时不改 `default`
- [x] 不产生重复条目
