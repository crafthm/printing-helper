# printing-helper-skill

一个「AI 打印助手」：把 txt / markdown / html / docx / pdf / 图片排版成 PDF，再发送到本机/远端 CUPS 队列或网络打印机（raw socket 9100）。它由两部分组成：

- **命令行工具 `ph.py`** —— 完成所有确定性工作：登记打印机、搜索与发现、排版、生成预览、发送、记忆偏好。
- **AI Skill（`SKILL.md`）** —— 让 Claude Code / Codex / Hermes Agent 把你的自然语言（“把合同打两份，窄边距”）翻译成 `ph.py` 参数。

安全设计：不带 `--yes` 的命令不会直接出纸。`plan` / `preview` / `--dry-run` 只排版预览；`send --yes`、`run --yes` 和 `calibrate --yes` 才会真正发送打印任务。


## 功能特性

- **打印机记忆**：登记一次（别名 / IP / CUPS 队列），以后说“用办公室那台”“用上次那台”就能找到；指代不唯一时列出候选，不会乱猜。
- **打印机搜索与发现**：统一搜索已登记和发现的打印机，可按传输方式、状态、可达性和原生流筛选；同一台物理设备的多个队列会合并展示。
- **别名与默认管理**：支持增删别名、对比本工具默认与系统默认、只改本工具默认或同时同步系统默认。
- **多种输入**：txt、md、html、csv、json、xml、yaml、常见代码文件、docx、pdf、png、jpg、webp、bmp、tif、gif；可混合多文件按顺序合并。
- **排版控制**：纸张（A4/A5/A3/Letter/Legal/自定义 mm·cm·pt）、方向、边距（预设或 `上,右,下,左` 毫米）、份数、双面、质量、页码、书签、标题。
- **图片拼版**：每张一页，或多图 N-up（`--grid 2x2`、`--grid auto` 自动选布局）、格子间距、裁剪填满、文件名标注。
- **预览确认**：每次排版生成 PDF + 第一页 PNG 预览，确认后再发送。
- **raw 流直发**：支持 PDF / PCL / PCL Color / PS / ZJS 直发 9100 端口，可加 PJL 封装；`printer detect` 离线检测打印机原生流，`calibrate` 生成校准页。
- **传输方式**：本机/远端 CUPS 队列、raw socket 9100；直连 IPP/LPD 暂未实现，需要先注册到 CUPS。
- **偏好记忆**：默认纸张、边距、拼版方式、份数、双面、确认策略等，保存在本地，跨会话生效。
- **环境自检**：`doctor` 检查运行环境，`bootstrap` 按需补齐缺少的 Python 依赖，系统组件会给出安装提示。
- **审计日志**：每次发送（含失败与 dry-run）都记录在本地作业历史中。
- **多 Agent 支持**：同一份 Skill 可用于 Claude Code、Codex 和 Hermes Agent。

## 用自然语言使用本地打印服务

在 Claude Code / Codex / Hermes Agent 中加载本 Skill 后，直接说自然语言即可：

| 你说的话 | 实际执行 |
|---|---|
| “打印这个文件” / “print this PDF” | `plan <文件>`，先预览再确认 |
| “用上次那台”“用办公室那台” | `printer resolve 上次/办公室` |
| “来两份，窄边距，A4，双面” | `plan ... --copies 2 --margin narrow --paper A4 --duplex` |
| “这 6 张图拼一张纸” | `plan ... --images nup --grid auto` |
| “拼成 2×2，格子留 5mm，标文件名” | `plan ... --images nup --grid 2x2 --gap 5 --caption` |
| “上 20 右 15 下 20 左 15 毫米” | `plan ... --margin 20,15,20,15` |
| “加页码”“不要书签” | `--page-numbers` / `--no-bookmarks` |
| “先别打，给我看看” | 只执行 `plan` / `preview` |
| “直接打，不用再问” | `run ... --yes` |
| “以后都用窄边距” | `prefs set margin narrow` |
| “打出来是乱码” | 先 `printer detect`，再考虑 `--raw-format` / `calibrate` |
| “帮我找打印机能用的”“只看本地/网络的” | `printer search [--query ...] [--local\|--network]` |
| “把刚找到的那台加进来，叫书房” | `printer add --from-discovery <设备标识或队列> --alias 书房 --dry-run` |
| “给办公室加个别名”“把 net 删掉” | `printer alias 办公室 --add ... --remove ...` |
| “以后默认用书房那台” | `printer default 书房 --scope both` |
| “现在默认是哪台？” | `printer default --show` |

边距语义因文件类型而异：txt/md/html/docx 是真重排（字号不变）；PDF 是等比缩放居中（字号随比例变化）；docx 经 Mammoth 渲染时标记 `fidelity: reduced`。完整的触发方式与说法映射见 [skill/printing-helper-skill/SKILL.md](skill/printing-helper-skill/SKILL.md)。

## 打印机搜索、登记与默认

