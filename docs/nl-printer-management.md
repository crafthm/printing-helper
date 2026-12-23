# 通过自然语言搜索、设置与设定默认打印机 —— 功能方案

> 状态:已实现(2026-12-20) · 原文 2026-12-20
> 关联:[printing-helper-skill-design.md](printing-helper-skill-design.md)、`skill/printing-helper-skill/SKILL.md`
> 范围:只覆盖「找打印机 → 登记/命名 → 设为默认」这条链路,不涉及排版与发送(见主设计文档)。

---

## 0. 结论与定位

**不引入 NLP 解析器**。延续既有分工:`SKILL.md` 的 `description` 触发 + Agent 理解模糊语义,
`ph.py` 承担确定性工作(`printing-helper-skill-design.md:103`)。本方案要补的是**结构化契约**:
让发现结果可直接用于登记、让"搜索"有统一入口、让"默认"只有一套语义、让设置类动作有确认门禁。

### 0.1 本机实测基线(2026-12-20)

`ph.py printer discover --json` 实际输出:

| 队列 | URI | 说明 |
|---|---|---|
| `Hewlett-Packard-HP-LaserJet-1020` | `usb://HP/LaserJet%201020?serial=FN2E7D0` | 同一台物理设备 |
| `HP-LaserJet-1020` | 同上 USB URI | 同一台物理设备 |
| `HP_LaserJet_1020` | `hp:/usb/HP_LaserJet_1020?serial=FN2E7D0` | 同一台物理设备 |
| `xiaobai-1020` | `socket://192.168.1.42:9100` | 透明网桥 + LJ1020,系统默认 |

`network: []`,`warnings: []`。 CUPS 系统默认队列为 `xiaobai-1020`。
可见**4 个队列 ≈ 2 台物理设备**,但现有输出把它们当成 4 台,这正是自然语言消歧的最大障碍。

---

## 1. 现状与差距

| # | 能力 | 现状 | 差距 |
|---|---|---|---|
| G1 | 发现 | `discover.py:136` 返回 `local[]`(lpstat) + `network[]`(ippfind/avahi) | 无设备指纹、无物理设备分组、不与注册表关联;同一台 LJ1020 呈现为 3 个候选 |
| G2 | 发现 → 登记 | `references/printer-uri.md:74` 明确"只列候选,不自动添加" | 不产出可直接用于 `add` 的建议(slot/URI/queue/推荐流),Agent 得自己拼 URI 并判断 host-based 机型,易错 |
| G3 | 搜索 | `printer resolve` 只查注册表别名(`registry.py:196`);`printer list` 全量列出 | 缺统一搜索入口;不支持按传输/型号/位置/可达性/原生流/是否已登记筛选;"找找有没有能打的"无对应动作 |
| G4 | 设置/登记 | `printer add` 已具备 URI 解析、TCP 探测、`lpoptions` 能力探测、PPD 流检测(`ph.py:259`) | 自然语言只能靠 Agent 逐字段拼参数;无 `--from-discovery`;无 dry-run 回显 |
| G5 | 自动默认 | `registry.py:313`:`make_default or not data.get("default")` 时自动设默认 | 用户没说"设为默认"时也会静默设默认,与显式意图无法区分 |
| G6 | 设定默认 | `printer default` 只写 `printers.json` 的 `default`(`registry.py:319`) | **不动 CUPS 系统默认**(`lpoptions -d` / `lpadmin -d`),"默认打印机"存在注册表与系统两套语义,用户说"以后默认用它"时可能不生效 |
| G7 | 命名/别名 | `add` 时一次性写入 `aliases`;之后无法追加 | "以后管它叫书房""那台就叫办公室吧"无对应命令 |
| G8 | 确认门禁 | 退出码 7 仅用于打印(`SKILL.md:61`);铁律只约束"出纸" | 设置类动作改持久状态/系统默认,却无摘要与确认 |
| G9 | 说法映射 | `SKILL.md:108` 有 10 条零散条目 | 缺搜索/设置/设默认三类的完整说法、抽取字段、歧义处理规则 |

**已具备、无需重做**:`parse_uri` 白名单校验(`registry.py:381`)、`resolve` 的多候选不猜测
(`registry.py:200`)、`detect` 的检测阶梯、`add` 的连通性探测、`--json` 稳定输出、`jobs.jsonl` 审计。

---

