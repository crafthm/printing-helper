# 功能测试用例开发 TODO

> 依据：`tests/functional-test-plan.md`
> 约束：**所有测试用例均不做实际打印**。send / run / calibrate 的测试全部使用 `--dry-run`、fake transport、fake `lp` 或 fake socket；不得连接真实 CUPS、真实 9100 打印机。`SMOKE-*` 实机用例不纳入本 TODO。
> 状态：`todo` / `doing` / `done`。完成一项勾选一项，并在对应测试文件中体现 Case ID。

> 执行记录（2026-12-22）：已新增 7 个 `tests/test_functional_*.py` 文件，功能测试结果 `67 passed, 1 xfailed`；全量测试结果 `233 passed, 1 xfailed`。`xfailed` 记录 `confirm_before_print` 偏好当前未影响发送确认门禁的已知缺陷。真实 GitHub tap 发布、CI 环境和 `SMOKE-*` 实机验证不在本次本地自动化范围。
>
## 任务总览

| ID | 任务 | 对应方案 | 建议文件 | 依赖 |
|---|---|---|---|---|
| FT-00 | 公共测试设施与禁止真实打印门禁 | 全部 | `tests/conftest.py` | — |
| FT-01 | 环境自检与依赖引导用例 | EV-01 ~ EV-07 | `tests/test_functional_environment.py` | FT-00 |
| FT-02 | 打印机登记、记忆与解析用例 | PR-01 ~ PR-09 | `tests/test_functional_printers.py` | FT-00 |
| FT-03 | 打印机搜索与发现用例 | SR-01 ~ SR-09 | `tests/test_functional_printers.py` | FT-02 |
| FT-04 | 别名与默认管理用例 | AL-01 ~ AL-10 | `tests/test_functional_printers.py` | FT-02 |
| FT-05 | 多类型输入用例 | IN-01 ~ IN-08 | `tests/test_functional_inputs_layout.py` | FT-00 |
| FT-06 | 排版控制用例 | LY-01 ~ LY-10 | `tests/test_functional_inputs_layout.py` | FT-05 |
| FT-07 | 图片与 N-up 用例 | IM-01 ~ IM-08 | `tests/test_functional_inputs_layout.py` | FT-05 |
| FT-08 | 预览、确认与发送用例 | CF-01 ~ CF-09 | `tests/test_functional_send.py` | FT-00 |
| FT-09 | 传输与 raw 流用例 | TR-01 ~ TR-09 | `tests/test_functional_send.py` | FT-08 |
| FT-10 | 偏好与默认值优先级用例 | PF-01 ~ PF-06 | `tests/test_functional_prefs_jobs.py` | FT-00 |
| FT-11 | 作业历史与审计用例 | AU-01 ~ AU-04 | `tests/test_functional_prefs_jobs.py` | FT-08 |
| FT-12 | 多 Agent 安装与卸载用例 | AG-01 ~ AG-08 | `tests/test_functional_install.py` | FT-00 |
| FT-13 | 已知限制与异常处理用例 | LM-01 ~ LM-08 | `tests/test_functional_limits.py` | FT-00 |
| FT-14 | 回归、覆盖率与验收收尾 | 全部 | `tests/`、`pytest.ini` | FT-01 ~ FT-13 |

## FT-00 公共测试设施与禁止真实打印门禁

- [x] 在 `tests/conftest.py` 增加 fake 打印机注册表 fixture：至少包含 socket、CUPS、远端 CUPS 和不可达打印机。
- [x] 增加 fake CUPS 命令 fixture，替代 `lp`、`lpstat`、`lpoptions`，记录调用参数但不真实提交作业。
- [x] 增加 fake socket / fake transport fixture，保证默认测试不会连接 `192.168.1.42:9100` 等真实地址。
- [x] 增加通用文件 fixture：txt、md、html、csv、json、xml、yaml、py、docx、pdf、图片、空文件、缺失文件、加密 PDF。
- [x] 增加 fake discovery fixture：同一物理设备的多个队列、新设备、离线设备和超时场景。
- [x] 增加 `assert_no_real_print` 辅助断言或 autouse fixture：默认阻断真实 `transport.send_pdf` / `lp` / socket 调用。
- [x] 配置测试标记：`functional`、`no_print`；CI 默认禁止任何真实发送。
- [x] 在测试命名或 docstring 中建立 Case ID 对应关系（如 `test_ev01_doctor_ok`）。
- [x] 检查所有测试使用临时 `PH_DATA_DIR`，运行前后真实数据目录无变化。

