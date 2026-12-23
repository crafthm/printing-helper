---
name: printing-helper-skill
description: >
  Print files through the user's configured printers. Use when the user says
  打印/打出/印出来/print, mentions 打印机/队列/网络打印机, or asks for print
  layout control: A4, margins normal/narrow, multiple images on one sheet
  (N-up), text/docx/pdf/image printing, printer discovery, or remembering
  printer details across sessions. Detects native print streams (PDF/PCL/PS/ZJS/
  host-based) and supports raw socket 9100 and CUPS/IPP. Also handles printer
  search/discovery, 找打印机/有哪些打印机/有没有网络打印机, 登记/添加/记住这台打印机/以后管它叫,
  设为默认/默认打印机/以后默认用.
metadata:
  version: "1.2.0"
  hermes:
    tags: [printing, printer, cups, ipp, pdf, docx, n-up, 打印]
allowed-tools: Bash, Read
---

# Printing Helper

把文件排版后交给用户已登记的打印机。脚本负责确定性工作;你负责理解意图、解析打印机别名、展示摘要并取得确认。

本技能同时支持 **Claude Code、Codex 与 Hermes Agent**。脚本始终位于本 SKILL.md 同级的 `scripts/` 目录。

## 位置与数据

先定位技能目录。Agent 会给出本 SKILL.md 的路径;Claude Code 还可用 `${CLAUDE_SKILL_DIR}`。

```bash
# 首选:本 SKILL.md 所在目录(marketplace/plugin 安装时同样适用)
SKILL_DIR="${CLAUDE_SKILL_DIR:-<把这里换成 SKILL.md 的父目录>}"
PH="$SKILL_DIR/scripts/ph.py"

# 兜底 1:常见全局安装位置
if [ ! -f "$PH" ]; then
  for d in \
    "$HOME/.claude/skills/printing-helper-skill" \
    "$HOME/.codex/skills/printing-helper-skill" \
    "$HOME/.hermes/skills/printing-helper-skill" \
    "$HOME/.agents/skills/printing-helper-skill"; do
    if [ -f "$d/scripts/ph.py" ]; then PH="$d/scripts/ph.py"; break; fi
  done
fi

# 兜底 2:插件缓存等非标准位置
if [ ! -f "$PH" ]; then
  PH="$(find "$HOME/.claude" "$HOME/.codex" "$HOME/.hermes" \
    -type f -path '*/printing-helper-skill/scripts/ph.py' 2>/dev/null | head -n1)"
fi
```

> 从插件市场安装时,技能位于插件缓存目录;直接使用 Agent 加载到的目录,不要硬编码 `~/.claude`。

| 内容 | 路径 |
|---|---|
| 打印机注册表(唯一事实来源) | `~/.local/share/printing-helper-skill/printers.json` |
| 用户偏好 | `~/.local/share/printing-helper-skill/preferences.json` |
| 作业产物 | `~/.local/share/printing-helper-skill/jobs/<job_id>/{out.pdf,preview-1.png,spec.json}` |
| 审计日志 | `~/.local/share/printing-helper-skill/jobs.jsonl` |

所有命令都支持 `--json`。默认纸张 A4。

## 启动门禁(每次触发第 0 步)

```bash
python3 "$PH" doctor --json     # 只读:不安装、不写目录、退出码恒 0
```

按 `ok` / `missing` / `fix_commands` 处理:

| 情况 | 你的动作 |
|---|---|
| `ok: true` | 直接进入标准流程 |
| 缺 `l1`(PyMuPDF/Pillow/markdown/mammoth) | 复述缺失清单与安装位置 `env.data_dir/venv`,**确认后**执行 `python3 "$PH" bootstrap --yes --json`,再跑一次 `doctor --json` 复核。未经确认不要装;也不要直接 `pip install`(客户机可能是 PEP 668 系统 Python) |
| 缺 `l2`(Chrome/CUPS/gs/foo2zjs/avahi) | 只把 `fix_commands` 里的 `sudo apt install ...` 原样给用户请其自行执行,**不代跑、不提权**;说明受影响功能(无 Chrome 则 txt/md/docx 排版失败退出码 5;无 CUPS 则 `discover` 结果为空) |
| `l3` 的 `data_dir` 不可写 | 提示 `chmod u+w` 或设置 `PH_DATA_DIR` 指向可写目录 |
| 门禁未通过 | 停止后续命令,不要继续试 `plan` / `printer ...`,避免"内部错误"式误导 |