## 2. 设计原则

1. **语义归 Agent,确定性归脚本**:Agent 输出结构化意图(动作 + 字段),脚本不解析自由文本;
   不把原始自然语言拼进 shell。
2. **发现只读**:`search` / `discover` 绝不写注册表、绝不发打印数据、绝不改系统默认。
3. **写操作可预演**:所有设置类命令支持 `--dry-run`,回显"将写入什么",不做任何变更。
4. **默认唯一**:注册表默认与 CUPS 系统默认保持一致;不一致时显式告警,不静默覆盖。
5. **指代不唯一不猜**:沿用铁律 `SKILL.md:58`,候选一律列出让用户选。
6. **向后兼容**:`--json` 只增字段不改字段;现有 `discover`/`add`/`default` 行为保持可用。

---

## 3. 意图模型

### 3.1 三类意图

| 意图 | 触发说法(示例) | Agent 抽取的结构化字段 | 落地命令 | 是否需确认 |
|---|---|---|---|---|
| `search` | "找一下打印机" / "有哪些能用的打印机" / "有没有网络打印机" / "那台 USB 的叫什么" / "办公室那台还在吗" | `scope`(local/network/all)、`filters`(transport/model/location/stream/registered/reachable)、`query` | `printer search` | 否(只读) |
| `setup` | "我办公室打印机是 192.168.1.42:9100" / "把刚找到的 USB 那台加进来,叫书房" / "以后管它叫小白" / "这台是 HP LJ 1020" | `alias[]`、`uri|host|port|queue`、`model`、`location`、`paper`、`raw_format`、`from_discovery`、`make_default` | `printer add` / `printer alias` / `printer detect` | **是** |
| `default` | "以后默认用书房那台" / "把 xiaobai-1020 设成默认" / "默认打印机是哪台" / "恢复用上次那台" | `reference`、`scope`(registry/system/both)、`show` | `printer default` / `printer default --show` | **是**(show 除外) |

### 3.2 触发词补充(`SKILL.md` frontmatter)

在现有 `description`(`SKILL.md:4`)中补入:

```
printer search/discovery, 找打印机/有哪些打印机/有没有网络打印机,
登记/添加/记住这台打印机/以后管它叫, 设为默认/默认打印机/以后默认用
```

### 3.3 自然语言映射表(追加到 `SKILL.md:108`)

| 用户说 | Agent 动作 |
|---|---|
| "找找打印机" / "有哪些能打的" | `printer search --json`;把 `physical_devices` 与 `status` 渲染成人类列表 |
| "只找网络打印机" / "找 USB 那台" | `printer search --transport socket,ipp --json` / `--transport cups --local --json` |
| "刚才发现的都登记一下" | 对每个 `status: new` 的候选先 `--dry-run` 汇总;确认后逐个 `printer add --from-discovery <fingerprint>` |
| "我办公室打印机是 192.168.1.42:9100" | 抽 URI → `printer add --alias 办公室 --uri socket://192.168.1.42:9100 --dry-run --json` → 确认 → 去掉 `--dry-run`;询问是否设为默认 |
| "那台是 HP LaserJet 1020" / "加进来叫书房" | `add` 带 `--model`;随后 `printer detect` 判流(host-based → `zjs`),把依据告知用户 |
| "以后管它叫书房" | `printer alias <slot> --add 书房 --dry-run --json` → 确认 |
| "以后默认用书房那台" | `printer default 书房 --scope both --dry-run --json` → 确认 |
| "默认打印机是哪台" | `printer default --show --json`;若 registry 与 system 不一致,明确说明差异 |
| "把上次那台设成默认" | `printer resolve 上次` 得到 slot → `printer default <slot> --scope both` |
| "把默认改成系统的那台" | `printer default --show` 取 `system_default` → `printer default <slot> --scope registry` |

### 3.4 消歧规则(强制)

1. 一句话里出现**型号/位置/IP/队列/别名**等多个线索时,先 `printer search --query "<原话中的线索>"`,
   用返回的 `matches` 收敛,不直接 `resolve`。
2. `search` 返回 `chosen: null` 且 `matches.length > 1` → 列出候选(名称 + URI + 状态 + 推荐流),询问选择;
   禁止按"第一个"或"看起来最像"猜测。
