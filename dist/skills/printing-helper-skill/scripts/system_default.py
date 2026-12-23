"""Read and write the CUPS system default queue (never escalates privileges)."""

from __future__ import annotations

import re
import subprocess

from errors import PrinterError


def _run(cmd: list[str], timeout: float = 8.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, check=False)
        return proc.returncode, proc.stdout, proc.stderr
    except FileNotFoundError:
        return 127, "", f"{cmd[0]} 未安装"
    except subprocess.TimeoutExpired:
        return 124, "", f"{cmd[0]} 超时"


def current_default() -> dict:
    """Return ``{"queue": str|None, "warnings": [...]}`` from lpstat/lpoptions."""
    warnings: list[str] = []
    code, out, err = _run(["lpstat", "-d"])
    if code == 127:
        return {"queue": None, "warnings": [f"无法读取 CUPS 系统默认: {err.strip()}"]}
    match = re.search(r"system default destination:\s*(\S+)", out)
    if match:
        return {"queue": match.group(1), "warnings": warnings}
    code, out, err = _run(["lpoptions", "-d"])
    if code == 0:
        for token in out.split():
            if "=" in token and not token.startswith("-"):
                return {"queue": token.split("=", 1)[1], "warnings": warnings}
    if code not in {0, 1} and code != 127:
        warnings.append(f"无法读取 CUPS 系统默认: {(err or out).strip()}")
    return {"queue": None, "warnings": warnings}


def set_system_default(queue: str) -> dict:
    """Run ``lpoptions -d <queue>``; on failure return the command to retry."""
    cmd = ["lpoptions", "-d", queue]
    code, out, err = _run(cmd)
    if code == 0:
        return {"ok": True, "queue": queue, "command": cmd}
    return {"ok": False, "queue": queue, "command": cmd,
            "error": (err or out).strip() or f"lpoptions 退出码 {code}",
            "warning": f"CUPS 系统默认同步失败: {(err or out).strip() or code};"
                       "未自动提权,请手动执行上面命令"}


def apply_default(printer: dict, *, trim: bool = False) -> dict:
    """Sync system default for a printer that has a CUPS queue.

    Returns ``{"ok": True}`` when nothing to do or synced; otherwise a failure
    dict with ``warning``.
    """
    queue = printer.get("queue")
    if printer.get("transport") in {"cups", "cups-remote"} and queue:
        return set_system_default(queue)
    return {"ok": False,
            "warning": "目标不是 CUPS 队列,无法设为系统默认;"
                       f"如需请先 lpadmin -p <name> -E -v {printer.get('uri') or 'socket://...'}"
                       " -m everywhere 注册队列"}
