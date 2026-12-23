# T4 启动门禁 + dist/README.md 环境要求章节

## 目标
把 T2/T3 串成客户可感知的完整体验：装完第一次说"找找打印机" → 自检 → 缺 L1 时确认后自动补齐 → 正常运行；缺 L2 时给出明确命令，不静默失败。

## 涉及文件
- `skill/printing-helper-skill/SKILL.md`（新增「启动门禁」章节；`## 铁律` :83、`## 标准流程` :92、`## 退出码` :164、`## 安装与分发` :185）
- `scripts/market.py` 的 `DIST_README` 模板（:227，生成 `dist/README.md`）
- `dist/README.md`（由 `market.py build` 重新生成，不手改）
- 可选 `skill/printing-helper-skill/references/troubleshooting.md`（:85 的依赖表与 doctor 输出对齐）

## 实施要点
1. **SKILL.md 启动门禁**（放在 `## 标准流程` 之前，作为每次触发的第 0 步）：
   - 先执行一次 `ph.py doctor --json`（只读、无副作用）。
   - `ok: true` → 直接进入标准流程。
   - L1 缺失 → 向用户**复述缺失包清单与将安装的位置**（`~/.local/share/printing-helper-skill/venv`），确认后由 Agent 代跑 `ph.py bootstrap --yes`；不得未经确认就安装（沿用退出码 7 的确认铁律）。装完重跑 doctor 确认。
   - L2 缺失 → 只输出 `fix_commands` 中的 `sudo apt install ...` 命令，请用户自行执行；**不代跑、不提权**。同时说明受影响功能（如无 Chrome 则 txt/md/docx 渲染失败退出码 5；无 CUPS 则 `discover` 结果为空）。
   - L3 异常（数据目录不可写）→ 提示 `PH_DATA_DIR` 覆盖方式。
   - 门禁失败时不继续后续命令，避免"内部错误"式误导。
2. **退出码章节**补充：`bootstrap` 不带 `--yes` 也返回 7，归入现有"看到 7 就复述摘要、确认后加 `--yes` 重跑"规则，不新增码。
3. **DIST_README 模板**：在 `## 安装` 之前补「环境要求」章节，内容对齐根 `README.md:41`，并明确：
   - 必备 Python 3 + 4 个运行期包（首次触发时技能会自检并在确认后自动装到用户数据目录，不需手工 pip）。
   - 需客户自行预装的系统组件（Chrome/Chromium、CUPS、gs、foo2zjs 驱动、avahi/ippfind 等），给出 `apt` 示例命令；说明这些需 sudo，安装器不会也不应自动装。
   - 安装本身只复制 `skills/printing-helper-skill` 目录，**不安装依赖**（澄清用户可能的误解）。
4. 用 `python3 scripts/market.py build --out dist` 重新生成并核对 `dist/README.md`；确认 `dist/skills/printing-helper-skill/SKILL.md` 与源一致（`market.py` 已有 1:1 复刻与版本一致性测试）。
5. 端对端演练一次：在隔离 `PH_DATA_DIR` 且缺 L1 的环境，按门禁话术走 `doctor → bootstrap --yes → doctor → printer discover --json`，记录结果。

## 验收标准
- `dist/README.md` 含「环境要求」章节，且含"安装不自动装依赖 / 首次使用自动补齐 L1 / L2 需 sudo 自行安装"三层表述。
- `SKILL.md` 的门禁步骤能被 Agent 无歧义执行（明确命令、`--json`、退出码、确认话术）；不新增退出码。
- `dist/skills/printing-helper-skill/SKILL.md` 与源 `skill/printing-helper-skill/SKILL.md` 逐字一致；`dist/VERSION`、manifest 版本一致性测试通过。
- 端对端演练：缺 L1 → 确认 → 自动补齐 → `printer discover --json` 正常返回；L2 缺失时不出现"内部错误"，而是明确的 apt 命令提示。
- 现有 pytest 全绿（含版本一致性/打包复刻测试）。

## 依赖
T2（doctor 可用）、T3（bootstrap 可调用）。T4 是收尾，完成后四项闭环。

## 风险
- 门禁若写成"每次都跑 doctor"，会给每个会话增加一次进程启动开销；可接受，但不要引入网络探测或写操作。
- `dist/README.md` 由模板生成，手改会被下次 build 覆盖 → 只改 `scripts/market.py` 的 `DIST_README`。
- SKILL.md 的 `description` / 触发词不要因新增章节被稀释，门禁是流程步骤而非新的触发条件。
