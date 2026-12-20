"""Printer discovery and capability probing (read-only).

Nothing here sends print data.  Network discovery only performs TCP connects,
``ippfind`` queries and mDNS browsing, which do not produce paper.
"""

from __future__ import annotations

import re
import socket
import subprocess
from typing import Any

import detect
import fingerprint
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


def local_cups() -> list[dict]:
    """List CUPS queues with their device URIs and states."""
    code, out, err = _run(["lpstat", "-v"])
    if code != 0:
        raise PrinterError(f"无法读取 CUPS 队列: {err.strip() or out.strip()}")

    devices: dict[str, str] = {}
    for line in out.splitlines():
        match = re.match(r"^device for (.+?):\s*(\S+)\s*$", line.strip())
        if match:
            devices[match.group(1)] = match.group(2)

    states: dict[str, str] = {}
    _, pout, _ = _run(["lpstat", "-p"])
    for line in pout.splitlines():
        match = re.match(r"^printer (\S+) is (.+)$", line.strip())
        if match:
            states[match.group(1)] = match.group(2).strip()

    return [
        {"queue": queue, "uri": uri, "state": states.get(queue, "unknown"),
         "transport": "cups"}
        for queue, uri in devices.items()
    ]


def probe_queue(queue: str) -> dict:
    """Read driver capabilities for a CUPS queue via lpoptions."""
    code, out, err = _run(["lpoptions", "-p", queue, "-l"])
    if code != 0:
        return {"ok": False, "error": (err or out).strip()}
    options: dict[str, list[str]] = {}
    for line in out.splitlines():
        if ":" not in line:
            continue
        left, right = line.split(":", 1)
        name = left.split("/")[0].strip()
        values = []
        for token in right.split():
            values.append(token.lstrip("*"))
        options[name] = values

    media = options.get("PageSize") or options.get("media") or []
    sides = options.get("Duplex") or options.get("sides") or []
    color_values = options.get("ColorModel") or options.get("print-color-mode") or []
    resolution = options.get("Resolution") or []
    duplex = any("two-sided" in value.lower() or value.lower() == "duplex"
                 for value in sides)
    if color_values:
        color = any(value.lower() not in {"gray", "monochrome", "black"}
                    for value in color_values)
    else:
        color = None
    return {
        "ok": True,
        "media": media,
        "duplex": duplex,
        "color": color,
        "resolution": resolution,
        "options": options,
    }


def probe_socket(host: str, port: int, timeout: float = 3.0) -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return {"ok": True, "reachable": True, "host": host, "port": port}
    except OSError as exc:
        return {"ok": False, "reachable": False, "host": host, "port": port,
                "error": f"{type(exc).__name__}: {exc}"}
    finally:
        sock.close()


def discover_network(timeout: float = 5.0) -> list[dict]:
    """Best-effort mDNS / ippfind discovery; returns candidate URIs only."""
    found: dict[str, dict] = {}

    code, out, _ = _run(["ippfind", "-T", str(int(timeout))], timeout=timeout + 3)
    if code == 0:
        for line in out.splitlines():
            uri = line.strip()
            if uri.startswith(("ipp://", "ipps://")):
                found.setdefault(uri, {"uri": uri, "name": None, "source": "ippfind"})

    code, out, _ = _run(["avahi-browse", "-rt", "_ipp._tcp"], timeout=timeout + 3)
    if code == 0:
        for line in out.splitlines():
            if not line.startswith("="):
                continue
            fields = line.split(";")
            if len(fields) < 9:
                continue
            try:
                name, host, address, port = fields[3], fields[6], fields[7], fields[8]
            except IndexError:
                continue
            if not re.match(r"^\d+\.\d+\.\d+\.\d+$", address):
                continue
            uri = f"ipp://{address}:{port or 631}/ipp/print"
            found.setdefault(uri, {"uri": uri, "name": name, "source": "avahi",
                                   "host": host})

    return list(found.values())