3. `setup` 中用户给出的 IP/别名与已登记设备指纹相同 → 判定为**更新**而非新增,提示"这台已登记为 xxx,是否更新别名/参数"。
4. 用户说"设成默认"但未给指代 → 若当前会话刚 `search` 出唯一 `new` 候选,可询问确认该候选;否则必须询问。
5. 用户给出新信息(`alias`/IP/URI/队列)一律走 `printer add` 或 `printer alias` 持久化,不依赖对话记忆(铁律 `SKILL.md:59`)。

---

## 4. CLI 增量规格

### 4.1 新增 `printer search`(统一搜索入口,只读)

```
ph.py printer search [--query <词>] [--transport socket,cups,ipp]
                     [--local | --network] [--status registered,new,stale]
                     [--reachable] [--stream zjs,pdf,...]
                     [--refresh] [--json]
```

- 数据源:`registry.load_printers()` + `discover.discover()` 合并;`--refresh` 强制重新发现(默认复用发现逻辑,
  因发现本身只读且耗时短,不引入缓存文件)。
- `--query` 复用 `registry.resolve` 的归一化匹配(`registry.py:170`)作用于别名/队列/型号/位置/URI,
  并扩展作用于发现结果的 `name`/`model`/`fingerprint`。
- `--status`:`registered` = 已在注册表且能在发现结果中看到;`new` = 发现到但未登记;
  `stale` = 已登记但发现不到(可能离线/队列被删)。
- 输出契约见 §5.2;**不写任何文件**。

### 4.2 `printer discover` 增强(向后兼容)

保持 `local` / `network` / `warnings` 原字段,新增:

- `physical_devices[]`:按指纹分组后的物理设备(§7);`local[]` 每项增加 `fingerprint`、`status`、
  `registered_as`、`suggested_add`。
- `--timeout <秒>`:透传给 `discover_network`(当前 `discover.py:104` 硬编码 5 s)。
- `--no-network`:只做 `lpstat`,用于"只看本机"的低延迟场景。

### 4.3 `printer add` 增强

```
ph.py printer add ... [--from-discovery <fingerprint|queue>]
                      [--no-default] [--dry-run] [--json]
```

- `--from-discovery`:从最近一次 `discover` 结果中按指纹/队列取出候选,自动填
  `--uri` / `--queue` / `--transport` / `--model`,并采用 `suggested_add.raw_format`
  (如 host-based LJ1020 → `zjs`)。仍做 TCP/PPD 探测(`ph.py:275`),仍走 `parse_uri` 白名单。
- `--no-default`:抑制 `registry.py:313` 的自动默认行为,使"没说设默认就不设默认"成为默认语义。
- `--dry-run`:只返回 `would_write`(完整档案 diff + `commands`),不做探测之外的一切写入;
  探测本身只读,允许执行。
- `add` 成功时若发生自动设默认,在 `payload` 中加 `"auto_default": true` 并在 human 输出中明示。

### 4.4 新增 `printer alias`

```
ph.py printer alias <reference> [--add <词> ...] [--remove <词> ...]
                    [--dry-run] [--json]
```

- 追加/移除 `aliases`(`registry.py:276` 的去重合并逻辑复用);拒绝删除 `slot` 本身与最后一个别名。
- 别名冲突(该词已被另一 slot 占用) → 返回码 4 + 冲突 slot,不静默抢走。

### 4.5 `printer default` 增强

```
ph.py printer default <reference> [--scope registry|system|both]
                      [--dry-run] [--json]
ph.py printer default --show [--json]
```

- `--scope both`(建议默认):写 `printers.json` 的 `default`,并同步 CUPS 系统默认
  (`lpoptions -d <queue>`;仅当目标是 `cups` 传输且有 `queue` 时可执行)。
- `--scope registry` / `system`:只改一侧,用于用户明确要求"只改本工具的默认"或"只改系统默认"。
- 目标是 `socket` 传输时无法设 CUPS 系统默认 → `scope` 降级为 `registry`,并在 `warnings` 中说明
  (`192.168.1.42:9100` 只有在已建 CUPS 队列 `xiaobai-1020` 时才能同步系统默认)。
- `--show` 输出 `registry_default`、`system_default`(读 `lpstat -d` / `lpoptions -d`)、
  `consistent`、`recommendation`。
- 权限不足时**不自动提权**,输出待执行命令由用户自行运行(沿用 `printing-helper-skill-design.md:569`)。

---

## 5. JSON 契约

