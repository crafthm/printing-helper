# T1 新增 requirements.txt（运行期依赖清单）

## 目标
把 L1 Python 包固定为唯一可信来源，供 `doctor`（T2）与 `bootstrap`（T3）读取，避免两处各自硬编码包名导致漂移。

## 涉及文件
- 新增 `skill/printing-helper-skill/scripts/requirements.txt`（与 `ph.py` 同目录，随 skill 一起分发）
- 可能需改 `scripts/market.py` 的打包清单（确认 `scripts/` 是整目录复制，若是则无需改动）

## 实施要点
1. 仅列 4 个运行期包，pytest 等开发依赖排除：
   - `PyMuPDF`（`fitz`，`compose.py:11`）
   - `Pillow`（`PIL`，`compose.py:12`）
   - `markdown`
   - `mammoth`（docx 路径，缺失时当前提示 `pip install mammoth`）
2. 优先用下限版本约束（如 `PyMuPDF>=1.23`），避免锁死版本导致客户机已有新版本被降级/冲突；不确定的下限可只写包名。
3. 每行一个包，纯文本，无注释语法之外的复杂格式，方便 T2/T3 直接按行解析。
4. 确认分发链路：`scripts/market.py build` 与 `scripts/install.py` 均需把该文件带到客户机；若打包是文件白名单则补进去。
5. 根 `README.md:41` 的「环境要求」章节补一条指向该清单的说明（可选，与 T4 的 dist README 同步）。

## 验收标准
- `python3 -m pip install -r skill/printing-helper-skill/scripts/requirements.txt --dry-run` 在本机可解析成功（不实际安装）。
- 4 个包名与实际 import 名/代码引用逐一对应，无遗漏、无多余。
- 从 `scripts/market.py build --out /tmp/ph-dist` 生成的包内能找到 `skills/printing-helper-skill/scripts/requirements.txt`。
- 现有 pytest 全绿（不改动任何运行逻辑）。

## 依赖
无。可先行。

## 风险
- `mammoth` 属可选路径（仅 docx），若把它列为必需会让 doctor 在纯 PDF 场景误报缺失 → T2 需区分 `required` / `optional` 两类，或全部按必需并在文案中说明影响范围。此项需与 T2 一并确认。
