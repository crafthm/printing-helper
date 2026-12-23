# 环境准备 TODO 清单

> 目标：客户安装 skill 后"装完就能用"。安装时刻无可执行点（marketplace 只复制目录），落地形态是**首次触发时自动准备**。
> 顺序：T1 → T2 → T3 → T4（后者依赖前者）。勾选即代表完成并已跑通对应验收。
> 进度：**36 / 37**（最后一项受限于本机无网络，见文末说明）

## T1 · `requirements.txt`

- [x] 新建 `skill/printing-helper-skill/scripts/requirements.txt`，只列 4 个运行期包（排除 pytest）
- [x] 核对包名 ↔ import 名映射：`PyMuPDF→fitz`、`Pillow→PIL`、`markdown`、`mammoth`
- [x] 用下限版本约束而非锁死版本
- [x] 确认打包链路（`scripts/market.py build` / `scripts/install.py`）把该文件带到客户机
- [x] `pip install -r ... --dry-run` 验证可解析；pytest 全绿
- [x] 定夺 `mammoth` 属必需还是可选（决定 T2 的 missing 分级）

## T2 · `ph.py doctor --json`（只读自检）

- [x] 先解决启动崩溃：`ph.py:17-26` 顶层 import 经 `compose.py:11` 拉起 `fitz`/`PIL`，缺包时 doctor 自己也跑不起来
- [x] 顶层 `try/except ImportError` 包住重依赖，仅对 `doctor`/`bootstrap`/`version` 放行，其余给明确缺失提示
- [x] 新增 `doctor.py`，L1 检测用 `importlib.util.find_spec`（不 import，保持只读）
- [x] L2 检测 `shutil.which`：Chrome/Chromium 多别名任一命中；区分必需/可选（`ippfind`/`avahi` 仅网络发现）
- [x] L3 检测 `registry.data_dir()`（`registry.py:36`，支持 `PH_DATA_DIR`）可写
- [x] 采集环境：Python 版本、`EXTERNALLY-MANAGED`（PEP 668）、venv 是否已存在
- [x] 定义 `--json` 契约：`ok` / `layers` / `missing` / `fix_commands` / `needs_bootstrap` / `needs_user_action`
- [x] 人类可读模式输出分组清单 + 修复命令
- [x] `fix_commands` 中 sudo 命令只输出不执行；L1 修复指向 `bootstrap --yes`
- [x] 全程只读、退出码恒 0（结果用 JSON 表达，不误判为命令失败）
- [x] 复用 `references/troubleshooting.md:85` 的依赖表，避免两处维护
- [x] 补单测（齐全/缺失/PEP668/数据目录不可写）；验证运行前后数据目录零变化

## T3 · `ph.py bootstrap [--yes]` + venv 注入

- [x] venv 固定放 `registry.data_dir()/venv`，**不建在 skill 目录**（插件缓存可能只读）
- [x] 幂等：先调 doctor，无 L1 缺失直接返回 `changed: false`
- [x] 无 `--yes` → 退出码 7 + `would_write`（不写任何状态），沿用 `SKILL.md:90` 确认铁律
- [x] 带 `--yes` → `python3 -m venv` → `<venv>/bin/python -m pip install -r requirements.txt` → 重跑 doctor 校验
- [x] 独立 venv 绕开 PEP 668，不用 `pip install --user` 兜底
- [x] `ph.py` 在顶层重依赖 import **之前**注入 venv 的 site-packages，装完即时可用、不重启自身
- [x] 仅在系统 Python 真缺包时注入，避免覆盖客户已有版本；处理 `lib64` 情形
- [x] 失败（无网络 / 无 ensurepip / 装完仍缺）给明确提示，别被 `main()` 的"内部错误"吞掉
- [x] 不触碰 L2、不提权；只回显 `doctor` 的 `fix_commands`
- [x] 补单测（幂等/确认门禁/失败分支）；隔离 `PH_DATA_DIR` 验证 `version`/`printer list` 可用

## T4 · 启动门禁 + 安装文档

- [x] `SKILL.md` 在「标准流程」前加第 0 步：每次触发先 `ph.py doctor --json`
- [x] 写清 L1 缺失话术：复述清单 + 安装位置，确认后由 Agent 代跑 `bootstrap --yes`，装完重跑 doctor
- [x] 写清 L2 缺失话术：只输出 `sudo apt install ...` 请用户自行执行，不代跑；说明受影响功能
- [x] 写清 L3 异常话术：提示 `PH_DATA_DIR` 覆盖；门禁失败不继续后续命令
- [x] 「退出码」章节补：`bootstrap` 无 `--yes` 也返回 7，不新增退出码
- [x] `scripts/market.py:227` 的 `DIST_README` 模板补「环境要求」章节（对齐根 `README.md:41`）
- [x] 明确三层表述：安装不自动装依赖 / 首次使用确认后补齐 L1 / L2 需 sudo 自行预装
- [x] 用 `market.py build` 重新生成 `dist/README.md`，核对 SKILL.md 1:1 复刻与版本一致性测试
- [ ] 端对端演练：缺 L1 → 确认 → 自动补齐 → `printer discover --json`；L2 缺失给 apt 命令而非"内部错误"

---

**未完成项说明**：本机无外网且 pip 无缓存 wheel，`bootstrap --yes` 的真实 pip 安装无法跑完（两次分别 300s/180s 超时）。已验证的部分：`doctor` 在缺依赖解释器下正常返回 JSON、无 `--yes` 退出码 7、venv 创建成功、pip 失败/超时给出明确提示而非"内部错误"、注入 venv 后 `doctor`/`version` 可用；完整安装需在能联网的客户机复验。

**参考**：各任务的详细设计、验收标准与风险见 `01-requirements.md` ~ `04-skill-gate-and-dist-readme.md`。
**关键约束**：`task/` 在 `.gitignore` 中，清单不会进 git。
