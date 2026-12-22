# p0-5 `SKILL.md` 触发词、说法映射表、退出码语义

- 状态: done
- 阶段: P0
- 依赖: 无
- 方案章节: §3.2、§3.3、§3.4、§5.3、§11

## 目标

让 Agent 能从自然语言识别 search / setup / default 三类意图,并知道如何消歧和何时确认。

## 实现要点

- `description`(frontmatter)补入触发词:
  `printer search/discovery, 找打印机/有哪些打印机/有没有网络打印机, 登记/添加/记住这台打印机/以后管它叫, 设为默认/默认打印机/以后默认用`
- “自然语言映射表”追加 §3.3 的 10 条(搜索、只找网络/USB、批量登记、给 IP 登记、型号/命名、改别名、设默认、查默认、上次那台设默认、按系统默认对齐注册表)
  - 只写命令已定稿的部分;P1/P2 才有对应命令的行先保留文本但标注“待实现”,p1-5 再清理
- 新增“消歧规则(强制)”小节,照搬 §3.4 的 5 条
- “铁律”/退出码表:退出码 7 语义扩展为“任何需要确认的状态变更(含打印、登记、改别名、设默认)”;`--dry-run` 预演成功返回 0
- 只读命令清单:不确认(`search`/`discover`/`list`/`resolve`/`show`/`detect`/`default --show`)
- 同步 `scripts/market.py` 的注入锚点(若改动涉及锚点文字,确保 `market.py build` 仍通过)

## 验收

- [x] `SKILL.md` 含上述触发词、映射表、消歧规则、退出码 7 扩展说明
- [x] `python3 -m pytest -q tests/test_install_market.py` 通过
- [x] `dist/` 由 p3-2 统一重构建(本任务不改 dist)
