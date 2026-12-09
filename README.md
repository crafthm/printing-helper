# printing-helper

用于协助调用打印机的 AI Skill:识别/记忆打印机、支持 txt/docx/pdf/图片打印、可调边距与多图拼版,并通过 CUPS/IPP 或 raw socket 9100 发送。

- 设计方案:[docs/printing-helper-design.md](docs/printing-helper-design.md)
- Skill 源码:[skill/printing-helper](skill/printing-helper)
- 全局安装(已创建):`~/.claude/skills/printing-helper` → `skill/printing-helper`

## 用法

以下命令中的 `$PH` 指向技能目录中的 `scripts/ph.py`；本文示例以 `~/.claude/skills/printing-helper` 为准，源码目录同样适用。

### 基本流程

1. 用自然语言说明要打印的文件、打印机和排版要求。
2. Skill 将自然语言转换为 `ph.py` 参数，先执行 `plan` 生成 PDF 和预览，不实际出纸。
3. 检查摘要中的打印机、纸张、边距、页数、份数和图片排法，确认后执行 `send`。
4. 只有 `send --yes` 或 `run --yes` 才会真正发送打印任务。

```bash
PH="skills/printing-helper/scripts/ph.py"

python3 "$PH" plan 合同.docx \
  --printer 办公室 --paper A4 --margin narrow --copies 2
python3 "$PH" send --job <job_id> --yes
```

也可以直接排版并发送，但仍需 `--yes` 才出纸：

```bash
python3 "$PH" run 合同.docx --printer 办公室 --margin narrow --yes
```

### 触发方式

| 触发形式 | 典型说法 | 行为 |
|---|---|---|
| 显式打印指令 | “打印这个文件”“把合同印出来”“print this PDF” | 进入打印流程，默认先排版、预览、确认 |
| 上下文隐含指令 | 已提到文件和打印机后说“来两份，窄边距” | 继承上下文，只补充排版参数 |
| 参数修饰式 | “A4、窄边距、双面、两份”“6 张图拼一页” | 一次组合多个排版要求 |
| 预览/确认式 | “先别打，给我看看”“直接打，不用问” | 映射为 `plan`/`preview`，或 `run --yes` |
| 配置/诊断式 | “以后都用窄边距”“用上次那台”“打出来乱码” | 映射到偏好设置、打印机解析或流检测 |

### 支持的自然语言要求

#### 文件与内容来源

| 用户说法 | 映射 |
|---|---|
| “打印这个文件”“这份合同” | 单个 txt/md/html/docx/pdf/图片 |
| “把这些都打出来” | 多文件混合输入 |
| “合同.docx 和这 4 张图” | 文档与连续图片组按顺序合并 |
| “每张图单独一页” | `--images one-per-page` |
| “这 6 张图拼一张纸” | `--images nup --grid auto`，自动选择布局 |
| “两两一页” | `--images nup`，自动选择 2×1 或 1×2 |
| “拼成 2×2” | `--images nup --grid 2x2` |

支持类型：txt、md、html、csv、json、xml、yaml、常见代码文本、docx、pdf、png、jpg、webp、bmp、tif、gif。暂不支持 `.doc`、`.rtf`、`.odt` 和加密 PDF。

#### 打印机选择

| 用户说法 | 映射 |
|---|---|
| “用办公室那台” | 按别名、型号或位置匹配 `--printer 办公室` |
| “用上次那台” | `printer resolve 上次`，取最近使用 |
| “默认打印机” | `printer resolve 默认` |
| “打印机是 192.168.1.42:9100” | `printer add --uri socket://192.168.1.42:9100` |
| “用 CUPS 队列 HP-LaserJet-1020” | 使用 `--queue HP-LaserJet-1020` 登记或发送 |

匹配字段包括 slot、别名、队列名、主机、型号、位置和 URI。指代不唯一时 Skill 会列出候选，不会自行猜测。

#### 纸张与方向

| 用户说法 | 映射 |
|---|---|
| “A4”“A5”“A3”“Letter”“Legal” | `--paper A4` 等 |
| “210×297 毫米” | `--paper 210x297mm` |
| “横着打”“横向” | `--orient landscape` |
| “竖着打”“纵向” | `--orient portrait` |
| “自动方向” | `--orient auto`（默认） |

自定义纸张支持 mm、cm 和 pt。

#### 边距

| 用户说法 | 映射 |
|---|---|
| “常规边距” | `--margin normal`（25.4 mm） |
| “窄边距” | `--margin narrow`（12.7 mm） |
| “不要边距”“原样打印” | `--margin none` |
| “上下 2cm，左右 1.5cm” | 换算为 `--margin 20,15,20,15` |
| “上 20 右 15 下 20 左 15 毫米” | `--margin 20,15,20,15` |

自定义边距顺序为 **上、右、下、左**，CLI 单位为 mm。不同文件类型的边距语义不同：

- txt/md/html/docx：真重排，字号不变，行宽和分页变化；
- PDF：等比缩放并居中，字号会随缩放比例变化；
- docx：走 Mammoth 渲染时标记 `fidelity: reduced`，页眉、页脚和精确分页可能简化。

