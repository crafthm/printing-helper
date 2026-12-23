# T2 新增 `ph.py doctor --json`（只读自检）

## 目标
提供稳定的机器可读自检：列出 L1/L2/L3 缺失项与对应修复命令，**不安装任何东西、不写任何状态**，供 SKILL.md 启动门禁（T4）判定。

## 涉及文件
- `skill/printing-helper-skill/scripts/ph.py`（`build_parser()` 在 :719，`main()` 在 :868 附近）
- 新增 `skill/printing-helper-skill/scripts/doctor.py`（自检逻辑与命令表，保持 `ph.py` 轻薄）
- `skill/printing-helper-skill/scripts/requirements.txt`（T1，作为 L1 包名来源）
- `skill/printing-helper-skill/SKILL.md`、`references/troubleshooting.md`（T4 更新文案；`troubleshooting.md:85` 已有「依赖 → 缺失时」表，可复用其条目避免重复维护）

## 实施要点
1. **先解决启动崩溃**：`ph.py:17-26` 顶层 import `compose` 等，而 `compose.py:11` 顶层 `import fitz` / `from PIL import Image`。L1 缺失时 `ph.py` 在任何子命令前就抛 `ImportError`，被 `main()` 的兜底（:881）包成"内部错误"退出码 1，`doctor` 根本跑不起来。方案二选一：
   - 把重依赖改为按需 lazy import（影响面大，需回归 compose 相关测试）；或
   - 顶层用 `try/except ImportError` 包住，仅对 `doctor` / `bootstrap` / `version` 放行，其余命令给出明确缺失提示而非"内部错误"。
   推荐后者，改动最小。
2. `doctor --json` 输出契约（与现有 `--json` 风格一致）：
   ```json
   {"ok": false, "layers": {"l1": [...], "l2": [...], "l3": [...]},
    "missing": [{"name": "PyMuPDF", "layer": "l1", "impact": "所有排版/预览功能"}],
    "fix_commands": ["pip install -r requirements.txt", "sudo apt install ..."],
    "needs_bootstrap": true, "needs_user_action": ["..."]}
   ```
   `ok` 为 true 时 `missing` / `fix_commands` 为空数组。
3. 检测项：
   - L1：`importlib.util.find_spec` 检查 `fitz` / `PIL` / `markdown` / `mammoth`（注意 import 名 ≠ 包名，需映射表）。
   - L2：`shutil.which` 检查 `google-chrome` / `chromium` / `lp` / `lpstat` / `lpoptions` / `gs` / `ippfind` / `avahi-browse` / `foo2zjs-wrapper` / `pip3`。区分"必需"与"可选"（如 `ippfind`/`avahi-browse` 仅网络发现用，`discover.py:23` 把未安装塞进 `warnings` 而不报错）。
   - L3：`registry.data_dir()`（`registry.py:36`，支持 `PH_DATA_DIR`）可写、`printers.json` / `preferences.json` / `jobs/` 可创建。
   - 附带记录环境信息：Python 版本、`EXTERNALLY-MANAGED` 是否存在（PEP 668，决定 T3 是否必须走 venv）、venv 是否已存在。
4. `fix_commands` 中 `sudo apt install ...` 类命令**只输出不执行**；L1 的修复命令应指向 T3 的 `bootstrap --yes`（而非裸 `pip install`，以绕开 PEP 668）。
5. 人类可读模式（`--json` 未指定）输出分组清单 + 修复命令，便于 Agent 直接复述给用户。
6. 全程只读：不建目录、不写注册表、不发网络探测。退出码恒为 0（自检结果在 JSON 里表达），避免门禁把"有缺失"误判成命令失败。

## 验收标准
- 依赖齐全的本机：`doctor --json` 返回 `ok: true`、`missing: []`。
- 用 `PH_DATA_DIR` 指向不可写路径、或临时屏蔽某个包（如 `PYTHONPATH` 注入假模块 / 隔离 venv 只装部分包），`missing` 能准确列出且 `fix_commands` 非空。
- **关键**：在缺 `fitz` 的最小环境里 `ph.py doctor --json` 仍能正常返回 JSON，不出现退出码 1 / "内部错误"。
- 运行 `doctor` 前后 `~/.local/share/printing-helper-skill/` 无任何文件变化（`find` 对比）。
- 新增单元测试覆盖齐全/缺失/PEP668/数据目录不可写四种情形；现有 pytest 全绿。

## 依赖
T1（包名来源）。T3 复用其 `missing` 判定，T4 用其输出做门禁。

## 风险
- 检测 `shutil.which` 时 Chrome 在不同发行版名字不同（`google-chrome` / `chromium` / `chromium-browser`），需按"任一存在即通过"处理，否则误报。
- `find_spec` 对部分包会触发父包导入副作用；优先用 `find_spec` 而非 `import`，保持只读。
