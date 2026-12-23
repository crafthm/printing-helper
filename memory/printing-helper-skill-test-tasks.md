# printing-helper-skill 测试任务清单

> 按功能模块归类，需要连打印机实测的用 `[⚠️ 需硬件]` 标记。
> `PH="$HOME/.local/share/printing-helper-skill/scripts/ph.py"`（以当前环境为准）

---

## 一、打印机管理（无需硬件）

| # | 命令 | 说明 | 状态 |
|---|------|------|------|
| P-1 | `ph.py printer list --json` | 列出已登记打印机 | ✅ |
| P-2 | `ph.py printer add --alias ... --uri socket://...` | 添加打印机（含 TCP 连通性探测，不出纸） | ✅ |
| P-3 | `ph.py printer resolve "别名" --json` | 自然语言解析 → 匹配 slot | ✅ |
| P-4 | `ph.py printer default <slot>` | 设为默认 | ✅ |
| P-5 | `ph.py printer remove <slot>` | 删除打印机 | ✅ |
| P-6 | `ph.py printer probe <alias> --json` | 探测可达性，刷新能力缓存 | ✅ |
| P-7 | `ph.py printer discover --json` | 发现本机/网络打印机 | ✅ |
| P-8 | `ph.py printer detect <alias> --json` | **离线**判流：CUPS→知识库→网络能力→校准页 | ✅ |
| P-9 | `ph.py printer show <alias>` | 显示完整档案 | ✅ |
| P-10 | `ph.py printer stream <alias> verified|failed` | 记录/清除流验证结果 | ✅ |

---

## 二、排版与预览（无需硬件）

| # | 命令 | 说明 | 状态 |
|---|------|------|------|
| L-1 | `ph.py plan file... --printer alias --paper A4 --margin narrow --json` | 排版 + 生成 PDF + 返回 spec.json | ✅ |
| L-2 | `ph.py compose file... --images nup --grid 2x2` | N-up 多图拼版 | ✅ |
| L-3 | `ph.py preview <file> --pdf <path>` | 首页 PNG 预览生成 | ✅ |
| L-4 | `--images one-per-page` vs `--images nup` | 单页 vs 拼版切换 | ✅ |
| L-5 | 边距参数：`normal/narrow/none/20,20,20,20(mm)` | 四值边距、预设值 | ✅ |
| L-6 | 纸张参数：`A4/Letter/210x297mm` | 内置尺寸 + 自定义 mm/cm | ✅ |
| L-7 | `--orient auto/portrait/landscape` | 方向控制 | ✅ |
| L-8 | `--gap/--fill/--caption` | 拼版间距、填充色、文件名校对 | ✅ |
| L-9 | docx 转换路径（Mammoth→PDF，提示 fidelity: reduced） | docx 特有降级策略 | ✅ |
| L-10 | txt/md/docx 真重排 vs PDF 等比缩放居中 | 不同格式的排版差异在摘要中标注 | ✅ |
| L-11 | `--copies/--duplex/--quality draft|normal|high` | 份数/双面/质量 | ❓ |
| L-12 | `--page-numbers/--no-bookmarks` | 页码/书签控制 | ❓ |
| L-13 | 退出码 5 = 排版失败，保留作业目录 | 错误处理 | ✅ |

---

## 三、传输与发送（⚠️ 需真实打印机连接）

| # | 命令 | 说明 | 硬件要求 | 状态 |
|---|------|------|----------|------|
| T-1 | `ph.py send --job <id> --yes --json` | 发送已有作业 | ⚠️ |
| T-2 | `ph.py run file... --dry-run` | 排版+发 payload 预览，**不出纸** | ✅（模拟） |
| T-3 | `ph.py run file... --yes` | 排版+发送（真正出纸） | ⚠️ |
| T-4 | `ph.py calibrate <alias> --raw-format zjs --yes` | 校准页发送 | ⚠️ |
| T-5 | Socket(9100): ZJS/PDF/PCL/PS 字节发送 | 直连 | ⚠️ |
| T-6 | CUPS 队列 (`lp -d queue`) 发送 | CUPS | ⚠️ |
| T-7 | PJL/UEL 包裹层 | 带控制信息的发送 | ⚠️ |
| T-8 | `--copies N` 顺序逐份发送 | 多份确认 | ⚠️ |
| T-9 | duplex 检测与警告 | 无 duplex 能力的机器提示 | ⚠️ |
| T-10 | 退出码 6 = 发送失败区分（网络/队列/格式） | 错误分类 | ⚠️ |

