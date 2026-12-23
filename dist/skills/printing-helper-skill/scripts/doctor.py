"""Read-only environment self-check (``ph.py doctor``).

Checks three layers without installing anything or creating directories:
  L1 Python packages listed in requirements.txt
  L2 system binaries that need sudo / a package manager
  L3 the runtime data directory (must be writable)

``bootstrap`` consumes ``missing`` / ``fix_commands`` from this module.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import sys
import sysconfig
from pathlib import Path

import registry  # noqa: E402  (same directory; ph.py puts HERE on sys.path)

HERE = Path(__file__).resolve().parent
REQUIREMENTS = HERE / "requirements.txt"

# package name -> (import name, severity, impact when missing)
L1_SPEC: dict[str, tuple[str, str, str]] = {
    "PyMuPDF": ("fitz", "required", "排版/预览核心（compose.py 顶层导入），缺失时所有命令无法启动"),
    "Pillow": ("PIL", "required", "图片排版（compose.py 顶层导入），缺失时所有命令无法启动"),
    "markdown": ("markdown", "optional", ".md/.markdown 转 PDF 需要"),
    "mammoth": ("mammoth", "optional", ".docx 转 PDF 需要；现有代码已有 find_spec 降级提示"),
}

# name -> (aliases, severity, impact, apt packages for the fix command)
L2_SPEC: dict[str, tuple[list[str], str, str, str]] = {
    "chrome": (["google-chrome", "google-chrome-stable", "chromium",
                "chromium-browser"], "required",
               "txt/md/docx/html 渲染为 PDF；缺失时排版失败（退出码 5）", "chromium"),
    "cups": (["lpstat", "lp", "lpoptions"], "optional",
             "本机 CUPS 队列发现与发送；缺失时 discover 结果为空", "cups-client"),
    "ghostscript": (["gs"], "optional",
                    "部分 PS/PDF 转换路径", "ghostscript"),
    "foo2zjs": (["foo2zjs-wrapper"], "optional",
                "HP LaserJet 1020 等 host-based 打印机的 ZJS 转换", "printer-driver-foo2zjs"),
    "network-discovery": (["ippfind", "avahi-browse"], "optional",
                          "网络打印机发现；缺失仅记入 warnings", "avahi-utils cups-browsed"),
    "pip": (["pip3"], "optional", "bootstrap 会用 venv 自带 pip，此项仅供参考", "python3-pip"),
}

BOOTSTRAP_CMD = f"python3 {HERE / 'ph.py'} bootstrap --yes"


def requirements() -> list[str]:
    """Package names from requirements.txt (comments/version specs stripped)."""
    names: list[str] = []
    for raw in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = re.split(r"[<>=!~\[]", line, maxsplit=1)[0].strip()
        if name and name not in names:
            names.append(name)
    return names


def data_dir_path() -> Path:
    """Resolve the data directory without creating it (registry.data_dir() mkdirs)."""
    raw = os.environ.get("PH_DATA_DIR")
    if raw:
        return Path(raw).expanduser()
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / registry.APP_NAME


def venv_python(data_dir: Path) -> Path:
    return data_dir / "venv" / "bin" / "python"


def site_packages(venv: Path) -> Path | None:
    """Locate an existing venv's site-packages without creating anything.

    Only accept a directory matching the running Python's X.Y, otherwise a
    binary extension built for another Python version could be imported.
    """
    expected = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for lib in ("lib", "lib64"):
        base = venv / lib
        if not base.is_dir():
            continue
        candidate = base / expected / "site-packages"
        if candidate.is_dir():
            return candidate
    return None


def _check_l1() -> list[dict]:
    out = []
    for package in requirements():
        import_name, severity, impact = L1_SPEC.get(
            package, (package.lower(), "optional", "运行期依赖"))
        try:
            found = importlib.util.find_spec(import_name) is not None
        except (ImportError, ValueError, AttributeError):
            found = False
        out.append({
            "name": package, "layer": "l1", "severity": severity,
            "status": "ok" if found else "missing", "impact": impact,
            "detail": f"import {import_name}",
        })
    return out


def _check_l2() -> list[dict]:
    out = []
    for name, (aliases, severity, impact, packages) in L2_SPEC.items():
        hit = next((alias for alias in aliases if shutil.which(alias)), None)
        out.append({
            "name": name, "layer": "l2", "severity": severity,
            "status": "ok" if hit else "missing", "impact": impact,
            "detail": hit or "/".join(aliases),
            "fix": f"sudo apt install {packages}",
        })
    return out


def _check_l3(data_dir: Path) -> list[dict]:
    # Walk up to the nearest existing ancestor: never mkdir, never write.
    probe = data_dir
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    writable = os.access(probe, os.W_OK)
    return [{
        "name": "data_dir", "layer": "l3", "severity": "required",
        "status": "ok" if writable else "missing",
        "impact": "注册表、偏好、作业目录与 venv 都放在这里；不可写则无法运行",
        "detail": f"{data_dir} (可写判定基于 {probe})",
        "fix": "chmod u+w <目录> 或设置 PH_DATA_DIR 指向可写目录",
    }]


def environment(data_dir: Path) -> dict:
    stdlib = Path(sysconfig.get_path("stdlib"))
    python = venv_python(data_dir)
    return {
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "externally_managed": (stdlib / "EXTERNALLY-MANAGED").exists(),
        "data_dir": str(data_dir),
        "venv_python": str(python),
        "venv_exists": python.exists(),
        "venv_site_packages": str(site_packages(data_dir / "venv") or ""),
    }


def run_doctor() -> dict:
    """Return the machine-readable self-check payload. Always read-only."""
    data_dir = data_dir_path()
    layers = {
        "l1": _check_l1(),
        "l2": _check_l2(),
        "l3": _check_l3(data_dir),
    }
    checks = [item for group in layers.values() for item in group]
    missing = [
        {k: v for k, v in item.items() if k != "fix"}
        for item in checks if item["status"] == "missing"
    ]
    fix_commands: list[str] = []
    if any(item["layer"] == "l1" and item["status"] == "missing"
           for item in checks):
        fix_commands.append(BOOTSTRAP_CMD)
    for item in checks:
        fix = item.get("fix") if item["status"] == "missing" else None
        if fix and fix not in fix_commands:
            fix_commands.append(fix)
    needs_user_action = [
        cmd for cmd in fix_commands if cmd.startswith("sudo ") or cmd.startswith("chmod ")
    ]
    return {
        "ok": not any(item["severity"] == "required" for item in missing),
        "layers": layers,
        "missing": missing,
        "fix_commands": fix_commands,
        "needs_bootstrap": any(item["layer"] == "l1" for item in missing),
        "needs_user_action": needs_user_action,
        "env": environment(data_dir),
    }


def format_human(payload: dict) -> str:
    lines = ["环境自检: " + ("通过" if payload["ok"] else "有缺失"),
             f"Python {payload['env']['python']} · 数据目录 {payload['env']['data_dir']}"]
    labels = {"l1": "L1 Python 包", "l2": "L2 系统组件", "l3": "L3 运行时数据"}
    for layer, label in labels.items():
        lines.append(f"\n[{label}]")
        for item in payload["layers"][layer]:
            mark = "OK " if item["status"] == "ok" else "缺失"
            lines.append(f"  {mark} {item['name']} ({item['severity']}) - {item['detail']}")
            if item["status"] == "missing":
                lines.append(f"       影响: {item['impact']}")
    if payload["fix_commands"]:
        lines.append("\n修复命令:")
        lines.extend(f"  {cmd}" for cmd in payload["fix_commands"])
        lines.append("  (sudo/chmod 命令需用户自行执行，技能不会提权)")
    return "\n".join(lines)