### 5.1 `discover` 增强后的 `local[]` 单项

```json
{
  "queue": "HP-LaserJet-1020",
  "uri": "usb://HP/LaserJet%201020?serial=FN2E7D0",
  "state": "idle.  enabled since ...",
  "transport": "cups",
  "fingerprint": "usb:HP:LaserJet1020:FN2E7D0",
  "physical_device": "dev-fn2e7d0",
  "status": "registered",
  "registered_as": "cups-hp-laserjet-1020",
  "suggested_add": {
    "slot": "cups-hp-laserjet-1020",
    "args": ["--queue", "HP-LaserJet-1020", "--alias", "HP1020"],
    "raw_format": "zjs",
    "evidence": "PPD=foo2zjs-z1 / 型号知识库: HP LJ 1020 → ZJS",
    "confidence": 0.99
  }
}
```

`discover` 顶层新增 `physical_devices[]`:

```json
{
  "id": "dev-fn2e7d0",
  "fingerprint": "usb:HP:LaserJet1020:FN2E7D0",
  "model": "HP LaserJet 1020",
  "serial": "FN2E7D0",
  "queues": ["Hewlett-Packard-HP-LaserJet-1020", "HP-LaserJet-1020", "HP_LaserJet_1020"],
  "preferred_queue": "HP-LaserJet-1020",
  "reason": "同序列号,选状态 idle 且 PPD 含 foo2zjs 的队列"
}
```

### 5.2 `search` 输出

```json
{
  "ok": true,
  "query": "USB",
  "filters": {"transport": ["cups"], "status": null, "reachable": null},
  "chosen": null,
  "matches": [
    {"fingerprint": "usb:HP:LaserJet1020:FN2E7D0", "name": "HP LaserJet 1020",
     "transport": "cups", "queue": "HP-LaserJet-1020", "status": "new",
     "reachable": true, "preferred_stream": "zjs", "registered_as": null,
     "suggested_add": {"args": ["--queue", "HP-LaserJet-1020", "--alias", "HP1020"]}}
  ],
  "physical_devices": ["... 同 discover ..."],
  "stale": [],
  "reason": "多个候选,需要用户选择",
  "warnings": []
}
```

`chosen` 语义与 `registry.resolve` 一致:唯一命中时为 slot/fingerprint,否则为 `null`。

### 5.3 写操作预演(`--dry-run` 统一形状)

```json
{
  "ok": true,
  "dry_run": true,
  "action": "default",
  "would_write": {
    "printers.json": {"default": "xiaobai-1020"},
    "cups_system_default": {"queue": "xiaobai-1020", "command": ["lpoptions", "-d", "xiaobai-1020"]}
  },
  "scope": "both",
  "current": {"registry_default": "cups-hp-laserjet-1020", "system_default": "xiaobai-1020"},
  "warnings": [],
  "confirm_command": "python3 $PH printer default xiaobai-1020 --scope both --json"
}
```

Agent 把 `would_write` 渲染成摘要并取得确认后,去掉 `--dry-run` 重跑;
确认门禁复用退出码 7 的语义(`SKILL.md:61`),但**含义扩展为"需要确认的状态变更",与出纸无关**。

---

## 6. Agent 工作流

```
用户自然语言
   │
   ├─ 判意图: search / setup / default
   │
   ├─ search:  printer search --json
   │             └─ 渲染 physical_devices + status;多候选 → 询问
   │
   ├─ setup:   抽字段 → (必要时) printer search 收敛
   │            → printer add/alias/detect --dry-run --json
   │            → 展示 would_write 摘要 → 用户确认 → 去掉 --dry-run
   │            → 询问"是否设为默认"(不默认为用户决定)
   │
   └─ default: printer default --show --json(了解现状/一致性)
               → printer resolve <指代> 收敛到 slot
               → printer default <slot> --scope both --dry-run --json
               → 展示摘要(注册表默认 + 系统默认 + 影响范围)→ 确认 → 执行
```

**确认摘要必须包含**:动作(登记/改别名/设默认)、目标(slot/队列/URI)、变更前后值、
是否影响 CUPS 系统默认、推荐流及依据。用户说"直接设置,不用问"时可跳过,但
`--scope system|both`(改系统状态)与"覆盖已有 slot/别名冲突"仍强制确认。

**只读命令不确认**:`search` / `discover` / `list` / `resolve` / `show` / `detect` / `default --show`。

