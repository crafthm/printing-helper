# printing-helper

一个「AI 打印助手」:把 txt / markdown / html / docx / pdf / 图片排版成 PDF,再发送到本机 CUPS 队列或网络打印机(raw socket 9100)。它由两部分组成:

- **命令行工具 `ph.py`** —— 完成所有确定性工作:登记打印机、排版、生成预览、发送、记忆偏好。
- **AI Skill(`SKILL.md`)** —— 让 Claude Code / Codex 等 Agent 把你的自然语言("把合同打两份,窄边距")翻译成 `ph.py` 参数。

安全设计:**任何命令都不会直接出纸**。`plan` / `preview` / `--dry-run` 只排版预览;只有 `send --yes` 或 `run --yes` 才真正发送打印任务。

- 设计方案:[docs/printing-helper-design.md](docs/printing-helper-design.md)
- Skill 源码:[skill/printing-helper](skill/printing-helper)

## 功能特性

- **打印机记忆**:登记一次(别名 / IP / CUPS 队列),以后说"用办公室那台""用上次那台"就能找到;指代不唯一时列出候选,不会乱猜。
- **多种输入**:txt、md、html、csv、json、xml、yaml、常见代码文件、docx、pdf、png、jpg、webp、bmp、tif、gif;可混合多文件按顺序合并。
- **排版控制**:纸张(A4/A5/A3/Letter/Legal/自定义 mm·cm·pt)、方向、边距(预设或 `上,右,下,左` 毫米)、份数、双面、质量。
- **图片拼版**:每张一页,或多图 N-up(`--grid 2x2`、`--grid auto` 自动选布局)、格子间距、裁剪填满、文件名标注。
- **预览确认**:每次排版生成 PDF + 第一页 PNG 预览,确认后再发送。
- **raw 流直发**:支持 PDF / PCL / PS / ZJS 直发 9100 端口,可加 PJL 封装;`printer detect` 离线检测打印机原生流,`calibrate` 生成校准页。
- **偏好记忆**:默认纸张、边距、拼版方式、份数、双面等,保存在本地 JSON,跨会话生效。
- **审计日志**:每次发送(含失败与 dry-run)都记录在 `jobs.jsonl`。

## 环境要求与安装

1. Python 3.10+(开发测试于 3.11)。
2. 依赖库:

   ```bash
   python3 -m pip install PyMuPDF Pillow markdown mammoth pytest
   ```

   | 依赖 | 用途 |
   |---|---|
   | PyMuPDF (`fitz`) | PDF 合成、缩放、拼版、页数统计 |
   | Pillow | 图片读取与预处理 |
   | markdown | md → HTML |
   | mammoth | docx → HTML(缺页眉/页脚,保真度标记为 reduced) |
   | Chrome / Chromium | txt/md/html/docx → PDF(headless 渲染) |
   | pytest | 运行单元测试 |

3. 可选(按打印机类型):
   - CUPS(`lp` / `lpstat`):发送本机队列;
   - `foo2zjs-wrapper`:HP LaserJet 1018/1020/1022 等 host-based 机型的 ZJS 流;
   - Ghostscript:PDF → PCL/PS 转换;
   - `ippfind` / `avahi-browse`:网络打印机自动发现。

4. (可选)安装为全局 Skill,让 Agent 直接使用:

   ```bash
   ln -s "$PWD/skill/printing-helper" ~/.claude/skills/printing-helper
   ```

## 快速开始

下文用 `$PH` 指向 CLI 入口:

```bash
PH="skill/printing-helper/scripts/ph.py"   # 仓库内运行
# 或全局安装后:PH="$HOME/.claude/skills/printing-helper/scripts/ph.py"
```

```bash
# 1. 登记打印机(网络打印机,raw socket 9100)
python3 "$PH" printer add --uri socket://192.168.1.42:9100 --alias 办公室

# 2. 只排版,生成 PDF 和预览,不出纸
python3 "$PH" plan 合同.docx --printer 办公室 --paper A4 --margin narrow --copies 2

# 3. 看过摘要和预览后,确认发送
python3 "$PH" send --job <job_id> --yes
```

也可以一步排版并发送(仍需 `--yes` 才出纸):

```bash
python3 "$PH" run 合同.docx --printer 办公室 --margin narrow --yes
```