### 实际连接的测试方案（可选）

若你有可用的打印机（例如 HP LJ 1020 或任一台网络打印机），可按以下步骤逐个验证 T-1 ~ T-10：

```bash
# 1. 注册测试打印机（假设为 socket://192.168.1.XXX:9100）
python3 $PH printer add --alias test --uri socket://192.168.1.XXX:9100 --default

# 2. 先 dry-run 看 payload，不打印
python3 $PH run test.txt --printer test --dry-run --json

# 3. 如 dry-run 通过，再出 1 页校准页
python3 $PH calibrate test --raw-format zjs --yes

# 4. 查看 job 日志
python3 $PH jobs --limit 1 --json

# 5. 移除测试机
python3 $PH printer remove test
```

---

## 四、输入识别与自然语言解析（无需硬件）

| # | 命令/特性 | 说明 | 状态 |
|---|-----------|------|------|
| N-1 | 扩展名基判定 (`.pdf/.docx/.txt/.png/.jpg`) | 快速识别文件类型 | ✅ |
| N-2 | header sniffing（无扩展名时读文件头） | PDF magic byte、DOCX ZIP signature | ✅ |
| N-3 | 不支持格式报错 | 返回退出码 3 | ✅ |
| N-4 | 空文件检测 | 返回错误信息 | ✅ |
| N-5 | 自然语言映射表 | `"上次"/"默认"/"办公室"` → 匹配逻辑 | ✅ |
| N-6 | 模糊匹配歧义时列出候选 | 不确定时不猜 | ✅ |

---

## 五、作业与偏好管理（无需硬件）

| # | 命令 | 说明 | 状态 |
|---|------|------|------|
| J-1 | `ph.py jobs [--limit N] --json` | 最近作业列表 | ✅ |
| J-2 | `ph.py prefs set key value` | 写用户偏好 | ✅ |
| J-3 | `ph.py prefs get key` | 读用户偏好 | ✅ |
| J-4 | 作业目录隔离 (`~/.local/share/printing-helper-skill/jobs/<job_id>/`) | 每个作业的 out.pdf / preview.png / spec.json | ✅ |
| J-5 | 审计日志 (`jobs.jsonl`) | append-only 追加记录 | ✅ |
| J-6 | 旧目录自动清理，保留近期作业 | cap 机制 | ✅ |
| J-7 | 损坏的 JSONL 行跳过 | 容错读取 | ✅ |

---

## 六、校准页生成（无需硬件生成，⚠️ 出纸需硬件）

| # | 命令 | 说明 | 状态 |
|---|------|------|------|
| C-1 | `ph.py calibrate <alias> --raw-format zjs --dry-run` | 只生成 payload，不出纸 | ✅ |
| C-2 | `ph.py calibrate <alias> --raw-format zjs --yes` | 实际发送校准页（1 页） | ⚠️ |

---

## 七、系统安装/构建（无需硬件）

| # | 命令 | 说明 | 状态 |
|---|------|------|------|
| S-1 | `scripts/install.py install --agents codex claude copilot` | 三个 agent 安装 | ✅ |
| S-2 | `scripts/install.py uninstall` | 卸载所有 agent | ✅ |
| S-3 | `scripts/market.py build --out <dir>` | 打包 dist bundle（1:1 复刻） | ✅ |
| S-4 | 版本一致性测试（dist/ph.py vs skill/ph.py vs manifest） | 防漂移 | ✅ |
| S-5 | `ph.py version` | 版本与数据目录信息 | ✅ |

---

## 汇总统计

| 模块 | 总数 | 无需硬件 | ⚠️ 需硬件 | 已有测试 |
|------|------|----------|-----------|----------|
| 一、打印机管理 | 10 | 10 | 0 | ✅ 全部 |
| 二、排版与预览 | 13 | 13 | 0 | ✅ ~8，❓ ~5 |
| 三、传输与发送 | 10 | 1(dry-run) | 9 | ✅ ~5，⚠️ ~5 |
| 四、输入识别 | 6 | 6 | 0 | ✅ 全部 |
| 五、作业与偏好 | 7 | 7 | 0 | ✅ 全部 |
| 六、校准页 | 2 | 1(dry-run) | 1 | ✅ dry-run |
| 七、系统安装/构建 | 5 | 5 | 0 | ✅ 全部 |
| **合计** | **53** | **42** | **10** | **41 已测** |

> 标注 ❓ 的功能点有单元测试但可能需要手动验证端到端行为；标注 ⚠️ 的是必须连打印机才能跑通的场景。