---

## 7. 身份指纹与去重

现有 `identity` 已有 `serial` / `device_id` / `mac` / `model` / `location` 字段
(`registry.py:89`),但 `discover.py` 从未填写,导致同机多队列无法归并。

**指纹生成(确定性,离线)**,按优先级取第一个可用的:

1. `serial`:从 `usb://...?serial=` / `hp:/...?serial=` 提取 → `usb:<vendor>:<model>:<serial>`;
2. `device_id`:`lpinfo -v` / IEEE 1284 字符串中的 `SERN:` / `MFG:` / `MDL:`;
3. `host:port`:`socket://` / `ipp://` 设备 → `net:<host>:<port>`;
4. 兜底:`queue:<队列名>`(无法归并,但保证每项都有稳定 id)。

**分组规则**:`serial` 相同的多个 CUPS 队列归为一个 `physical_device`;
`preferred_queue` 优先选 PPD 含 `foo2zjs`/驱动链完整的队列,其次 `idle` 状态,其次名称最短。
分组只影响**展示与建议**,不自动删除或合并注册表条目——用户可能确实需要多个队列
(不同 PPD / 不同默认选项)。

**与注册表关联**:注册表条目新增 `fingerprint` 与 `physical_device` 字段(§9),
`status` 用指纹 + `queue`/`uri` 双重比对得出。

---

## 8. "默认"语义统一

| 层 | 当前来源 | 读取 | 写入 |
|---|---|---|---|
| 工具默认 | `printers.json` 的 `default` | `printer list` / `resolve("默认")` | `printer default --scope registry` |
| CUPS 系统默认 | `lpstat -d` / `lpoptions -d` | `printer default --show` | `lpoptions -d <queue>` |

规则:

1. `--scope both` 时先写注册表(原子写,`registry.py:70` 的 tmp+replace),再调 `lpoptions -d`;
   第二步失败 → 保留第一步、`warnings` 记录不一致、`consistent: false`,并给出重试命令。
2. `default --show` 发现两侧不一致时,`recommendation` 给出建议(通常把注册表对齐到系统默认),
   由用户决定是否执行;**不自动对齐**。
3. `socket` 设备无 CUPS 队列时,系统默认无法指向它;`scope` 降级并告警,提示
   `lpadmin -p <name> -E -v socket://... -m everywhere` 注册后再同步
   (与 `references/printer-uri.md:59` 的建议一致)。
4. `add --default` 与 `printer default --scope both` 等价,避免两条路径行为分叉。

---

## 9. 数据模型变更与迁移

`printers.json` 每个条目新增(可选字段,由 `_migrate` 兜底):

```json
{
  "fingerprint": "usb:HP:LaserJet1020:FN2E7D0",
  "physical_device": "dev-fn2e7d0",
  "default_scope": "both"
}
```

- `SCHEMA_VERSION` 由 2 升到 3(`registry.py:21`),`_migrate`(`registry.py:82`)为缺字段的旧条目
  调用纯函数 `derive_fingerprint(printer)` 补全,**不写回磁盘**,直到下一次写操作才持久化。
- 顶层 `default` 保持单值语义不变;新增只读派生的 `system_default` 不入库(每次从 CUPS 读)。
- 审计:设置类动作(登记/别名/设默认/系统默认同步)追加到 `jobs.jsonl`,
  `action` 取 `setup` / `alias` / `default`,含 `before` / `after` / `scope` / `dry_run`,
  与打印审计共用同一日志格式(`printing-helper-skill-design.md:488`)。

---

## 10. 安全与可靠性

- **不拼 shell**:沿用 `subprocess.run([...], shell=False)`;自然语言抽取的字段只作为 argv 元素,
  经 `parse_uri` 白名单(`registry.py:381`)与别名字符集校验(`slugify`,`registry.py:149`)。
- **别名冲突**:新别名已被其它 slot 占用时拒绝并列出占用者;不静默抢走,避免"用书房那台"指向错设备。
- **覆盖保护**:`add` 命中已有 slot 时 `--dry-run` 必须给出字段级 diff;用户确认后才写。
- **系统默认改动**:`lpoptions -d` / `lpadmin -d` 需要权限时输出命令、不提权、不自动执行。
- **发现只读**:`search` 与 `discover` 仅做 `lpstat` / `lpinfo` / `ippfind` / `avahi-browse` / TCP connect;
  TCP connect 不发数据(`discover.py:3`)。