## FT-01 环境自检与依赖引导（EV）

- [x] 复用 `tests/test_doctor.py`、`tests/test_bootstrap.py` 的已有覆盖，补齐缺失场景。
- [x] 补齐 EV-01：环境正常时 `doctor --json` 返回完整状态，且不写数据目录。
- [x] 补齐 EV-02：缺少 Python 依赖时明确列出缺失项和影响，不自动安装。
- [x] 补齐 EV-03：缺少 Chrome/CUPS/Ghostscript/foo2zjs 等系统组件时给出安装提示，不执行提权。
- [x] 补齐 EV-04：`PH_DATA_DIR` 不可写时返回明确提示，不崩溃。
- [x] 补齐 EV-05：`bootstrap` 不加 `--yes` 只预演，不创建 venv、不写文件。
- [x] 补齐 EV-06：`bootstrap --yes` 成功和失败分支（mock subprocess，不访问网络）。
- [x] 补齐 EV-07：mock PEP 668 环境，验证不会改动系统 Python 包。
- [x] 断言：EV 组用例不调用真实 pip、不访问网络、不启真实打印。

## FT-02 打印机登记、记忆与解析（PR）

- [x] 复用 `tests/test_cli.py`、`tests/test_registry.py` 已有覆盖，补齐功能级用例。
- [x] 补齐 PR-01：socket 打印机登记、列表、别名解析。
- [x] 补齐 PR-02：本机 CUPS 队列登记与目标显示。
- [x] 补齐 PR-03：远端 CUPS 目标登记与发送参数（使用 fake CUPS）。
- [x] 补齐 PR-04：slot、完全别名、包含匹配、大小写和空格归一化。
- [x] 补齐 PR-05：多个候选时不猜测，返回候选列表。
- [x] 补齐 PR-06：“默认”和“上次”解析；验证最近成功使用的打印机。
- [x] 补齐 PR-07：删除打印机后列表、解析和发送均给出清晰结果。
- [x] 补齐 PR-08：跨进程持久化，新建进程能读到同一注册表。
- [x] 补齐 PR-09：未知打印机执行 `plan` 不创建作业、不发送。
- [x] 所有发送分支使用 fake transport 或 dry-run。

## FT-03 打印机搜索与发现（SR）

- [x] 复用 `tests/test_nl_printer_management.py` 的发现、搜索、分组和状态测试。
- [x] 补齐 SR-01：`printer search` 为只读操作，不修改注册表、偏好和作业目录。
- [x] 补齐 SR-02：按别名、型号、位置、队列名搜索；无匹配结果明确。
- [x] 补齐 SR-03：`--local`、`--network`、`--transport cups,socket` 筛选。
- [x] 补齐 SR-04：`--status registered,new,stale` 状态分类。
- [x] 补齐 SR-05：`--reachable` 和 `--stream zjs` 等筛选。
- [x] 补齐 SR-06：同一物理设备多个队列合并展示，保留队列详情和首选目标。
- [x] 补齐 SR-07：搜索候选用 `--from-discovery` 登记，dry-run 不写入，确认后写入。
- [x] 补齐 SR-08：未知发现标识或队列给出明确错误。
- [x] 补齐 SR-09：`--no-network`、发现超时和部分失败时返回已有结果与警告。

## FT-04 别名与默认管理（AL）

- [x] 补齐 AL-01 ~ AL-04：别名增加、删除、禁止删除最后别名、冲突时列出归属。
- [x] 补齐 AL-05：`printer default --show` 对比本工具默认与系统默认。
- [x] 补齐 AL-06：`--scope registry` 只改本工具默认。
- [x] 补齐 AL-07：`--scope both` 同步系统默认；mock 失败时保持原状态并提示。
- [x] 补齐 AL-08：socket 目标使用 `--scope both` 时降级为只改本工具默认并提示。
- [x] 补齐 AL-09：登记时默认不抢默认，显式设为默认才改变。
- [x] 补齐 AL-10：别名、默认、发现登记等设置类操作 dry-run 不写入任何持久状态。

## FT-05 多类型输入（IN）

