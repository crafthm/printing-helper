"""Idempotent installation of L1 Python packages into a private venv.

The venv lives in the runtime data directory (``registry.data_dir()/venv``),
never inside the skill directory: marketplace installs land in a plugin cache
that may be read-only. A private venv also sidesteps PEP 668
(``EXTERNALLY-MANAGED``) on distribution-provided Pythons.

System binaries (L2: Chrome, CUPS, gs, foo2zjs) are intentionally never
installed here; ``doctor`` only reports the commands the user must run.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import doctor  # noqa: E402  (same directory; ph.py puts HERE on sys.path)
from errors import PhError  # noqa: E402

HERE = Path(__file__).resolve().parent
CONFIRM_COMMAND = f"python3 {HERE / 'ph.py'} bootstrap --yes"


def ensure_venv_in_path() -> bool:
    """Make a bootstrapped venv usable in this process without restarting.

    Inject only when the system Python is actually missing an L1 package and
    the venv's site-packages exists for this exact Python version.
    """
    venv = doctor.data_dir_path() / "venv"
    site = doctor.site_packages(venv)
    if site is None:
        return False
    if not any(item["status"] == "missing" for item in doctor._check_l1()):
        return False
    path = str(site)
    if path not in sys.path:
        sys.path.insert(0, path)
    return True


def plan() -> dict:
    """Read-only preview: what ``--yes`` would write."""
    report = doctor.run_doctor()
    packages = [item["name"] for item in report["missing"] if item["layer"] == "l1"]
    return {
        "would_write": {
            "venv": str(doctor.data_dir_path() / "venv"),
            "packages": packages,
            "requirements": str(doctor.REQUIREMENTS),
        },
        "missing": report["missing"],
        "fix_commands": report["fix_commands"],
        "env": report["env"],
        "confirm_command": CONFIRM_COMMAND,
    }


def _fail(message: str, **payload) -> PhError:
    return PhError(message, payload={"fix_commands": [
        f"python3 {HERE / 'ph.py'} doctor --json"], **payload})


def apply() -> dict:
    """Install requirements into the venv. Returns the result payload."""
    report = doctor.run_doctor()
    missing = [item["name"] for item in report["missing"] if item["layer"] == "l1"]
    venv = doctor.data_dir_path() / "venv"
    if not missing:
        return {"ok": True, "changed": False, "installed": [], "venv": str(venv),
                "message": "L1 依赖已齐全，无需安装"}
    python = venv / "bin" / "python"
    try:
        if not python.exists():
            proc = subprocess.run([sys.executable, "-m", "venv", str(venv)],
                                  capture_output=True, text=True)
            if proc.returncode != 0:
                raise _fail(f"创建 venv 失败（可能缺少 python3-venv/ensurepip）: "
                            f"{(proc.stderr or proc.stdout).strip()[-400:]}",
                            venv=str(venv))
        proc = subprocess.run(
            [str(python), "-m", "pip", "install", "--timeout", "15", "--retries", "1",
             "-r", str(doctor.REQUIREMENTS)],
            capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise _fail("安装依赖超时（可能无网络或镜像不可达）", venv=str(venv)) from exc
    except OSError as exc:
        raise _fail(f"无法执行安装命令: {exc}", venv=str(venv)) from exc
    if proc.returncode != 0:
        raise _fail(f"安装依赖失败（可能无网络或镜像不可达）: "
                    f"{(proc.stderr or proc.stdout).strip()[-600:]}",
                    venv=str(venv), packages=missing)
    ensure_venv_in_path()  # 同一进程内让后续 doctor 立刻看到新装的包
    after = doctor.run_doctor()
    still = [item["name"] for item in after["missing"] if item["layer"] == "l1"]
    if still:
        raise _fail(f"安装后仍缺依赖: {', '.join(still)}", venv=str(venv))
    return {"ok": True, "changed": True, "installed": missing,
            "venv": str(venv),
            "fix_commands": after["fix_commands"],
            "message": f"已安装 {len(missing)} 个依赖到 {venv}"}
