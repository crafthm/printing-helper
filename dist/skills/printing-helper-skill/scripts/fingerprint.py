"""Deterministic device fingerprints and physical-device grouping.

Pure functions: no I/O apart from the optional PPD reader used for ordering.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import detect


def _clean(value: str | None) -> str | None:
    if not value:
        return None
    text = unquote(str(value)).strip()
    return text or None


def _split_path(path: str) -> list[str]:
    return [p for p in path.strip("/").split("/") if p]


def derive_fingerprint(uri: str | None = None, *, queue: str | None = None,
                       transport: str | None = None, host: str | None = None,
                       port: int | None = None, model: str | None = None,
                       identity: dict | None = None) -> dict:
    """Return ``{"fingerprint", "serial", "vendor", "model", "source"}``.

    Priority: serial (usb/hp URI or identity) -> IEEE1284 device_id ->
    host:port (socket/ipp) -> queue:<name> fallback.
    """
    info = identity or {}
    serial = vendor = mdl = None
    mdl = model or info.get("model")

    if uri:
        parts = urlsplit(uri.strip())
        scheme = parts.scheme.lower()
        if scheme == "hp":
            # hp:/usb/Model?serial=X —— hostname 会吞掉 /usb/…,手动切
            rest = uri.strip()[3:].lstrip("/")
            netloc, _, tail = rest.partition("/")
            parts = urlsplit(f"hp://{netloc}/{tail}")
        qs = parse_qs(parts.query)
        serial = _clean((qs.get("serial") or qs.get("SERN") or [None])[0])
        if serial and (";" in serial or "&" in serial):
            serial = serial.replace("&", ";")
        elif serial and serial.startswith(("SERN:", "SN:")):
            key, _, value = serial.partition(":")
            serial = _clean(value)
        if (qs.get("MFG") or qs.get("MDL")) and serial:
            extra = {k: _clean(v[0]) for k, v in qs.items() if k in {"MFG", "MDL"} and v}
            if "MFG" in extra:
                vendor = extra["MFG"]
            if "MDL" in extra:
                mdl = extra["MDL"]
            serial = f"SERN:{serial}"
        segs = _split_path(parts.path)
        if scheme == "usb":
            vendor = _clean(parts.netloc) or (_clean(segs[0]) if segs else None)
            mdl = mdl or _clean(segs[-1]) if segs else None
        elif scheme == "hp":
            netloc = parts.netloc.lower()
            if netloc == "usb":
                vendor = "HP"
                if len(segs) >= 3 and segs[0].lower() == "usb":
                    mdl = mdl or _clean(segs[1])
                    serial = serial or _clean(segs[-1])
                elif segs:
                    mdl = mdl or _clean(segs[-1])
            else:
                vendor = _clean(parts.netloc) or vendor
        elif scheme in {"socket", "ipp", "ipps", "lpd"}:
            host = host or parts.hostname
            if port is None:
                try:
                    port = parts.port
                except ValueError:
                    port = None
            if scheme == "socket":
                port = port or 9100

    serial = serial or _clean(info.get("serial"))
    device_id = info.get("device_id")
    if isinstance(device_id, str) and device_id:
        fields = {}
        for key in ("MFG", "MDL", "SERN"):
            match = re.search(rf"(?:^|;){key}:([^;&]+)", device_id)
            if match and key not in fields:
                fields[key] = match.group(1).strip()
        if serial and ";" in serial:
            embedded = {}
            for key in ("MFG", "MDL", "SERN"):
                found = re.search(rf"(?:^|;){key}:([^;&]+)", serial)
                if found:
                    embedded[key] = found.group(1).strip()
            serial = _clean(embedded.get("SERN")) or serial.split(";")[0]
            vendor = vendor or _clean(embedded.get("MFG"))
            mdl = mdl or _clean(embedded.get("MDL"))
        elif serial and ":" in serial and not fields.get("SERN"):
            key, _, value = serial.partition(":")
            if key in {"SERN", "SN"}:
                serial = _clean(value)
        serial = serial or _clean(fields.get("SERN"))
        vendor = vendor or _clean(fields.get("MFG"))
        mdl = mdl or _clean(fields.get("MDL"))
    vendor = vendor or _clean(info.get("vendor"))

    if serial:
        clean_vendor = (vendor or "").replace(" ", "")
        model_source = mdl or ""
        if clean_vendor and model_source.lower().startswith(clean_vendor.lower()):
            model_source = model_source[len(clean_vendor):]
        model_key = re.sub(r"[^0-9A-Za-z]+", "", model_source) or "unknown"
        vendor_key = re.sub(r"[^0-9A-Za-z]+", "", vendor or "") or "unknown"
        fp = f"usb:{vendor_key}:{model_key}:{serial.replace(':', '')}"
        return {"fingerprint": fp, "serial": serial, "vendor": vendor,
                "model": mdl, "source": "serial"}

    if host:
        if transport in {"cups", "cups-remote"} or (uri or "").startswith("usb:"):
            host = None
        else:
            fp = f"net:{host}:{port or 9100}"
            return {"fingerprint": fp, "serial": None, "vendor": vendor,
                    "model": mdl, "source": "host:port"}

    if queue:
        return {"fingerprint": f"queue:{queue}", "serial": None, "vendor": vendor,
                "model": mdl, "source": "queue"}
    return {"fingerprint": "", "serial": None, "vendor": vendor,
            "model": mdl, "source": "none"}


def device_id(fingerprint: str) -> str:
    digest = hashlib.sha1((fingerprint or "unknown").encode("utf-8")).hexdigest()[:8]
    if fingerprint.startswith("usb:") and ":" in fingerprint:
        serial = fingerprint.rsplit(":", 1)[1]
        short = re.sub(r"[^0-9a-z]", "", serial.lower())[:8]
        if short:
            return f"dev-{short}"
    return f"dev-{digest}"


_SERIES_HINTS = (
    ("laserjet1020", "HP LaserJet 1020"), ("laserjet1018", "HP LaserJet 1018"),
    ("laserjet1022", "HP LaserJet 1022"), ("laserjet1000", "HP LaserJet 1000"),
    ("laserjet1005", "HP LaserJet 1005"), ("laserjet1010", "HP LaserJet 1010"),
    ("laserjetp1005", "HP LaserJet P1005"), ("laserjetp1006", "HP LaserJet P1006"),
)


def _model_label(fp: str, fallback: str | None) -> str | None:
    if fallback:
        return fallback
    parts = fp.split(":")
    if len(parts) >= 3 and parts[0] == "usb":
        raw = parts[2].lower()
        for key, label in _SERIES_HINTS:
            if key in raw:
                return label
        match = re.match(r"([A-Za-z]+)(\d+.*)$", parts[2])
        if match:
            return f"{match.group(1)} {match.group(2)}"
        return parts[2] or None
    return None


def _short_names(fp: str) -> set[str]:
    """Distinctive tokens used to detect duplicate aliases for one device."""
    names = {fp.lower()}
    if fp.startswith("usb:"):
        names.add(fp.rsplit(":", 1)[-1].lower())
    return names


def group_physical_devices(local: list[dict] | None = None,
                           network: list[dict] | None = None,
                           registry_data: dict | None = None) -> list[dict]:
    """Group discovered queues/network entries into physical devices."""
    items: list[dict[str, Any]] = []
    for entry in local or []:
        items.append({**entry, "_kind": "local"})
    for entry in network or []:
        items.append({**entry, "_kind": "network"})

    grouped: dict[str, dict] = {}
    for kind, entry in ((i["_kind"], i) for i in items):
        uri = entry.get("uri")
        queue = entry.get("queue")
        fp_info = derive_fingerprint(uri, queue=queue if kind == "local" else None)
        fp = fp_info["fingerprint"]
        if kind == "network":
            fp = derive_fingerprint(uri)["fingerprint"]
        dev_id = device_id(fp)
        group = grouped.setdefault(dev_id, {
            "id": dev_id, "fingerprint": fp,
            "model": _model_label(fp, None),
            "serial": fp_info.get("serial"),
            "queues": [], "uris": [], "preferred_queue": None,
            "reason": "", "_candidates": [],
        })
        if group["fingerprint"] == "":
            group["fingerprint"] = fp
        group["uris"].append(uri)
        if queue:
            group["queues"].append(queue)
            ppd = detect.read_ppd(queue) if kind == "local" else None
            group["_candidates"].append((queue, entry, ppd))

    result: list[dict] = []
    for group in grouped.values():
        candidates = group.pop("_candidates")
        ranked = []
        for queue, entry, ppd in candidates:
            state = str(entry.get("state", "")).lower()
            blob = " ".join([ppd.get("NickName", ""), ppd.get("FoomaticRIPCommandLine", ""),
                             " ".join(ppd.get("filters", []))]).lower() if ppd else ""
            has_driver = 1 if ("foo2zjs" in blob or "capt" in blob
                               or "splix" in blob or "hplip" in blob
                               or "hpcups" in blob or "postscript" in blob) else 0
            has_driver = -1 if has_driver == 0 else has_driver
            idle = 1 if state.startswith("idle") else 0
            ranked.append((-has_driver, -idle, len(queue), queue))
        ranked.sort()
        if ranked:
            group["preferred_queue"] = ranked[0][3]
            top = ranked[0]
            reasons = []
            if top[0] == -1:
                reasons.append("PPD 含完整驱动链(foo2zjs 等)")
            if top[1] == -1:
                reasons.append("状态 idle")
            reasons.append("名称最短")
            group["reason"] = "同设备多队列,优先选" + "、".join(reasons)
        else:
            group["reason"] = "仅网络发现候选"
        if group["model"] is None and group["fingerprint"].startswith("net:"):
            group["model"] = group["fingerprint"].split(":")[1]
        if group["serial"] is None and group["fingerprint"].startswith("usb:"):
            group["serial"] = group["fingerprint"].rsplit(":", 1)[-1]
        result.append(group)
    return result