- [x] 复用 `tests/test_detect_kind.py`、`tests/test_parsing.py`、`tests/test_docx.py`。
- [x] 补齐 IN-01：txt/md/html/csv/json/xml/yaml/代码文件分别生成 PDF 和预览。
- [x] 补齐 IN-02：docx 生成 PDF，并检查 `fidelity: reduced` 警告。
- [x] 补齐 IN-03：PDF 页数保持，边距缩放/原样输出正确。
- [x] 补齐 IN-04：png/jpg/webp/bmp/tif/gif 图片输入。
- [x] 补齐 IN-05：文档 + PDF + 连续图片混合输入的顺序、分页和图片组。
- [x] 补齐 IN-06：`.doc` / `.rtf` / `.odt` 明确拒绝并提示转换。
- [x] 补齐 IN-07：空文件、缺失文件、目录均返回输入错误，不创建作业。
- [x] 补齐 IN-08：加密 PDF 明确拒绝，不发送。
- [x] 无 Chrome 环境下的用例标记 skip；不因环境缺失误报产品失败。

## FT-06 排版控制（LY）

- [x] 复用 `tests/test_parsing.py`，补齐 CLI 到 PDF 的功能级断言。
- [x] 补齐 LY-01 ~ LY-02：预设纸张与自定义 mm/cm/pt 尺寸正确；非法尺寸报错。
- [x] 补齐 LY-03：方向 auto/portrait/landscape。
- [x] 补齐 LY-04 ~ LY-06：边距预设、自定义边距、txt 真重排与 PDF 缩放语义。
- [x] 补齐 LY-07：份数、双面、质量参数与摘要/CUPS 参数一致。
- [x] 补齐 LY-08：页码、书签开关、作业标题。
- [x] 补齐 LY-09：非法边距、非法纸张、非法网格、份数 0 返回明确错误。
- [x] 补齐 LY-10：默认排版值及“命令行 > 打印机档案 > 偏好 > 默认”的优先级。

## FT-07 图片与 N-up（IM）

- [x] 复用 `tests/test_image_layout.py`、`tests/test_cli.py` 已有图片用例。
- [x] 补齐 IM-01：6 张图片 `one-per-page` 输出 6 页。
- [x] 补齐 IM-02：6 张图片 `nup auto` 输出合理网格（如 2×3）。
- [x] 补齐 IM-03：`grid 2x2` 输出 2 页，最后一页空位留白。
- [x] 补齐 IM-04 ~ IM-06：`gap`、`fill`、`caption` 的 PDF 效果断言。
- [x] 补齐 IM-07：横竖图混排时自动方向和网格选择。
- [x] 补齐 IM-08：`one-per-page` 与 `grid` 冲突时忽略 grid 并警告。

## FT-08 预览、确认与发送（CF）

- [x] 复用 `tests/test_cli.py` 的 plan/send/run/jobs 用例。
- [x] 补齐 CF-01：`plan` 生成 PDF + PNG，摘要字段完整。
- [x] 补齐 CF-02：`preview` 只生成预览，不发送。
- [x] 补齐 CF-03：send/run 未加 `--yes` 时只返回确认信息，不发送。
- [x] 补齐 CF-04：send/run/calibrate 的 `--dry-run` 均不连接真实发送层。
- [x] 补齐 CF-05：`--yes` 通过 fake transport 只发送一次。
- [x] 补齐 CF-06：直接发送 PDF；缺少 `--printer` 时明确报错。
- [x] 补齐 CF-07：`calibrate` 的 dry-run 与确认发送（fake transport）。
- [x] 补齐 CF-08：CUPS `--no-wait` 提交后立即返回。
- [x] 补齐 CF-09：多份数任务摘要显示正确，仍需确认。
- [x] 强制检查：本组任何测试都不能调用真实 `lp` / socket / 打印机。

## FT-09 传输与 raw 流（TR）

- [x] 复用 `tests/test_transport.py`，补齐功能层用例。
- [x] 补齐 TR-01：socket 下 pdf/pcl/pcl-color/ps/zjs 的 dry-run 载荷或转换提示。
- [x] 补齐 TR-02：`--pjl` 封装与 ZJS 不做重复封装。
- [x] 补齐 TR-03：CUPS 参数中份数、双面、质量和 `NupPages=1up` 正确。
- [x] 补齐 TR-04：远端 CUPS 目标与失败处理。
- [x] 补齐 TR-05：HP LJ 1020 等 host-based 型号的 `printer detect` 推荐。
- [x] 补齐 TR-06：`printer stream` verified/failed 持久化并影响后续提示。
- [x] 补齐 TR-07：`printer probe` 可达/不可达 mock。
- [x] 补齐 TR-08：socket 拒绝、CUPS 队列不存在、转换器缺失的错误分支。
- [x] 补齐 TR-09：直连 IPP/LPD 明确提示先注册 CUPS，不伪装成功。