## 使用示例

### 打印文档

```bash
python3 "$PH" plan 报告.md --margin 20,15,20,15      # 自定义边距:上,右,下,左(mm)
python3 "$PH" plan 合同.docx --paper A4 --copies 2 --duplex
python3 "$PH" plan 发票.pdf --margin none             # PDF 原样直通
```

### 打印图片

```bash
python3 "$PH" plan 图1.png 图2.png 图3.png 图4.png    # 默认每张一页
python3 "$PH" plan 图*.png --images nup --grid 2x2    # 4 张拼一页
python3 "$PH" plan 图*.png --images nup --grid auto   # 按数量与宽高比自动布局
python3 "$PH" plan 图*.png --images nup --gap 5 --caption --fill
```

### 打印机管理

```bash
python3 "$PH" printer list                            # 已登记打印机(* 为默认)
python3 "$PH" printer add --uri socket://10.0.0.5:9100 --alias 会议室
python3 "$PH" printer add --queue HP-LaserJet-1020    # 本机 CUPS 队列
python3 "$PH" printer resolve 上次                    # 解析"上次/默认/别名"
python3 "$PH" printer default 办公室                  # 设为默认
python3 "$PH" printer show 办公室                     # 完整档案
python3 "$PH" printer detect 办公室                   # 离线检测推荐打印流
python3 "$PH" printer probe 办公室                    # 探测可达性与能力
python3 "$PH" printer discover                        # 发现本机/网络打印机
python3 "$PH" printer stream 办公室 zjs verified      # 记录流验证结果
python3 "$PH" printer remove 会议室
```

### 偏好与作业

```bash
python3 "$PH" prefs set margin narrow                 # 以后默认窄边距
python3 "$PH" prefs set duplex true
python3 "$PH" prefs get
python3 "$PH" jobs --limit 10                         # 最近发送记录
```

### 排错与校准

```bash
python3 "$PH" printer detect 办公室                   # 打出来乱码/空白时先跑这个
python3 "$PH" calibrate --printer 办公室 --raw-format zjs --yes   # 打一张校准页
```

host-based 机型(HP LJ 1000/1018/1020/1022、Canon LBP、Samsung ML 等)不要用 PDF/PCL 反复试探,先 `printer detect` 确认原生流。详见 [references/streams.md](skill/printing-helper/references/streams.md) 与 [troubleshooting.md](skill/printing-helper/references/troubleshooting.md)。

### 机器可读输出与退出码

所有命令支持 `--json`。退出码:`0` 成功、`2` 参数错误、`3` 输入错误、`4` 打印机错误、`5` 排版错误、`6` 发送错误、`7` 需要用户确认(未加 `--yes`)、`130` 用户取消。

## 用自然语言打印(Agent 场景)

在 Claude Code / Codex 中加载本 Skill 后,直接说自然语言即可:

| 你说的话 | 实际执行 |
|---|---|
| "打印这个文件" / "print this PDF" | `plan <文件>`,先预览再确认 |
| "用上次那台""用办公室那台" | `printer resolve 上次/办公室` |
| "来两份,窄边距,A4,双面" | `plan ... --copies 2 --margin narrow --paper A4 --duplex` |
| "这 6 张图拼一张纸" | `plan ... --images nup --grid auto` |
| "拼成 2×2,格子留 5mm,标文件名" | `plan ... --images nup --grid 2x2 --gap 5 --caption` |
| "上 20 右 15 下 20 左 15 毫米" | `plan ... --margin 20,15,20,15` |
| "先别打,给我看看" | 只执行 `plan` / `preview` |
| "直接打,不用再问" | `run ... --yes` |
| "以后都用窄边距" | `prefs set margin narrow` |
| "打出来是乱码" | 先 `printer detect`,再考虑 `--raw-format` / `calibrate` |

边距语义因文件类型而异:txt/md/html/docx 是真重排(字号不变);PDF 是等比缩放居中(字号随比例变化);docx 经 Mammoth 渲染时标记 `fidelity: reduced`。完整的触发方式与说法映射见 [skill/printing-helper/SKILL.md](skill/printing-helper/SKILL.md)。

## 配置与数据

所有运行时数据保存在 `~/.local/share/printing-helper/`(可用环境变量 `PH_DATA_DIR` 覆盖,测试也用它做隔离):