`bootstrap` 不带 `--yes` 只返回 `would_write` 并给退出码 7,可用于向用户展示将装哪些包。安装技能本身只复制目录,不会自动装依赖;系统组件需客户预装。

## 先判流,再打印(重要)

打印机不是“都懂 PDF”。host-based 机型(HP LJ 1000/1018/1020/1022、Canon LBP、
Samsung ML 等)只认自己的原生流;9100 透明网桥会把 PDF/PCL 原样送进去,结果
是“连接成功但不出纸”。

先做离线检测(不打印):

```bash
python3 "$PH" printer detect <别名> --json
python3 "$PH" printer show <别名>            # 查看身份/首选流/历史
```

检测阶梯:CUPS 队列 + PPD → 型号知识库 → 网络能力 → 校准页。

- 有 CUPS 队列:优先复用队列(驱动链已就绪,最稳)。
- HP LJ 1020/1018/1022 系列:原生流是 **ZJS**,用 foo2zjs。
- 结果显示 `recommendation`;把依据和候选告诉用户。
- **不要用 PDF/PCL 去“试探” host-based 打印机。**

详见 `references/streams.md`。

## 铁律

1. **未经用户明确确认,绝不真正打印。** `plan`、`preview`、`--dry-run` 只排版不出纸;`send --yes` / `run --yes` 才会发送。
2. 用户没有说“直接打/不用确认”时:先 `plan`,把摘要(打印机、纸张、边距、方向、页数、份数、图片排法)给用户;得到同意后再 `send --job <id> --yes`。
3. 打印机指代不唯一时**不要猜**,列出候选让用户选。
4. 用户给出新的打印机信息(别名/IP/URI/队列)时,用 `printer add` 持久化;以后直接用别名调取。不要依赖对话记忆。
5. 不修改用户原文件;中间产物都留在作业目录。
6. CLI 退出码 7 = 任何需要确认的状态变更(打印、登记、改别名、设默认、bootstrap 装依赖)。看到 7 时向用户复述摘要,确认后加 `--yes` 或去掉 `--dry-run` 重跑。
7. 写操作(登记/改别名/设默认)先 `--dry-run --json`,把 `would_write` 渲染成摘要取得确认后再执行;
   `doctor` / `search` / `discover` / `list` / `resolve` / `show` / `detect` / `default --show` 是只读命令,不确认、不写文件。
   用户说"直接设置,不用问"时可跳过确认,但 `--scope system|both` 与覆盖已有 slot/别名冲突仍强制确认。

## 搜索 / 设置 / 默认 工作流

```
用户自然语言
  ├─ 判意图: search / setup / default
  ├─ search:  printer search --json → 渲染 physical_devices + status;多候选 → 询问
  ├─ setup:   抽字段 →(必要时)search 收敛 → add/alias --dry-run --json
  │           → 展示 would_write 摘要 → 确认 → 去掉 --dry-run → 询问是否设为默认
  └─ default: default --show --json → resolve <指代> → default <slot> --scope both --dry-run --json
              → 展示摘要 → 确认 → 执行 → default --show 复核 consistent
```

确认摘要必含:动作(登记/改别名/设默认)、目标(slot/队列/URI)、变更前后值、
是否影响 CUPS 系统默认、推荐流及依据。

### 消歧规则(强制)

1. 一句话出现型号/位置/IP/队列/别名等多个线索时,先 `printer search --query "<线索>"`,用 `matches` 收敛,不直接 `resolve`。
2. `search` 返回 `chosen: null` 且 `matches.length > 0` → 列出候选(名称 + URI + 状态 + 推荐流)询问;禁止猜测。
3. `setup` 中给出的 IP/别名与已登记设备指纹相同 → 判定为更新,提示"这台已登记为 xxx,是否更新";先 `--dry-run` 看字段 diff。
4. 说"设成默认"但未给指代 → 若本次刚 `search` 出唯一 `new` 候选可询问确认该候选;否则必须询问。
5. 新信息(别名/IP/URI/队列)一律 `printer add` 或 `printer alias` 持久化,不依赖对话记忆。