- **超时**:网络发现默认 5 s、`--timeout` 可调,失败进 `warnings` 不中断(`discover.py:144`)。
- **幂等**:同一 `--from-discovery` 重复 `add` 只更新别名/能力,不产生重复条目(`registry.py:276`)。
- **隐私**:指纹含序列号,只存本机 `printers.json`,不进任何网络请求或日志正文以外的地方。

---

## 11. 退出码

沿用 `printing-helper-skill-design.md:576`,扩展两处语义:

| 码 | 含义 | Agent 动作 |
|---|---|---|
| 0 | 成功(含 `--dry-run` 预演成功) | 渲染 `would_write`,进入确认流程 |
| 4 | 打印机错误:未找到 / 指代不唯一 / 别名冲突 / 系统默认同步失败 | 展示 `matches` 或 `warnings`,不重试 |
| 7 | 需要确认(**扩展为任何状态变更**) | 复述摘要,确认后去掉 `--dry-run` 重跑 |

`search` / `resolve` 永不因"没找到"失败,返回 `chosen: null` + `reason`(`ph.py:252`)。

---

## 12. 端到端示例对话

### 场景 A:搜索

```
用户: 找找本机有哪些打印机
Agent: python3 $PH printer search --json
       → 2 台物理设备: HP LaserJet 1020(3 个 CUPS 队列,同序列号 FN2E7D0,
         推荐流 ZJS)、xiaobai-1020(socket://192.168.1.42:9100,系统默认);
         其中 1 台已登记,1 台未登记
Agent: "看到 2 台物理设备(本机 4 个队列里有 3 个指向同一台 LJ1020)。
       已登记:xiaobai-1020(当前默认);未登记:HP LaserJet 1020。要登记吗?"
```

### 场景 B:设置并命名

```
用户: 把那台 USB 的加进来,以后叫书房
Agent: python3 $PH printer search --query USB --json   → 唯一 new 候选
       python3 $PH printer add --from-discovery usb:HP:LaserJet1020:FN2E7D0 \
               --alias 书房 --no-default --dry-run --json
       → would_write: slot=cups-hp-laserjet-1020, queue=HP-LaserJet-1020,
                      raw_format=zjs(依据:PPD foo2zjs-z1), 别名=[书房]
Agent: "将登记为 书房 → CUPS 队列 HP-LaserJet-1020,原生流 ZJS(host-based 机型,
       不能发 PDF)。不设为默认。确认?"
用户: 好
Agent: 去掉 --dry-run 重跑 → printer detect 书房 --json → 汇报依据与候选
       "已登记。要把它设为默认吗?"
```

### 场景 C:设定默认

```
用户: 以后默认用书房那台
Agent: python3 $PH printer default --show --json
       → registry_default=xiaobai-1020, system_default=xiaobai-1020, consistent=true
       python3 $PH printer resolve 书房 --json → chosen=cups-hp-laserjet-1020
       python3 $PH printer default cups-hp-laserjet-1020 --scope both --dry-run --json
       → would_write: printers.json.default + lpoptions -d HP-LaserJet-1020
Agent: "会把工具默认与 CUPS 系统默认都从 xiaobai-1020 改为 HP-LaserJet-1020。
       确认?"
用户: 确认
Agent: 执行 → default --show 复核 consistent=true → 汇报
```

---

## 13. 测试与验收

### 13.1 测试层次(沿用 `printing-helper-skill-design.md:596`)

- **单元**:`derive_fingerprint` 对 4 种 URI 的提取、`physical_devices` 分组、
  `status` 判定(registered/new/stale)、`scope` 降级逻辑、别名冲突检测、`--dry-run` 不落盘。
- **CLI 契约**:`tests/test_cli.py` 扩展 `test_printer_add_list_resolve_default_remove` 风格,
  用 `PH_DATA_DIR` 隔离 + monkeypatch `lpstat` / `lpoptions` / `ippfind`,断言 JSON 字段与退出码。
- **系统默认 mock**:假 `lpoptions` 捕获 `-d`,断言 `scope both|registry|system` 的调用次数。
- **无纸验收**:全部用例不执行 `send/run/calibrate --yes`。

### 13.2 验收标准