在 Claude Code、Codex、Hermes 等 Agent 中加载本 Skill 后，以下操作都通过自然语言完成。Agent 内部仍调用 `ph.py` 子命令，但会先做 `--dry-run` 把改动摘要给你确认，确认后才真正写入：

| 你说的话 | 发生什么 |
|---|---|
| “帮我找一下现在能用的打印机” / “看看有没有新打印机” | Agent 执行只读搜索，列出已登记、新发现和可能已离线的候选 |
| “只看 USB 的”“只看网络打印机”“找支持 raw 流的” | 按传输方式、状态、可达性或原生流筛选候选 |
| “把刚找到的那台加进来，叫书房” | 用发现的候选登记新打印机；先出确认摘要，确认后保存 |
| “新打印机别抢默认” / “登记成默认” | 决定是否同时设为默认（本工具默认，或连系统默认一起改） |
| “给办公室加个别名叫老办公室” / “把 old 这个别名删掉” | 增删别名；名字被占用时会列出冲突，不会偷偷覆盖 |
| “现在默认是哪台？” | 对比本工具默认与系统默认，不一致时说明并给出对齐方式 |
| “以后默认用书房那台” | 设为默认；想同时让系统 `lp` 也切过去，说“连系统默认一起改” |
| “把上次那台设为默认” | 先解析指代；候选不唯一时列出候选让你选，不猜 |

需要确认的状态变更（改系统默认、覆盖别名等）会先显示摘要并等待确认，不会直接执行。

### Claude Code

官方推荐通过 Plugin Marketplace 安装：

```text
/plugin marketplace add <owner>/printing-helper-skill-market
/plugin install printing-helper-skill@printing-helper-skill-market
```

等价的命令行写法：

```bash
claude plugin marketplace add <owner>/printing-helper-skill-market
claude plugin install printing-helper-skill@printing-helper-skill-market
```

本地开发可直接添加本地 `dist/`：

```bash
claude plugin marketplace add ./dist
claude plugin install printing-helper-skill@printing-helper-skill-market
```

### Codex

官方推荐通过 Plugin Marketplace 安装：

```bash
codex plugin marketplace add <owner>/printing-helper-skill-market
codex plugin add printing-helper-skill@printing-helper-skill-market
```

本地开发可直接添加本地 `dist/`：

```bash
codex plugin marketplace add ./dist
codex plugin add printing-helper-skill@printing-helper-skill-market
```

### Hermes Agent

官方推荐通过 Skills tap 安装：

```bash
hermes skills tap add <owner>/printing-helper-skill-market
hermes skills install <owner>/printing-helper-skill-market/skills/printing-helper-skill
```

安装后可用 `hermes skills list` 查看。如需在微信或飞书里使用，请先按 Hermes 的消息网关文档完成对应平台连接并启动 Gateway。

### 卸载

```text
Claude Code：/plugin uninstall printing-helper-skill@printing-helper-skill-market
Codex：codex plugin remove printing-helper-skill@printing-helper-skill-market
Hermes：hermes skills uninstall printing-helper-skill
```

如果不再需要对应的 marketplace/tap，也可以一并移除：

```text
Claude Code：/plugin marketplace remove printing-helper-skill-market
Codex：codex plugin marketplace remove printing-helper-skill-market
Hermes：hermes skills tap remove <owner>/printing-helper-skill-market
```


## 常用命令

下文的 `$PH` 指向对应 Agent 技能目录中的 `scripts/ph.py`，例如：

```bash
PH="$HOME/.claude/skills/printing-helper-skill/scripts/ph.py"
# Codex：PH="$HOME/.codex/skills/printing-helper-skill/scripts/ph.py"
# Hermes：PH="$HOME/.hermes/skills/printing-helper-skill/scripts/ph.py"
```

### 环境与诊断

```bash
python3 "$PH" doctor --json      # 只读检查环境，不安装、不写状态
python3 "$PH" bootstrap --yes    # 按需补齐缺少的 Python 依赖
python3 "$PH" version            # 查看版本与数据目录
```

### 打印机管理

```bash
python3 "$PH" printer list
python3 "$PH" printer search --query 办公室
python3 "$PH" printer search --transport cups,socket --status new
python3 "$PH" printer search --reachable --stream zjs
python3 "$PH" printer add --alias 办公室 --uri socket://192.168.1.42:9100 --dry-run
python3 "$PH" printer add --from-discovery HP-LaserJet-1020 --alias 书房 --dry-run
python3 "$PH" printer alias 办公室 --add 老办公室 --remove old --dry-run
python3 "$PH" printer default --show
python3 "$PH" printer default 书房 --scope both --dry-run
python3 "$PH" printer show 办公室
python3 "$PH" printer detect 办公室
python3 "$PH" printer probe 办公室
python3 "$PH" printer discover
python3 "$PH" printer stream 办公室 zjs verified
python3 "$PH" printer remove 会议室
```

### 排版与打印