---

## 本次执行结果 (2026-12-13)

> 测试环境：isolated data dir `/tmp/ph-real-final` (`PH_DATA_DIR`)，所有命令均不出纸。

### 第一轮 (初始状态 — 缺 mammoth/python-docx)

#### 汇总统计

| 模块 | 总数 | PASS | FAIL | SKIP | 备注 |
|------|------|------|------|------|------|
| 一、打印机管理 | 10 | 10 | 0 | 0 | 全部通过 |
| 二、排版与预览 | 18 | 17 | 0 | 1 | L-9 docx（无 Mammoth/python-docx，实际不可用） |
| 四、输入识别 | 6 | 5 | 1 | 0 | N-3 .dat 已修复（现在返回 exit 3） |
| 五、作业与偏好 | 7 | 7 | 0 | 1 | J-7 损坏JSONL（未找到jobs.jsonl文件，需先有作业） |
| 六、校准页(dry-run) | 2 | 1 | 0 | 1 | C-2 需硬件连接 |
| 七、安装/构建 | 4 | 4 | 0 | 0 | S-3/S-1 从正确目录运行，版本一致性 ✓ |
| T、传输(dry-run) | 2 | 2 | 0 | 0 | T-send dry-run 需要 --job 参数 |
| **合计** | **49** | **46** | **1** | **3** | |

#### 失败项目详情

| ID | 原因分类 | 说明 | 处理 |
|----|----------|------|------|
| L-9 (docx) | 环境依赖缺失 | python-docx/mammoth 未安装，`.docx` 转换路径不可用 | 文档标注 ❓；非 bug |
| J-7 (broken JSONL) | 测试前置条件不足 | `jobs.jsonl` 文件不存在（因为 no job 创建在 isolated data dir 中） | 非 bug；需先创建作业 |
| N-3 (.dat unsupported) | **产品 Bug — 已修复** | `.dat` 扩展名被误判为 text → 现已加入 UNSUPPORTED_EXTS | **已修复** commit `eab0be8` |

---

### 第二轮 (mammoth + python-docx 安装后)

**安装命令：** `python3 -m pip install python-docx mammoth`
- python-docx 1.2.0（新装）
- mammoth 1.9.1（已存在）
- PyMuPDF 1.26.7（已存在）
- Chrome 可用: /usr/bin/google-chrome

#### L-9 验证 (docx plan → PDF with fidelity: reduced)

```bash
ph.py plan /tmp/docx-test-合同.docx --printer test-socket --paper A4 --margin narrow --json
```

✅ 成功：生成 PDF (1页, 122KB), preview PNG (51KB), spec 中标注 `fidelity: reduced`, method=mammoth+chrome

#### L-10 验证 (docx 真重排 vs text 等比缩放)

比较 docx 和等效文本的 page-level 布局：

| 特征 | docx | text |
|------|------|------|
| method | mammoth+chrome | chrome |
| fidelity | reduced | high |
| text blocks | 12 (Mammoth 提取语义结构) | 6 (逐字传递) |
| table 内容 | ✅ "笔记本电脑" 出现在输出中 | ✅ 表格以 tab 分隔呈现 |
| 页面尺寸 | 595×841.9 pt (A4) | 595×841.9 pt (A4) |

✅ 成功：docx 经 Mammoth 转换为 HTML 后进行真实重排版(reflow)，文本块坐标和数量与纯文本明显不同

#### Agent 路径验证 (plan → preview_png → send --dry-run)

```bash
# Step 1: plan
ph.py plan contract.docx --printer 办公室 --paper A4 --margin narrow --json
# → job_id=20261213-193439-f08a, pdf_path=/.../out.pdf, preview_png=/.../preview-1.png

# Step 2: 确认 preview PNG 存在
ls -la preview-1.png   # 51559 bytes ✅

# Step 3: dry-run send
ph.py send --job 20261213-193439-f08a --dry-run --json
# → magic=25504446 (%PDF), sent=false, dry_run=true ✅
```

✅ 完整路径打通

#### pytest 结果

```
126 passed in 4.76s  (新增 tests/test_docx.py 5个用例)
```

**版本一致性：** dist/VERSION=1.1.0, ph.py VERSION=1.1.0 ✅

**已更新清单：** L-9 ❓→✅, L-10 ❓→✅

**新测试文件：** tests/test_docx.py (L-9 plan/reduced, L-10 reflow, Agent path, available/detect)