1. 说"找找打印机"时,本机 4 个队列被归并为 2 台物理设备,并标注已登记/未登记。
2. 说"把那台 USB 的加进来,叫书房"时,`--from-discovery` 自动带出 `zjs`,
   `--dry-run` 不写 `printers.json`,确认后新会话说"用书房那台"能 `resolve` 到正确 slot。
3. 说"以后默认用书房那台"后,`printers.json` 的 `default` 与 `lpstat -d` 一致;
   `default --show` 报 `consistent: true`。
4. 指代不唯一(如只说"把 HP 那台设为默认")时列出候选,不自动选择。
5. 别名冲突、系统默认命令失败时分别返回 4 / 带 `warnings`,且不产生部分静默覆盖。
6. 所有只读命令不写任何文件;`--dry-run` 只返回 `would_write`。
7. 现有 121 个用例全部通过,`--json` 老字段不删不改。

---

## 14. 里程碑

| 阶段 | 范围 | 产物 |
|---|---|---|
| P0 | `discover` 指纹/分组增强 + `printer search` + `default --show`;SKILL.md 触发词与映射表 | 搜索可用、发现结果可解释 |
| P1 | `add --from-discovery/--no-default/--dry-run`、`printer alias`;确认门禁与审计 | 设置与命名可用 |
| P2 | `default --scope` 与 CUPS 系统默认同步、一致性告警、schema v3 迁移 | 默认语义统一 |
| P3 | 测试补齐、README 与 `references/printer-uri.md` 更新、`dist/` 分发包重构建 | 可交付 |

改动集中在 `discover.py`、`registry.py`、`ph.py` 的 `printer` 子命令、
`skill/printing-helper-skill/SKILL.md` 与 `tests/`;不触碰 `compose.py` / `transport.py` 的排版发送链路。

---

## 15. 风险与待确认

| 风险/问题 | 影响 | 应对 |
|---|---|---|
| `lpinfo -v` / PPD 可能读不到序列号 | 指纹退化为 `queue:`,去重失效 | 四级指纹兜底;`warnings` 标注低置信度,由用户确认归并 |
| 同机多队列确有不同的合法用途 | 自动归并可能掩盖用户意图 | 分组只用于展示/建议,不删不并注册表条目 |
| `lpoptions -d` 需要权限或队列名含特殊字符 | 系统默认同步失败 | 输出命令由用户执行;不提权;失败后 `consistent: false` 可见 |
| 注册表条目与 CUPS 队列同名不同物 | `status` 误判 | 指纹 + `queue`/`uri` 双重比对 |
| `socket` 设备无法成为 CUPS 系统默认 | "设为默认"语义不完整 | `scope` 降级 + 告警;建议先 `lpadmin` 注册 |
| 退出码 7 语义从"出纸确认"扩展 | 旧 Agent 可能误读 | SKILL.md 明确"7 = 任何需确认的状态变更";`--dry-run` 成功仍返回 0 |

**实现期确认项(已按保守方案落地)**:
1. `--scope` 的默认值取 `registry`(更保守、不动系统状态);`printer default --scope both` 或 `add --default-scope both` 需显式指定;用户显式给出 `--scope` 时才持久化 `prefs.default_scope`。
2. 不做专门的批量登记命令:Agent 逐个 `printer add --from-discovery ... --dry-run` 汇总后一次确认,再逐个执行(与"一次确认"建议一致)。
3. `physical_device` 落盘保存到注册表(schema v3,与 `fingerprint` 并列);`discover`/`search` 仍每次从发现结果重新分组。
4. `default --scope both` 执行 `lpoptions -d` 失败时保留注册表写入,退出 0 并返回 `consistent: false`、`warnings`(含重试命令);不自动提权。
5. `printer add --default` 默认只设注册表默认(`--default-scope registry`),与 `printer default` 缺省语义保持一致。

**验收对照(§13.2)**:1 → `tests/test_nl_printer_management.py` 中 search/add/alias/default 契约用例;2 → `add --from-discovery` + dry-run 用例;3 → `default --show` 一致性用例 + `both` 调 `lpoptions -d` mock;4 → `chosen is None` 消歧用例;5 → 别名冲突退出 4 与系统默认失败 `warnings` 用例;6 → `_snapshot` 只读/dry-run 不落盘用例;7 → `python3 -m pytest -q` 全绿(148 passed),旧 `--json` 字段回归断言在 `tests/test_cli.py` 与新增用例中。
