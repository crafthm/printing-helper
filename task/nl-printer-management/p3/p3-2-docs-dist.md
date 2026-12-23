# p3-2 文档、分发包重构建与方案状态更新

- 状态: done
- 阶段: P3
- 依赖: 全部功能与测试任务
- 方案章节: §14(P3)

## 目标

交付文档与分发产物与实现一致。

## 实现要点

- `README.md`:补 `printer search` / `printer alias` / `printer default --scope|--show` / `add --from-discovery` 用法
- `skill/printing-helper-skill/references/printer-uri.md`:更新“发现”一节(只列候选 → 产出 `suggested_add`、指纹分组),补“默认”双语义说明
- `docs/nl-printer-management.md`:状态 `待实现` → `已实现`,并在末尾记录与方案偏差(实现期确认项)
- `python3 scripts/market.py build --out dist` 重构建,确认 `pytest tests/test_install_market.py` 字节一致通过
- 若版本号需递增,同步 `ph.py VERSION` 与各 manifest(由 `market.py build` 统一写入)
- 跑 `python3 -m pytest -q` 全绿

## 验收

- [x] README / references / 方案文档已更新
- [x] `dist/` 与源码一致(drift 测试通过)
- [x] 全量测试通过