```bash
python3 "$PH" plan 合同.docx --printer 办公室 --paper A4 --margin narrow --copies 2
python3 "$PH" preview 合同.docx --printer 办公室
python3 "$PH" send --job <job_id> --yes
python3 "$PH" send /path/report.pdf --printer 办公室 --yes
python3 "$PH" run 合同.docx --printer 办公室 --yes
python3 "$PH" calibrate --printer 办公室 --raw-format zjs --yes
```

`send`、`run`、`calibrate` 不加 `--yes` 时只显示摘要或生成预览，不会实际出纸。

### 作业与偏好

```bash
python3 "$PH" jobs --limit 10
python3 "$PH" prefs get
python3 "$PH" prefs set margin narrow
```

所有命令都支持 `--json`，方便脚本或 Agent 读取结构化结果。

## 常用排版与发送参数

| 参数 | 说明 |
|---|---|
| `--printer` | 打印机别名、slot 或“上次/默认” |
| `--paper` | A4 / A5 / A3 / Letter / Legal / 自定义尺寸（mm、cm、pt） |
| `--orient` | `auto` / `portrait` / `landscape` |
| `--margin` | `normal` / `narrow` / `none` / `上,右,下,左`（mm） |
| `--images` | `one-per-page` 或 `nup` |
| `--grid` | N-up 网格，如 `2x2`，默认 `auto` |
| `--gap` | N-up 格子间距（mm，默认 5） |
| `--fill` | N-up 时裁剪填满格子 |
| `--caption` | N-up 时显示文件名 |
| `--copies` | 份数 |
| `--duplex` | 双面打印 |
| `--quality` | `draft` / `normal` / `high` |
| `--page-numbers` | 添加页码 |
| `--no-bookmarks` | 不生成 PDF 书签 |
| `--title` | 作业标题 |
| `--raw-format` | `pdf` / `pcl` / `pcl-color` / `ps` / `zjs` |
| `--pjl` | socket 直发时包裹 PJL |
| `--dry-run` | 只显示将执行的操作，不出纸、不写入状态 |
| `--yes` | 确认执行打印或状态变更 |
| `--no-wait` | 发送后不等待 CUPS 作业完成 |

## 环境要求与安装

1. Python 3.10+（开发测试于 3.11）。

2. Python 依赖：

   ```bash
   python3 -m pip install PyMuPDF Pillow markdown mammoth
   ```

   | 依赖 | 用途 |
   |---|---|
   | PyMuPDF (`fitz`) | PDF 合成、缩放、拼版、页数统计 |
   | Pillow | 图片读取与预处理 |
   | markdown | md → HTML |
   | mammoth | docx → HTML（缺页眉/页脚，保真度标记为 reduced） |

   也可以直接运行 `python3 "$PH" doctor --json` 查看缺失项，再运行 `python3 "$PH" bootstrap --yes` 让工具按需补齐 Python 依赖。

3. 系统组件（按打印机类型可选）：

   - Chrome / Chromium：txt/md/html/docx → PDF（headless 渲染）；
   - CUPS（`lp` / `lpstat` / `lpoptions`）：发送本机或远端 CUPS 队列；
   - `foo2zjs-wrapper`：HP LaserJet 1018/1020/1022 等 host-based 机型的 ZJS 流；
   - Ghostscript：PDF → PCL/PS 转换；
   - `ippfind` / `avahi-browse`：网络打印机自动发现。

4. 安装为 Agent Skill。正式分发时，先把 `dist/` 发布为 GitHub 仓库，下文以 `<owner>/printing-helper-skill-market` 作为仓库占位符，请把 `<owner>` 替换为实际的 GitHub 用户名或组织名。


## 配置与数据

所有运行时数据默认保存在 `~/.local/share/printing-helper-skill/`（可用环境变量 `PH_DATA_DIR` 覆盖）：

| 文件 | 内容 |
|---|---|
| `printers.json` | 已登记打印机、别名、默认设置和能力信息 |
| `preferences.json` | 用户偏好：纸张、边距、图片排版、份数、双面、确认策略等 |
| `jobs/<job_id>/` | 每次排版的产物：`out.pdf`、`preview-1.png`、`spec.json` |
| `jobs.jsonl` | 作业历史（发送、dry-run、失败记录） |

排版参数的默认值优先级：

```text
命令行参数 > 打印机档案 > 用户偏好 > 内置默认（A4 / normal 边距 / 1 份）
```

## 已知限制

- 不支持：页码范围、黑白/彩色和纸盒选择、缩放百分比、小册子/装订/海报分块、逐份排序、每个文件不同边距或纸张、一个任务发多台打印机、直接打印 URL/剪贴板/邮件附件、`.doc`/`.rtf`/`.odt`、加密 PDF。
- 直连 IPP/LPD 暂未实现，需要先通过 CUPS 注册队列。
- 排版参数对整个任务全局生效；一个任务只对应一台打印机。
- `--no-duplex` 暂不能覆盖偏好中的双面设置。
- docx 走 Mammoth 渲染，页眉、页脚和精确分页可能简化（标记 `fidelity: reduced`）。
- PDF 的边距调整是等比缩放居中，字号会随缩放比例变化。