### 示例对话

- 搜索:"找找本机有哪些打印机" → `printer search --no-network --json` → 汇报物理设备台数与登记状态。
- 设置:"把那台 USB 的加进来,叫书房" → `printer search --query USB --json` → `printer add --from-discovery <queue> --alias 书房 --no-default --dry-run --json` → 确认 → 执行。
- 默认:"以后默认用书房那台" → `printer default --show --json` → `printer resolve 书房` → `printer default <slot> --scope both --dry-run --json` → 确认 → 执行。

## 标准流程

```bash
# 1. 看已登记打印机(需要时)
python3 "$PH" printer list --json

# 2. 解析用户说的打印机;"上次"/"默认" 也可直接传
python3 "$PH" printer resolve "网络打印机" --json

# 3. 判流(不打印):先复用 CUPS/PPD,再考虑校准
python3 "$PH" printer detect "办公室" --json

# 4. 新打印机:登记(会做 TCP 连通性探测,不出纸)
python3 "$PH" printer add --alias "办公室" \
  --uri socket://192.168.1.42:9100 --raw-format zjs --paper A4 --json
# 可选: --default 设为默认

# 5. 排版 + 生成预览(不打印)
python3 "$PH" plan 合同.docx 图1.png 图2.png \
  --printer "办公室" --paper A4 --margin narrow \
  --images nup --grid 2x2 --copies 1 --json
# 返回 spec.job_id / spec.pdf_path / spec.preview_png / spec.warnings

# 6. 用户确认后发送
python3 "$PH" send --job <job_id> --yes --json

# 7.(更省事的等价写法)排版+发送,但 --yes 才出纸
python3 "$PH" run 文件... --printer "办公室" --dry-run   # 只看 payload,不出纸
```

`plan` 的 JSON 里重点关注:`printer`、`paper`、`margin`、`estimated_pages`、`copies`、`outputs`、`fidelity`、`warnings`、`preview_png`。把 `preview_png` 路径告诉用户即可查看。

## 参数速查

| 需求 | 参数 |
|---|---|
| 边距 | `--margin normal` / `narrow` / `none` / `20,20,20,20`(mm,上右下左) |
| 纸张/方向 | `--paper A4\|Letter\|210x297mm` · `--orient auto\|portrait\|landscape` |
| 图片整张打印 | `--images one-per-page`(默认) |
| 多图拼一页 | `--images nup --grid auto` 或 `--grid 2x2` |
| 拼版间距/裁剪/文件名 | `--gap 5` · `--fill` · `--caption` |
| 份数/双面/质量 | `--copies N` · `--duplex` · `--quality draft\|normal\|high` |
| 页码/书签 | `--page-numbers` · `--no-bookmarks` |
| socket 直发格式 | `--raw-format pdf\|pcl\|pcl-color\|ps\|zjs` · `--pjl` |

## 自然语言映射