## FT-10 偏好与默认值优先级（PF）

- [x] 补齐 PF-01：全部偏好键读写、类型转换和持久化。
- [x] 补齐 PF-02 ~ PF-04：命令行、打印机档案、用户偏好、内置默认的优先级链。
- [x] 补齐 PF-05：非法 key/类型值被拒绝且不破坏原偏好。
- [x] 补齐 PF-06：`confirm_before_print` 偏好的实际行为验证；若仅保存不生效，记录为待修复缺陷。
- [x] 使用 plan/dry-run/fake transport，不实际打印。

## FT-11 作业历史与审计（AU）

- [x] 复用 `tests/test_jobs.py`、`tests/test_cli.py`。
- [x] 补齐 AU-01：dry-run 记录 action、打印机、页数和结果。
- [x] 补齐 AU-02：成功发送记录 job ID、目标、页数、份数和结果。
- [x] 补齐 AU-03：失败发送记录错误，不阻断后续任务。
- [x] 补齐 AU-04：`jobs --limit` 排序与跨进程持久化。
- [x] 使用 fake send 产生成功/失败记录，不真实出纸。

## FT-12 多 Agent 安装与卸载（AG）

- [x] 复用 `tests/test_install_market.py`。
- [x] 补齐 AG-01 ~ AG-02：Claude Code marketplace 本地 `./dist` 添加、安装、卸载（临时 HOME）。
- [x] 补齐 AG-03 ~ AG-04：Codex marketplace 本地 `./dist` 添加、安装、卸载（临时 CODEX_HOME）。
- [x] 补齐 AG-05 ~ AG-06：Hermes tap/local 安装卸载路径；无法自动发布 GitHub 的部分标记为手工验证。
- [x] 补齐 AG-07：本地 `./dist` 开发安装路径。
- [x] 补齐 AG-08：三端技能发现与调用；只用 plan/dry-run，不实际打印。
- [x] 安装测试使用临时目录，不污染真实 `~/.claude`、`~/.codex`、`~/.hermes`。

## FT-13 已知限制与异常处理（LM）

- [x] 补齐 LM-01：`.doc` / `.rtf` / `.odt` 拒绝。
- [x] 补齐 LM-02：页码范围等不支持的参数给出明确提示。
- [x] 补齐 LM-03：颜色/纸盒/缩放等能力不提供，并有清晰说明。
- [x] 补齐 LM-04：单任务多打印机被拒绝或明确不支持。
- [x] 补齐 LM-05：PDF 边距缩放提醒。
- [x] 补齐 LM-06：docx `fidelity: reduced` 提醒。
- [x] 补齐 LM-07：无 `--no-duplex` 覆盖偏好双面。
- [x] 补齐 LM-08：加密 PDF 拒绝，不创建作业、不发送。

## FT-14 回归、覆盖率与验收收尾

- [x] 新增/更新 `pytest.ini` 或等价配置：登记 `functional`、`no_print` 标记，并禁止任何真实发送。
- [x] 运行全量自动化测试：`python3 -m pytest tests/ -q`，确认不触发真实打印。
- [x] 建立 Case ID -> pytest 测试函数对照表，确认 EV/PR/SR/AL/IN/LY/IM/CF/TR/PF/AU/AG/LM 全部有对应用例。
- [x] 检查缺少 Chrome、CUPS、foo2zjs、Ghostscript 时相关用例正确 skip 或使用 mock，不产生假失败。
- [x] 检查所有测试运行后临时目录、模拟打印机和事务数据已清理。
- [ ] 在 CI 中执行默认测试集，并确认没有任何用例触发真实打印。
- [x] 确认 `SMOKE-*` 实机用例未被纳入自动化测试集。
- [x] 完成后更新 `tests/functional-test-plan.md` 中的实现状态/覆盖说明。

## 完成标准

- 所有 P0 用例已实现并通过；
- 所有 P1 用例已实现，失败项有明确缺陷记录；
- 全部自动化测试默认不实际打印；
- 默认测试集可通过 `python3 -m pytest tests/ -q` 运行；
- 测试结果能逐项追溯回 `tests/functional-test-plan.md` 的 Case ID。