| 文件 | 内容 |
|---|---|
| `printers.json` | 打印机注册表(别名、传输方式、能力、历史)——跨会话记忆的唯一来源 |
| `preferences.json` | 用户偏好:`paper`、`margin`、`image_layout`、`copies`、`duplex`、`confirm_before_print` |
| `jobs/<job_id>/` | 每次排版的产物:`out.pdf`、`preview-1.png`、`spec.json` |
| `jobs.jsonl` | 审计日志(发送、dry-run、失败记录) |

排版参数的默认值优先级:

```text
命令行参数 > 打印机档案 > 用户偏好 > 内置默认(A4 / normal 边距 / 1 份)
```

## 运行测试

单元测试基于 pytest,位于 `tests/`,不接触真实打印机(网络探测被 mock,发送只做 dry-run 或本机回环):

```bash
python3 -m pytest tests/ -v
```

预期结果:全部通过(121 个用例,约 2 秒)。文本渲染相关用例在没有 Chrome/Chromium 的机器上会自动跳过。

## 项目结构

```text
printing-helper/
├── README.md                  # 本文件
├── docs/
│   └── printing-helper-design.md   # 设计方案与可行性验证
├── skill/
│   └── printing-helper/       # Skill 源码(单一事实来源)
│       ├── SKILL.md           # Agent 使用说明(触发方式、铁律、流程)
│       ├── references/        # streams / printer-uri / troubleshooting 参考
│       └── scripts/
│           ├── ph.py          # CLI 入口(plan/send/run/printer/prefs/...)
│           ├── compose.py     # 多文件 → 单一打印 PDF
│           ├── registry.py    # 打印机注册表与偏好(JSON 持久化)
│           ├── transport.py   # 发送:CUPS(lp)/ raw socket 9100 / PJL / ZJS
│           ├── jobs.py        # 作业目录、JobSpec、审计日志
│           ├── detect.py      # 离线检测打印机原生流
│           ├── discover.py    # 本机 CUPS 队列与网络打印机发现
│           ├── errors.py      # 错误类型与稳定退出码
│           ├── install_agent.py # 跨 Agent 安装器(Claude/Codex/Hermes)
│           └── converters/    # text/md/html、docx、pdf、图片 → PDF
├── dist/                      # 多 Agent marketplace 分发包(v1.1.0 构建产物)
├── scripts/
│   ├── market.py              # 从 skill/ 构建 dist/ 分发包与安装命令
│   └── install.py             # install_agent.py 的仓库级薄封装
└── tests/                     # pytest 单元测试
```

## 已知限制

- 不支持:页码范围、黑白/彩色与纸盒选择、缩放百分比、小册子/装订/海报分块、逐份排序、每个文件不同边距或纸张、一个任务发多台打印机、直接打印 URL/剪贴板/邮件附件、`.doc`/`.rtf`/`.odt`、加密 PDF。
- 排版参数对整个任务全局生效;一个任务只对应一台打印机。
- `--no-duplex` 暂不能覆盖偏好中的双面设置。
- docx 走 Mammoth 渲染,页眉、页脚和精确分页可能简化(标记 `fidelity: reduced`)。

复杂排版建议先 `plan` 查看摘要和预览,确认后再 `send`。


## 测试

全部命令都支持 `--json`。本地运行所有单元测试（无需打印机）：

```bash
python3 -m pytest tests/ -v
# → 121 passed
```

### 功能归类

| 模块 | CLI 子命令 | 需要真实打印机？ |
|------|------------|:-:|
| 打印机管理 | `ph.py printer {list,add,resolve,default,remove,probe,discover,detect,show,stream}` | ❌ |
| 排版与预览 | `ph.py {plan,compose,preview} ... --dry-run` | ❌ |
| 传输发送* | `ph.py {send,run,calibrate} ... --yes` | ⚠️ |
| 作业偏好 | `ph.py jobs` / `prefs` | ❌ |
| 安装构建 | `scripts/install.py` / `market.py build` | ❌ |

> *标注 ⚠️ 的模块中，`--dry-run` 可模拟测试；只有 `--yes` 出纸才需要真实连接打印机。

详细测试清单（含每个用例的命令与硬件要求）见 `memory/printing-helper-test-tasks.md`。

---