#### 图片排版

| 用户说法 | 映射 |
|---|---|
| “每张图单独一页” | `--images one-per-page` |
| “几张图拼一页” | `--images nup` |
| “拼成 3×3” | `--grid 3x3` |
| “格子之间留 5mm” | `--gap 5` |
| “铺满格子”“裁剪填满” | `--fill` |
| “每张图下面标文件名” | `--caption` |

`--grid auto` 会根据图片数量与宽高比自动选择行列；例如 4 张通常为 2×2，6 张通常为 2×3。

#### 份数、双面与质量

| 用户说法 | 映射 |
|---|---|
| “打两份”“复印三份” | `--copies 2` / `--copies 3` |
| “双面打印” | `--duplex` |
| “草稿质量”“省墨” | `--quality draft` |
| “正常质量” | `--quality normal` |
| “高质量” | `--quality high` |

#### 页码、书签与标题

| 用户说法 | 映射 |
|---|---|
| “加页码” | `--page-numbers` |
| “不要书签”“不要目录” | `--no-bookmarks` |
| “标题写成 XX” | `--title "XX"` |

#### 预览与确认

| 用户说法 | 映射 |
|---|---|
| “先给我看看”“别真打” | 只执行 `plan` 或 `preview` |
| “直接打，不用再问” | `run ... --yes` |
| “确认，打吧” | `send --job <job_id> --yes` |
| “只看看会发什么” | `run ... --dry-run` |

默认必须先确认。份数大于 1、页数超过 20、混合多文件或首次使用新打印机时，即使说过“直接打”，也应先复述摘要。

#### 打印流与故障诊断

| 用户说法 | 映射 |
|---|---|
| “打出来乱码/空白/不出纸” | 先执行 `printer detect` |
| “这是 HP LaserJet 1020” | 优先 CUPS 队列，或使用 `--raw-format zjs` |
| “用 PDF/PCL/PS 直发” | `--raw-format pdf/pcl/pcl-color/ps/zjs` |
| “打印机需要 PJL” | `--pjl` |
| “打一张校准页” | `calibrate` |

host-based 机型不要用 PDF/PCL 反复试探；应先用 `printer detect` 确认原生流。

#### 记忆与偏好

| 用户说法 | 映射 |
|---|---|
| “以后都用窄边距” | `prefs set margin narrow` |
| “以后默认双面” | `prefs set duplex true` |
| “默认打印两份” | `prefs set copies 2` |
| “把办公室打印机设为默认” | `printer default 办公室` |
| “记住这台打印机叫办公室” | `printer add --alias 办公室 ...` |

偏好支持 `paper`、`margin`、`image_layout`、`copies`、`duplex` 和 `confirm_before_print`。默认值优先级为：

```text
命令行参数 > 打印机档案 > 用户偏好 > 内置默认（A4 / normal / 1 份）
```

### 组合示例

```text
“把合同.docx 打两份，A4，窄边距，双面”
→ plan 合同.docx --paper A4 --margin narrow --copies 2 --duplex

“这 6 张产品图拼一张纸，2×3，留 5mm，标文件名，窄边距”
→ plan 图1 图2 图3 图4 图5 图6 --images nup --grid 2x3 --gap 5 --caption --margin narrow

“用上次那台打印机，把报告.md 和这 3 张图打出来，图每张一页”
→ plan 报告.md 图1 图2 图3 --printer 上次 --images one-per-page

“先别打，给我看看第一页”
→ plan ... 或 preview ...

“直接打，不用再问”
→ run ... --yes
```

### 当前限制

以下要求在目前的参数面中无法完整表达：

- 页码范围（如“只打第 3–8 页”）；
- 黑白/彩色、纸盒选择、缩放百分比；
- 小册子、装订、海报分块、逐份排序；
- 每个文件使用不同边距或纸张；
- 一个任务混合发送到多台打印机；
- 直接打印 URL、剪贴板或邮件附件；
- 使用 `--no-duplex` 强制覆盖偏好中的双面设置。

此外，排版参数对整个任务全局生效；一个任务只对应一台打印机。复杂排版建议先 `plan`，查看摘要和预览后再发送。

## 快速开始

```bash
PH="$HOME/.claude/skills/printing-helper/scripts/ph.py"

python3 "$PH" printer list                     # 已登记打印机
python3 "$PH" plan 合同.docx --margin narrow   # 只排版,不出纸
python3 "$PH" send --job <job_id> --yes        # 用户确认后发送
```

在 Claude Code 中直接说“把这个文件打印出来”“这 4 张图拼一张纸”“用上次那台打印机”,Skill 会自动走“解析打印机 → 排版预览 → 确认 → 发送”。

## 已登记的打印机

- `net-192-168-1-42`:网络打印机 `192.168.1.42:9100`(raw socket,默认 PDF),默认打印机
- `cups-hp-laserjet-1020`:本机 CUPS 队列 `HP-LaserJet-1020`

默认 A4、normal 边距;偏好保存在 `~/.local/share/printing-helper/`。