| 用户说 | 你怎么做 |
|---|---|
| “把这份合同打两份,窄边距” | `plan 合同.docx --margin narrow --copies 2`;确认后 `send --job <id> --yes` |
| “这 6 张图拼一张纸” | `--images nup --grid auto`(6 张会选 2×3) |
| “每张图单独一页” | `--images one-per-page` |
| “用上次那台打印机” | `resolve 上次` → 用返回的 slot 作为 `--printer` |
| “我办公室打印机是 192.168.1.42:9100” | `printer add --alias 办公室 --uri socket://192.168.1.42:9100`;询问是否设为默认 |
| “别真打,先给我看看” | 只执行 `plan`(或 `preview`),不发送 |
| “直接打,不用再问” | 可以 `run ... --yes`,但页数 > 20 / 份数 > 1 / 新打印机仍先复述摘要 |
| “docx 打出来版式不对” | 说明本机走 Mammoth,`fidelity: reduced`;建议先转 PDF |
| “打出来是乱码/空白/不出纸” | 先 `printer detect`;host-based 机型用 `zjs`(HP LJ 1020 系)或对应原生流,不要继续试 PDF |
| “这是 HP LaserJet 1020” | `detect` 会匹配 foo2zjs;优先用已建好的 CUPS 队列,或 `--raw-format zjs` |
| “找找打印机” / “有哪些能打的” | `printer search --json`;把 `physical_devices` 与 `status` 渲染成人类列表 |
| “只找网络打印机” / “找 USB 那台” | `printer search --transport ipp,socket --json` / `--query USB --json` |
| “刚才发现的都登记一下” | 逐个 `printer add --from-discovery <queue> --dry-run` 汇总;确认后执行 |
| “我办公室打印机是 192.168.1.42:9100” | `printer add --alias 办公室 --uri socket://192.168.1.42:9100 --dry-run --json` → 确认 → 执行;询问是否设为默认 |
| “那台是 HP LaserJet 1020” / “加进来叫书房” | `add` 带 `--model` / `--alias`;`printer detect` 判流,告知依据 |
| “以后管它叫书房” | `printer alias <slot> --add 书房 --dry-run --json` → 确认 |
| “以后默认用书房那台” | `printer default 书房 --scope both --dry-run --json` → 确认 |
| “默认打印机是哪台” | `printer default --show --json`;若不一致,说明差异与建议(不自动对齐) |
| “把上次那台设成默认” | `printer resolve 上次` → `printer default <slot> --scope both` |
| “把默认改成系统的那台” | `printer default --show` 取 `system_default` → 对应 slot → `printer default <slot> --scope registry` |

## 打印机与传输

- **socket(9100)**:只是字节管道,必须是打印机能解析的流。默认取注册表的
  `preferred_stream`;host-based HP 用 `zjs`,通用激光机才用 `pdf/pcl/ps`。
  无法查询作业状态,只能确认“字节已发送”。
- **CUPS**:通过 `lp -d <queue>` 发送,可轮询作业状态;队列的 PPD 负责
  PDF→PS→原生流(如 foo2zjs→ZJS)转换,host-based 机型首选。
- **直连 IPP/LPD**:尚未实现;提示用户先用 `lpadmin` 注册进 CUPS,再按 `--queue` 添加。
- 探测:`printer probe <别名>`;发现:`printer discover`;判流:`printer detect`。
- 记录验证结果:`printer stream <别名> <流> verified|failed [--error ...]`。
- 详见 `references/printer-uri.md` 与 `references/streams.md`。

## 退出码

| 码 | 含义 | 你的动作 |
|---|---|---|
| 0 | 成功 | 汇报结果 |
| 3 | 输入文件问题 | 指出文件,请用户替换 |
| 4 | 打印机问题 | 展示 `printer probe`/`discover` 结果 |
| 5 | 排版失败 | 保留作业目录,报告错误 |
| 6 | 发送失败 | 区分网络/队列/格式,不要静默重试 |
| 7 | 需要确认(含 `bootstrap` 未加 `--yes`) | 复述摘要/`would_write`,用户同意后加 `--yes` 或去掉 `--dry-run` |

## 注意事项

- docx 走 Mammoth + Chrome,**页眉/页脚、精确分页可能简化**;在摘要中提示 `fidelity: reduced`。对版式敏感的文件建议先转 PDF。
- PDF 的边距调整是**等比缩放居中**(字号会随比例变化);txt/md/docx 是**真重排**。摘要中说明。
- 多图 N-up 由脚本自行拼版,发送时强制 `NupPages=1up`,避免驱动二次拼版。
- 打印是物理副作用:默认确认;批量/多份/新打印机必须确认。
- 所有处理在本机完成,只有最终 PDF 会发往打印机。

更多排错见 `references/troubleshooting.md`。

## 安装与分发

本技能自带跨 Agent 安装器 `scripts/install_agent.py`，可从任意一个 Agent 安装到另外两个：

```bash
python3 "$SKILL_DIR/scripts/install_agent.py" --target all
python3 "$SKILL_DIR/scripts/install_agent.py" --target codex --mode copy
python3 "$SKILL_DIR/scripts/install_agent.py" --target hermes --hermes-profile all
```

在源码仓库中还可以构建分发市场（marketplace）：

```bash
python3 scripts/market.py build --out dist        # 生成 Claude/Codex/Hermes 市场产物
python3 scripts/market.py install-commands        # 查看三个 Agent 的安装命令
```

分发设计见仓库 `docs/marketplace.md`。