def _suggest_for_local(queue: str, uri: str, state: str) -> dict:
    """Suggest ``printer add`` args and native stream for one CUPS queue."""
    import registry

    ppd = detect.read_ppd(queue)
    stream = None
    evidence = ""
    confidence = 0.5
    if ppd:
        stream, generator = detect.stream_from_ppd(ppd)
        evidence = f"PPD {ppd.get('NickName') or ppd.get('ModelName') or queue}"
        if generator:
            evidence += f" / {generator}"
        confidence = 0.99 if stream != "cups" else 0.8
    queue_model = (ppd or {}).get("NickName") or queue.replace("_", " ")
    if not stream or stream == "cups":
        candidates = detect.model_candidates(queue_model)
        if candidates:
            stream = candidates[0]["stream"]
            evidence = (evidence + "; " if evidence else "") + \
                f"型号知识库: {candidates[0]['reason']}"
            confidence = max(confidence, float(candidates[0]["confidence"]))
    if not stream:
        stream = "cups"
        evidence = evidence or "无 PPD/型号证据,按 CUPS 队列流处理"
    fp_info = fingerprint.derive_fingerprint(uri, queue=queue)
    dev = fingerprint.device_id(fp_info["fingerprint"])
    slot = registry.make_slot("cups", None, None, queue, [])
    aliases = []
    model = fingerprint._model_label(fp_info["fingerprint"], None)
    if model:
        compact = model.replace(" ", "")
        if compact not in {queue, slot}:
            aliases.append(compact)
    return {
        "slot": slot,
        "args": ["--queue", queue, *sum((["--alias", a] for a in aliases), [])],
        "raw_format": stream,
        "evidence": evidence,
        "confidence": round(confidence, 2),
        "_fingerprint": fp_info["fingerprint"],
        "_physical_device": dev,
    }


def _registry_index(registry_data: dict | None) -> dict[tuple[str, str], str]:
    """Map fingerprint/queue/uri of registered printers to their slot."""
    index: dict[tuple[str, str], str] = {}
    for slot, printer in (registry_data or {}).get("printers", {}).items():
        fp = printer.get("fingerprint") or fingerprint.derive_fingerprint(
            uri=printer.get("uri"), queue=printer.get("queue"),
            transport=printer.get("transport"), host=printer.get("host"),
            port=printer.get("port"), model=printer.get("model"))["fingerprint"]
        if fp:
            index.setdefault(("fp", fp), slot)
        if printer.get("queue"):
            index.setdefault(("q", printer["queue"]), slot)
        if printer.get("uri"):
            index.setdefault(("u", str(printer["uri"]).strip().lower()), slot)
    return index


def _lookup_registered(index: dict[tuple[str, str], str], fp: str, queue: str | None,
                       uri: str | None) -> str | None:
    if fp and ("fp", fp) in index:
        return index[("fp", fp)]
    if queue and ("q", queue) in index:
        return index[("q", queue)]
    if uri and ("u", uri.strip().lower()) in index:
        return index[("u", uri.strip().lower())]
    return None


def _find_registered_by_fp(index: dict[tuple[str, str], str], fp: str) -> str | None:
    return index.get(("fp", fp))


def discover(timeout: float = 5.0, *, network: bool = True,
             registry_data: dict | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"local": [], "network": [], "warnings": [],
                              "physical_devices": []}
    try:
        result["local"] = local_cups()
    except PrinterError as exc:
        result["warnings"].append(str(exc))
    if network:
        try:
            result["network"] = discover_network(timeout=timeout)
        except Exception as exc:  # discovery must never break the CLI
            result["warnings"].append(f"网络发现失败: {exc}")

    index = _registry_index(registry_data)
    for item in result["local"]:
        suggestion = _suggest_for_local(item["queue"], item.get("uri") or "",
                                        item.get("state") or "")
        fp = suggestion.pop("_fingerprint")
        dev = suggestion.pop("_physical_device")
        registered_as = _find_registered_by_fp(index, fp)
        if not registered_as:
            registered_as = index.get(("u", str(item.get("uri") or "").strip().lower()))
        item["fingerprint"] = fp
        item["physical_device"] = dev
        item["status"] = "registered" if registered_as else "new"
        item["registered_as"] = registered_as
        item["suggested_add"] = suggestion
    result["physical_devices"] = fingerprint.group_physical_devices(
        result["local"], result["network"], registry_data)
    return result