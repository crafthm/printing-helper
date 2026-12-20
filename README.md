# printing-helper

一个「AI 打印助手」:把 txt / markdown / html / docx / pdf / 图片排版成 PDF,再发送到本机 CUPS 队列或网络打印机(raw socket 9100)。它由两部分组成:

- **命令行工具 `ph.py`** —— 完成所有确定性工作:登记打印机、排版、生成预览、发送、记忆偏好。
- **AI Skill(`SKILL.md`)** —— 让 Claude Code / Codex 等 Agent 把你的自然语言("把合同打两份,窄边距")翻译成 `ph.py` 参数。

安全设计:**任何命令都不会直接出纸**。`plan` / `preview` / `--dry-run` 只排版预览;只有 `send --yes` 或 `run --yes` 才真正发送打印任务。


## 用自然语言使用本地打印服务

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
| "帮我找打印机能用的""只看 USB 的" | `printer search [--query ...] [--transport usb\|network]` |
| "把刚找到的那台加进来,叫书房" | `printer add --from-discovery <fingerprint\|queue> --alias 书房 --dry-run` |
| "给办公室加个别名""把 net 删掉" | `printer alias 办公室 --add ... --remove ...` |
| "以后默认用书房那台" | `printer default 书房 --scope both` |
| "现在默认是哪台?" | `printer default --show` |

边距语义因文件类型而异:txt/md/html/docx 是真重排(字号不变);PDF 是等比缩放居中(字号随比例变化);docx 经 Mammoth 渲染时标记 `fidelity: reduced`。完整的触发方式与说法映射见 [skill/printing-helper/SKILL.md](skill/printing-helper/SKILL.md)。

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

## 配置与数据

所有运行时数据保存在 `~/.local/share/printing-helper/`(可用环境变量 `PH_DATA_DIR` 覆盖,测试也用它做隔离):

| 文件 | 内容 |
|---|---|
| `printers.json` | 打印机注册表(别名、传输方式、能力、指纹 `fingerprint`、历史)——跨会话记忆的唯一来源;schema v3,旧 v1/v2 在内存中自动补指纹 |
| `preferences.json` | 用户偏好:`paper`、`margin`、`image_layout`、`copies`、`duplex`、`confirm_before_print`、`default_scope` |
| `jobs/<job_id>/` | 每次排版的产物:`out.pdf`、`preview-1.png`、`spec.json` |
| `jobs.jsonl` | 审计日志(发送、dry-run、失败记录) |

排版参数的默认值优先级:

```text
命令行参数 > 打印机档案 > 用户偏好 > 内置默认(A4 / normal 边距 / 1 份)
```

## 打印机搜索、登记与默认

```bash
PH="skill/printing-helper/scripts/ph.py"

# 统一只读搜索(合并 CUPS 发现、注册表与 stale 信息;不写任何文件)
python3 "$PH" printer search --json
python3 "$PH" printer search --query 书房 --transport usb
python3 "$PH" printer search --stream --refresh          # 只看支持 raw 流的可达设备

# 从发现结果登记(dry-run 先看 would_write,确认后去掉 --dry-run)
python3 "$PH" printer add --from-discovery 192.168.1.42:9100 --alias 网络打印机 --dry-run
python3 "$PH" printer add --from-discovery 192.168.1.42:9100 --alias 网络打印机 --no-default

# 增删别名(冲突返回退出码 4,payload 带 conflicts)
python3 "$PH" printer alias 办公室 --add 老办公室 --remove old --dry-run
python3 "$PH" printer alias 办公室 --add 老办公室

# 默认:注册表默认 / CUPS 系统默认,分别查看与设置
python3 "$PH" printer default --show                     # 对比 registry_default 与 system_default
python3 "$PH" printer default 办公室 --scope registry     # 只改注册表(默认值,保守)
python3 "$PH" printer default 办公室 --scope both         # 注册表 + lpoptions -d 同步系统默认
python3 "$PH" printer default 办公室 --scope both --dry-run
```

- `--scope` 缺省为 `registry`(不动系统状态);`system|both` 需要 `lpoptions -d` 权限,失败时不自动提权,返回 `consistent: false` 与 `warnings`。
- `printer add --default` 默认只设注册表默认;加 `--default-scope both` 才同步系统默认。
- 所有设置类动作(是否 dry-run 均记录)写入 `jobs.jsonl` 审计,`action` 为 `setup` / `alias` / `default`。
- 需要确认的状态变更(别名冲突、改系统默认等)复用退出码 7;`--dry-run` 成功仍返回 0。
- 不做专门的批量登记命令:逐个 `--from-discovery --dry-run` 汇总后一次确认。

---

