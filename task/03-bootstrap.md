# T3 新增 `ph.py bootstrap [--yes]` + venv 注入

## 目标
幂等地把 L1 装进用户可写的数据目录，并让 `ph.py` 在缺包时自动用上它，做到"确认一次，后续无需重启、无需手工 pip"。

## 涉及文件
- `skill/printing-helper-skill/scripts/ph.py`（启动早期注入 `sys.path`；新增子命令）
- 新增 `skill/printing-helper-skill/scripts/bootstrap.py`（建 venv + 安装逻辑）
- `skill/printing-helper-skill/scripts/requirements.txt`（T1）、`doctor.py`（T2）
- `skill/printing-helper-skill/SKILL.md` 退出码章节（T4 同步）

## 实施要点
1. **venv 位置**：`registry.data_dir() / "venv"`，即 `~/.local/share/printing-helper-skill/venv`（支持 `PH_DATA_DIR`）。绝不建在 skill 目录内——marketplace 安装到插件缓存目录，可能只读（`scripts/market.py:93` 亦提示"技能位于插件缓存目录"）。
2. `bootstrap` 流程：
   - 调 `doctor` 判定 `missing`；若无 L1 缺失则直接返回 `{"ok": true, "changed": false}`，不重复安装（幂等）。
   - 无 `--yes` 时不写任何状态，返回退出码 **7**（沿用 `SKILL.md:90` 铁律"退出码 7 = 需要确认"），并在 JSON 中给出 `would_write`（将装哪些包、装到哪、预计行为）。与 `docs/nl-printer-management.md` 中提出的 `would_write` 契约保持一致。
   - 带 `--yes` 时：`python3 -m venv <venv>`（若已存在则复用）→ `<venv>/bin/python -m pip install -r requirements.txt` → 再次 `doctor` 校验 → 返回 `changed: true` + 安装结果。
   - 独立 venv 绕开 PEP 668 的 `EXTERNALLY-MANAGED`；本机是 anaconda 不受限，但客户 Ubuntu 系统 Python 常见此限制，不可直接用系统 `pip install --user` 兜底。
3. **sys.path 注入**：在 `ph.py` 顶层重依赖 import **之前**（:12-17 附近）检查 venv 的 `site-packages` 路径并 `sys.path.insert`。这样 bootstrap 装完后同一进程/后续调用立刻可用，**不重启自身**。仅在系统 Python 确实缺 L1 包时注入，避免覆盖客户已有版本。
   - 需按 `sys.version_info` 与 `sysconfig`/`lib/pythonX.Y/site-packages` 拼路径，兼容 `lib64` 情形。
4. 失败处理：venv 创建失败、pip 不可用/无网络、装完仍缺包 → 明确错误信息 + `fix_commands`，不要用 `main()` 的"内部错误"兜底吞掉；退出码沿用现有约定（1 内部错误 / 5 排版失败 / 6 发送失败 / 7 确认），新增失败不必造新码。
5. 不触碰 L2：Chrome/CUPS/gs/foo2zjs 不尝试安装，也不提权；只在结果里回显 `doctor` 的 `fix_commands` 供用户自行执行。
6. 可选：把本次 bootstrap 记入审计日志（`jobs.jsonl` 现有 append-only 机制）或单独的 `bootstrap.log`，便于排错；不要写进注册表本体。

## 验收标准
- 在隔离环境（`PH_DATA_DIR=/tmp/ph-bootstrap-test` + 一个不装 L1 的 Python）跑 `bootstrap --yes`，随后 `doctor --json` 返回 `ok: true`，且 `ph.py version --json`、`ph.py printer list --json` 正常。
- 第二次 `bootstrap --yes` 返回 `changed: false`，不产生新的网络安装动作。
- `bootstrap` 不带 `--yes` 退出码 7，且 `PH_DATA_DIR` 下无 venv 生成、无任何文件变化。
- 在模拟 `EXTERNALLY-MANAGED` 的环境下仍成功（venv 路径生效）。
- venv 位于数据目录，skill 目录（含 `dist/`）保持零改动；`git status` 无新增文件。
- 新增单元测试覆盖幂等/确认门禁/失败分支；现有 pytest 全绿。

## 依赖
T1（清单）、T2（缺失判定与 `fix_commands`）。T4 在门禁中调用它。

## 风险
- 客户机无网络时 pip 失败 → 必须有清晰报错与"离线需预装"提示，不能静默退化成 `ok: true`。
- 注入 `sys.path` 后若 venv 内包版本与系统包混用，可能出现 ABI 冲突（尤其 Pillow/PyMuPDF 的二进制扩展）；注入前应确认目标包确实存在于 venv，并优先整体使用 venv 而非混用。
- `python3 -m venv` 在部分最小化镜像缺 `ensurepip` → 需检测并给出明确提示，不在错误路径上继续尝试破坏性操作。
