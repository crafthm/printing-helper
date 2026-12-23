#!/usr/bin/env python3
"""printing-helper-skill CLI.

Deterministic work lives here; the LLM only decides *what* the user wants.
All commands support ``--json`` for stable machine-readable output.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bootstrap  # noqa: E402  (系统 Python 缺 L1 时注入数据目录 venv 的 site-packages)
bootstrap.ensure_venv_in_path()  # 必须早于 compose 的顶层 import fitz/PIL

IMPORT_ERROR = None
try:
    import compose  # noqa: E402
except ImportError as _exc:  # 缺 L1 依赖时仍允许 doctor / bootstrap / version 运行
    compose = None
    IMPORT_ERROR = str(_exc)

import detect  # noqa: E402
import discover  # noqa: E402
import doctor  # noqa: E402
import fingerprint  # noqa: E402
import jobs  # noqa: E402
import registry  # noqa: E402
import system_default  # noqa: E402
import transport  # noqa: E402
from converters import MM_TO_PT, parse_margins, parse_paper  # noqa: E402
from errors import (InputError, NeedsConfirmation, PhError, PrinterError,  # noqa: E402
                    UsageError)

JSON_MODE = False
VERSION = "1.2.0"


# ---------------------------------------------------------------- formatting

def _describe_target(printer: dict) -> str:
    transport_name = printer.get("transport")
    if transport_name == "socket":
        return f"{printer.get('host')}:{printer.get('port') or 9100}"
    if transport_name in {"cups", "cups-remote"}:
        prefix = "cups"
        if transport_name == "cups-remote":
            prefix = f"cups@{printer.get('host')}:{printer.get('port') or 631}"
        return f"{prefix}:{printer.get('queue')}"
    return printer.get("uri") or transport_name or "?"


def _human_printer_list(payload: dict) -> str:
    rows = []
    for item in payload.get("printers", []):
        mark = "*" if item["slot"] == payload.get("default") else " "
        aliases = " / ".join(item.get("aliases", [])[:4])
        rows.append(f"{mark} {item['slot']:<24} {item.get('transport',''):<12} "
                    f"{_describe_target(item):<28} {item.get('paper','')}  {aliases}")
    if not rows:
        return "尚未登记打印机。用 `ph.py printer discover` 或 `printer add` 添加。"
    header = "  SLOT                     TRANSPORT    TARGET                       PAPER  ALIASES"
    return header + "\n" + "\n".join(rows)


def _human_resolve(payload: dict) -> str:
    if payload.get("chosen"):
        item = payload["matches"][0]
        return (f"选定: {item['slot']} ({item.get('transport')} "
                f"{_describe_target(item)}) — {payload.get('reason')}")
    if payload.get("matches"):
        names = ", ".join(item["slot"] for item in payload["matches"])
        return f"不唯一: {names} — 请向用户确认具体打印机"
    return "未找到匹配的打印机"


def _human_spec(spec: dict, *, show_next: bool = True) -> str:
    printer = spec["printer"]
    margin = spec["margin"]
    pt = margin["pt"]
    units = [round(value / MM_TO_PT, 1) for value in
             (pt["top"], pt["right"], pt["bottom"], pt["left"])]
    margin_text = (f"{margin['mode']}({units[0]}/{units[1]}/{units[2]}/{units[3]}mm)"
                   if margin["mode"] == "custom" else
                   f"{margin['mode']}({units[0]}mm)")
    lines = [
        f"打印机: {printer.get('slot')}  [{printer.get('transport')} "
        f"{_describe_target(printer)}]",
        f"纸张: {spec['paper']['name']} · 边距: {margin_text} · "
        f"方向: {spec['orientation']} · 份数: {spec['copies']}",
        "内容:",
    ]
    for item in spec["outputs"]:
        if item["kind"] == "image":
            name = item["input"][0] if item["count"] == 1 else f"{item['count']} 张图片"
            lines.append(f"  - {name}: 图片 {item['layout']} {item.get('grid','')}, "
                         f"{item['pages']} 页")
        else:
            lines.append(f"  - {Path(item['input']).name}: {item['kind']}, "
                         f"{item['pages']} 页 ({item['method']})")
    lines.append(f"合计: {spec['estimated_pages']} 页")
    if spec.get("fidelity") == "reduced":
        lines.append("保真度: docx 经 Mammoth 渲染,版式可能简化")
    for warning in spec.get("warnings", []):
        lines.append(f"注意: {warning}")
    lines.append(f"PDF: {spec['pdf_path']}")
    lines.append(f"预览: {spec['preview_png']}")
    if show_next:
        lines.append(f"确认后发送: ph.py send --job {spec['job_id']} --yes")
    return "\n".join(lines)


def _human_send(result: dict) -> str:
    if result.get("dry_run"):
        return (f"[dry-run] 未发送。目标 {result.get('target') or result.get('queue')} "
                f"· 格式 {result.get('format', 'pdf')} · {result.get('bytes', '?')} 字节")
    lines = [f"已发送: {result.get('job_status', 'submitted')}"]
    if result.get("job_id"):
        lines.append(f"作业号: {result['job_id']}")
    if result.get("target"):
        lines.append(f"目标: {result['target']} · 格式 {result.get('format')} · "
                     f"{result.get('bytes')} 字节 × {result.get('copies', 1)} 份")
    if result.get("note"):
        lines.append(result["note"])
    for warning in result.get("warnings", []):
        lines.append(f"注意: {warning}")
    return "\n".join(lines)


def _human_discover(payload: dict) -> str:
    lines = []
    devices = payload.get("physical_devices") or []
    local = payload.get("local") or []
    if devices:
        lines.append(f"物理设备 {len(devices)} 台(来自 {len(local)} 个本机队列):")
        for dev in devices:
            names = ", ".join(dev.get("queues") or dev.get("uris") or []) or "-"
            lines.append(f"  - {dev.get('id')} {dev.get('model') or dev.get('fingerprint')}"
                         f" [{names}] 首选队列={dev.get('preferred_queue')}")
    elif local:
        lines.append("本机 CUPS 队列:")
        for item in local:
            lines.append(f"  - {item['queue']}: {item['uri']} ({item.get('state')})")
    network = payload.get("network") or []
    if network:
        lines.append("网络候选(需确认后添加):")
        for item in network:
            lines.append(f"  - {item.get('name') or ''} {item['uri']}".rstrip())
    if not local and not network:
        lines.append("未发现打印机。可用 `printer add --uri socket://host:9100` 手动添加。")
    elif payload.get("show_status"):
        lines.append("登记状态:")
        for item in local:
            mark = (f"已登记为 {item.get('registered_as')}" if item.get("status") == "registered"
                    else "未登记")
            rec = (item.get("suggested_add") or {}).get("raw_format")
            lines.append(f"  - {item['queue']}: {mark} · 推荐流={rec}")
    for warning in payload.get("warnings", []):
        lines.append(f"注意: {warning}")
    return "\n".join(lines)


# --------------------------------------------------------------- resolution

def _load_context():
    return registry.load_printers(), registry.load_prefs()


def _resolve_printer(reference: str | None):
    data, prefs = _load_context()
    slot, printer = registry.get_printer(data, reference)
    return data, prefs, slot, printer


def _resolve_options(args, printer: dict, prefs: dict) -> dict:
    paper_name = args.paper or printer.get("paper") or prefs.get("paper") or "A4"
    paper = parse_paper(paper_name)
    margin_value = args.margin or prefs.get("margin") or "normal"
    margins, margin_mode = parse_margins(margin_value)
    images = args.images or prefs.get("image_layout") or "one-per-page"
    copies = args.copies if args.copies is not None else int(prefs.get("copies", 1))
    if copies < 1:
        raise UsageError("--copies 必须 >= 1")
    raw_format = args.raw_format or printer.get("raw_format") or "pdf"
    pjl = args.pjl if getattr(args, "pjl", None) is not None else printer.get("pjl", False)
    return {
        "paper_name": paper_name,
        "paper": paper,
        "margins": margins,
        "margin_mode": margin_mode,
        "orient": args.orient or "auto",
        "images": images,
        "grid": getattr(args, "grid", "auto"),
        "gap_mm": getattr(args, "gap", 5.0),
        "fill": bool(getattr(args, "fill", False)),
        "caption": bool(getattr(args, "caption", False)),
        "copies": int(copies),
        "duplex": bool(getattr(args, "duplex", False) or prefs.get("duplex", False)),
        "quality": getattr(args, "quality", "normal") or "normal",
        "page_numbers": bool(getattr(args, "page_numbers", False)),
        "bookmarks": not bool(getattr(args, "no_bookmarks", False)),
        "title": getattr(args, "title", None),
        "raw_format": raw_format,
        "pjl": bool(pjl),
    }


def _build_spec(args) -> tuple[dict, str, dict, dict, dict]:
    data, prefs, slot, printer = _resolve_printer(args.printer)
    options = _resolve_options(args, printer, prefs)
    options["printer_slot"] = slot
    spec = compose.build_job(args.inputs, options=options, printer=printer)
    if options["images"] == "one-per-page" and args.grid not in (None, "auto"):
        spec["warnings"].append("--images one-per-page 时 --grid 不生效")
    return data, slot, printer, options, spec


def _confirmation_payload(spec: dict) -> dict:
    return {
        "job_id": spec["job_id"],
        "summary": {
            "printer": spec["printer"]["slot"],
            "paper": spec["paper"]["name"],
            "margin": spec["margin"]["mode"],
            "pages": spec["estimated_pages"],
            "copies": spec["copies"],
            "fidelity": spec.get("fidelity"),
            "warnings": spec.get("warnings", []),
        },
        "pdf_path": spec["pdf_path"],
        "preview_png": spec.get("preview_png"),
        "next": f"ph.py send --job {spec['job_id']} --yes",
    }


def _audit_failure(exc: PhError, *, action: str, job_id: str | None, slot: str,
                   printer: dict, pages, copies: int, inputs=None) -> None:
    """Record failed sends so the audit log reflects reality, not just successes."""
    jobs.audit({
        "action": action, "job_id": job_id, "printer": slot,
        "transport": printer.get("transport"), "target": _describe_target(printer),
        "inputs": inputs, "pages": pages, "copies": copies,
        "result": f"error: {exc.message}", "warnings": [],
    })


def _stream_name(printer: dict, result: dict | None = None,
                 raw_format: str | None = None) -> str:
    if result and result.get("format"):
        return str(result["format"])
    if printer.get("transport") in {"cups", "cups-remote"}:
        return printer.get("preferred_stream") or "cups"
    return (raw_format or printer.get("preferred_stream")
            or printer.get("raw_format") or "pdf")


# ----------------------------------------------------------------- commands

def cmd_printer_list(args) -> tuple[dict, str]:
    data = registry.load_printers()
    items = []
    for slot, printer in data["printers"].items():
        item = dict(printer)
        item["slot"] = slot
        item["default"] = slot == data.get("default")
        items.append(item)
    payload = {"ok": True, "default": data.get("default"), "printers": items,
               "data_dir": str(registry.data_dir())}
    return payload, _human_printer_list(payload)


def cmd_printer_resolve(args) -> tuple[dict, str]:
    data = registry.load_printers()
    payload = registry.resolve(data, args.query)
    payload["ok"] = True
    return payload, _human_resolve(payload)


def _dry_run_payload(action: str, would_write: dict, *, scope: str | None,
                     current: dict, confirm_command: str,
                     warnings: list[str] | None = None, **extra) -> tuple[dict, str]:
    payload = {"ok": True, "dry_run": True, "action": action,
               "would_write": would_write, "scope": scope, "current": current,
               "warnings": list(warnings or []), "confirm_command": confirm_command,
               **extra}
    lines = [f"[dry-run] {action} 预演,未写入任何变更:"]
    lines.append("将写入: " + json.dumps(would_write, ensure_ascii=False))
    lines.append(f"确认后执行: {confirm_command}")
    for warning in payload["warnings"]:
        lines.append(f"注意: {warning}")
    return payload, "\n".join(lines)


def _diff_fields(before: dict, after: dict, keys: list[str]) -> dict:
    changes = {}
    for key in keys:
        if before.get(key) != after.get(key):
            changes[key] = {"before": before.get(key), "after": after.get(key)}
    return changes


def _audit_setup(action: str, slot: str, printer: dict, *, before: dict,
                 after: dict, scope: str | None = None,
                 warnings: list[str] | None = None, extra: dict | None = None) -> None:
    jobs.audit({
        "action": action, "printer": slot,
        "transport": printer.get("transport"), "target": _describe_target(printer),
        "before": before, "after": after, "scope": scope,
        "dry_run": False, "warnings": list(warnings or []), **(extra or {}),
    })


def cmd_printer_add(args) -> tuple[dict, str]:
    data = registry.load_printers()
    aliases = list(args.alias or [])
    uri = args.uri
    queue = args.queue
    host = args.host
    port = args.port
    transport_name = args.transport
    model = args.model
    raw_format_arg = args.raw_format
    discovery_candidate: dict | None = None

    if args.from_discovery:
        found = discover.discover(timeout=getattr(args, "timeout", 5.0), network=True,
                                  registry_data=data)
        candidates = []
        for item in found.get("local") or []:
            if args.from_discovery in {item.get("fingerprint"),
                                       item.get("physical_device"), item["queue"]}:
                candidates.append(item)
        if not candidates:
            raise PrinterError(
                f"发现结果中没有匹配 {args.from_discovery} 的候选",
                payload={"available": [
                    {"queue": item["queue"], "fingerprint": item.get("fingerprint")}
                    for item in found.get("local") or []]})
        discovery_candidate = candidates[0]
        uri = uri or discovery_candidate.get("uri")
        queue = queue or discovery_candidate["queue"]
        transport_name = transport_name or "cups"
        model = model or (discovery_candidate.get("suggested_add") or {}).get("slot")
        if not raw_format_arg:
            raw_format_arg = (discovery_candidate.get("suggested_add") or {}).get("raw_format")

    parsed = registry.parse_uri(uri) if uri else {}
    transport_name = transport_name or parsed.get("transport")
    queue = queue or parsed.get("queue")
    host = host or parsed.get("host")
    port = port or parsed.get("port")

    if not transport_name:
        transport_name = "cups" if queue else ("socket" if host else None)
    if not transport_name:
        raise UsageError("需要提供 --queue(本机 CUPS)或 --uri/--host(网络打印机)")

    if transport_name == "socket":
        if not host:
            raise UsageError("socket 打印机需要 --host 或 socket:// URI")
        port = int(port or 9100)
        caps = {"media": [args.paper or "A4"], "duplex": False, "color": None}
        probe = discover.probe_socket(host, port)
    elif transport_name in {"cups", "cups-remote"}:
        if not queue:
            raise UsageError("CUPS 打印机需要 --queue")
        if transport_name == "cups-remote" and not host:
            raise UsageError("远端 CUPS 需要 host")
        probe = discover.probe_queue(queue) if transport_name == "cups" else {"ok": True}
        caps = {
            "media": probe.get("media", [args.paper or "A4"]),
            "duplex": bool(probe.get("duplex")),
            "color": probe.get("color"),
            "resolution": probe.get("resolution", []),
            "options": probe.get("options", {}),
        }
    elif transport_name == "ipp":
        raise UsageError("直连 IPP 暂未实现。请用 CUPS 注册: "
                         f"lpadmin -p <name> -E -v {uri} -m everywhere")
    elif transport_name == "lpd":
        raise UsageError("LPD 直发暂未实现。请用 CUPS 注册后 --queue 添加。")
    else:
        raise UsageError(f"未知 transport: {transport_name}")

    raw_format_value = raw_format_arg
    if not raw_format_value:
        if transport_name in {"cups", "cups-remote"}:
            ppd = detect.read_ppd(queue) if transport_name == "cups" else None
            raw_format_value = (detect.stream_from_ppd(ppd)[0]
                                if ppd else "cups")
        else:
            matches = detect.model_candidates(model or "")
            raw_format_value = matches[0]["stream"] if matches else "pdf"

    snapshot = {slot: dict(p) for slot, p in data["printers"].items()}
    before_default = data.get("default")
    slot, printer, auto_default = registry.add_printer(
        data, aliases=aliases, transport=transport_name, host=host, port=port,
        queue=queue, uri=uri, slot=args.slot, model=model,
        location=args.location, paper=args.paper,
        raw_format=raw_format_value, pjl=args.pjl,
        capabilities=caps, notes=args.notes, make_default=args.default,
        no_default=args.no_default, persist=not args.dry_run)
    before = snapshot.get(slot, {})
    diff = _diff_fields(before, printer, ["aliases", "transport", "host", "port", "queue",
                                          "uri", "model", "raw_format", "paper"])
    if before_default != data.get("default"):
        diff["default"] = {"before": before_default, "after": data.get("default")}

    if args.dry_run:
        argv = ["python3", "$PH", "printer", "add"]
        if args.from_discovery:
            argv += ["--from-discovery", args.from_discovery]
        for alias in aliases:
            argv += ["--alias", alias]
        if uri:
            argv += ["--uri", uri]
        if queue and not uri:
            argv += ["--queue", queue]
        if args.slot:
            argv += ["--slot", args.slot]
        if args.paper:
            argv += ["--paper", args.paper]
        if args.default:
            argv.append("--default")
        if args.no_default:
            argv.append("--no-default")
        argv.append("--json")
        payload, human = _dry_run_payload(
            "setup", {"printers.json": {slot: {k: v["after"] for k, v in diff.items()}}},
            scope=None,
            current={"default": before_default, "exists": bool(before)},
            confirm_command=" ".join(argv), slot=slot, changed=diff,
            new_entry=not before, auto_default_if_executed=auto_default)
        return payload, human

    payload = {"ok": True, "slot": slot, "printer": printer, "probe": probe,
               "auto_default": auto_default, "changed": diff}
    _audit_setup("setup", slot, printer,
                 before={k: before.get(k) for k in diff},
                 after={k: v["after"] for k, v in diff.items()},
                 extra={"created": not bool(before), "auto_default": auto_default})
    human = (f"已{'添加' if bool(probe.get('ok')) else '登记'}: {slot} "
             f"[{transport_name} {_describe_target(printer)}]\n"
             f"别名: {' / '.join(printer['aliases'])}")
    if not probe.get("ok"):
        human += f"\n注意: 连通性探测未通过: {probe.get('error') or probe.get('state')}"
    if args.default:
        if (args.default_scope or registry.load_prefs().get("default_scope")) == "registry":
            human += "\n已设为默认打印机(仅工具默认)。"
        else:
            sync = system_default.apply_default(printer, trim=True)
            if sync.get("ok"):
                human += "\n已设为默认打印机(工具默认 + CUPS 系统默认)。"
            else:
                payload["consistent"] = False
                payload["warnings"] = [sync.get("warning") or sync.get("error") or "系统默认同步失败"]
                human += "\n注意: 已设为工具默认,但 CUPS 系统默认未同步: " + payload["warnings"][0]
    elif auto_default:
        human += "\n(首台打印机,已自动设为默认;用 --no-default 可避免)"
    if discovery_candidate and (discovery_candidate.get("suggested_add") or {}).get("evidence"):
        human += "\n推荐流依据: " + discovery_candidate["suggested_add"]["evidence"]
    return payload, human


def cmd_printer_default(args) -> tuple[dict, str]:
    if bool(args.show) == bool(args.reference):
        raise UsageError("请提供 <reference> 或 --show(二选一)")
    data = registry.load_printers()
    sys_info = system_default.current_default()
    if args.show:
        registry_default = data.get("default")
        registry_queue = None
        if registry_default and registry_default in data["printers"]:
            registry_queue = data["printers"][registry_default].get("queue")
        system_default_name = sys_info.get("queue")
        warnings = list(sys_info.get("warnings") or [])
        if registry_default and not registry_queue and system_default_name is not None:
            warnings.append("注册表默认条目无 CUPS 队列,仅比较注册表侧")
            consistent = None
        else:
            consistent = (registry_queue or None) == (system_default_name or None)
        recommendation = None
        if consistent is False:
            if system_default_name and registry_queue and registry_queue != system_default_name:
                recommendation = (f"可将注册表默认对齐到系统默认: "
                                  f"ph.py printer default {system_default_name} --scope registry")
            elif not registry_queue and system_default_name:
                for s_slot, p_printer in data["printers"].items():
                    if p_printer.get("queue") == system_default_name:
                        recommendation = (f"可将注册表默认对齐到系统默认: "
                                          f"ph.py printer default {s_slot} --scope registry")
                        break
            if recommendation is None:
                recommendation = "两侧默认不一致;可用 printer default <slot> --scope both 统一"
        payload = {"ok": True, "registry_default": registry_default,
                   "system_default": system_default_name, "consistent": consistent,
                   "recommendation": recommendation, "warnings": warnings}
        target = registry_queue or registry_default
        if consistent:
            human = f"默认一致: 注册表={registry_default} 系统={system_default_name}"
        else:
            human = (f"默认不一致: 注册表={registry_default} (队列 {registry_queue or '-'}) "
                     f"系统={system_default_name}")
            if recommendation:
                human += f"\n建议: {recommendation}"
        for warning in warnings:
            human += f"\n注意: {warning}"
        return payload, human

    default_scope = getattr(args, "default_scope", None)
    if default_scope is None and callable(getattr(args, "command", None)) is None:
        prefs = registry.load_prefs()
        default_scope = prefs.get("default_scope")
    scope = args.scope or ("both" if default_scope == "both" else "registry")
    slot, printer = registry.get_printer(data, args.reference)
    queue = printer.get("queue")
    registry_default = data.get("default")
    current = {"registry_default": registry_default, "system_default": sys_info.get("queue")}
    warnings: list[str] = []
    effective_scope = scope
    if scope in {"system", "both"}:
        if printer.get("transport") not in {"cups", "cups-remote"} and not queue:
            effective_scope = "registry"
            warnings.append("目标无 CUPS 队列,无法设为系统默认,已降级为 registry;"
                            f"可先执行 lpadmin -p <name> -E -v {printer.get('uri') or 'socket://...'}"
                            " -m everywhere 注册队列")
        elif not queue:
            effective_scope = "registry"
            warnings.append("目标缺少队列字段,已降级为 registry")
    want_registry = effective_scope in {"registry", "both"}
    want_system = effective_scope in {"system", "both"}

    if args.dry_run:
        would_write: dict = {}
        if want_registry:
            would_write["printers.json"] = {"default": slot,
                                            "default_scope": effective_scope}
        if want_system and queue:
            would_write["cups_system_default"] = {
                "queue": queue, "command": ["lpoptions", "-d", queue]}
        confirm = f"python3 $PH printer default {slot} --scope {scope} --json"
        return _dry_run_payload("default", would_write, scope=effective_scope,
                                current=current, confirm_command=confirm,
                                warnings=warnings, slot=slot)

    if want_registry:
        registry.set_default(data, args.reference, scope=effective_scope)
    sync = {"ok": True}
    if want_system and queue:
        sync = system_default.set_system_default(queue)
    consistent = True
    if not sync.get("ok"):
        consistent = False
        warnings.append(sync.get("warning") or sync.get("error") or "系统默认同步失败")
        if sync.get("command"):
            warnings.append("重试命令: " + " ".join(sync["command"]))
    payload = {"ok": True, "default": slot, "printer": printer, "scope": effective_scope,
               "current": current, "consistent": consistent, "warnings": warnings}
    if args.scope:
        prefs = registry.load_prefs()
        if prefs.get("default_scope") != effective_scope:
            prefs["default_scope"] = effective_scope
            registry.save_prefs(prefs)
    _audit_setup("default", slot, printer,
                 before={"default": registry_default,
                         "system_default": current["system_default"]},
                 after={"default": slot if want_registry else registry_default,
                        "system_default": queue if (want_system and queue and sync.get("ok"))
                        else current["system_default"]},
                 scope=effective_scope, warnings=warnings)
    human = f"默认打印机: {slot}(scope={effective_scope})"
    for warning in warnings:
        human += f"\n注意: {warning}"
    return payload, human


def cmd_printer_alias(args) -> tuple[dict, str]:
    data = registry.load_printers()
    slot, printer = registry.get_printer(data, args.reference)
    before_aliases = list(printer.get("aliases") or [])
    add = list(args.add or [])
    remove = list(args.remove or [])
    if not add and not remove:
        raise UsageError("需要 --add 或 --remove")
    warnings = [f"别名不存在,无需删除: {alias}" for alias in remove
                if registry._norm(alias) not in {registry._norm(a) for a in before_aliases}]
    _, updated = registry.change_aliases(data, args.reference, add=add, remove=remove,
                                         persist=not args.dry_run)
    if args.dry_run:
        argv = ["python3", "$PH", "printer", "alias", args.reference]
        for alias in add:
            argv += ["--add", alias]
        for alias in remove:
            argv += ["--remove", alias]
        argv.append("--json")
        return _dry_run_payload(
            "alias", {"printers.json": {slot: {"aliases": updated["aliases"]}}},
            scope=None, current={"aliases": before_aliases},
            confirm_command=" ".join(argv), slot=slot, warnings=warnings,
            changed={"aliases": {"before": before_aliases, "after": updated["aliases"]}})
    _audit_setup("alias", slot, updated, before={"aliases": before_aliases},
                 after={"aliases": updated["aliases"]})
    payload = {"ok": True, "slot": slot, "aliases": updated["aliases"],
               "before": before_aliases, "warnings": warnings}
    text = f"{slot} 别名: {' / '.join(updated['aliases'])}"
    for warning in warnings:
        text += f"\n提示: {warning}"
    return payload, text


def cmd_printer_search(args) -> tuple[dict, str]:
    data = registry.load_printers()
    local_only = args.local or args.transport == "cups"
    found = discover.discover(timeout=args.timeout,
                              network=not (args.local or args.no_network),
                              registry_data=data)
    transports = [t.strip() for t in (args.transport or "").split(",") if t.strip()]
    statuses = [s.strip() for s in (args.status or "").split(",") if s.strip()]
    streams = [s.strip() for s in (args.stream or "").split(",") if s.strip()]
    query = (args.query or "").strip()
    nq = registry._norm(query)

    def matches_query(*values: str | None) -> bool:
        if not nq:
            return True
        for value in values:
            if isinstance(value, str) and value.strip():
                norm = registry._norm(value)
                if nq in norm or norm in nq and len(norm) >= 2:
                    return True
        return False

    matches: list[dict] = []
    registered_fps = set()
    for item in found.get("local") or []:
        suggest = item.get("suggested_add") or {}
        for slot, printer in data.get("printers", {}).items():
            if printer.get("fingerprint") == item.get("fingerprint"):
                registered_fps.add(slot)
        if not matches_query(item["queue"], item.get("fingerprint"), item.get("name"),
                             suggest.get("slot")):
            continue
        if transports and "cups" not in transports:
            continue
        if statuses and item.get("status") not in statuses:
            continue
        if streams and suggest.get("raw_format") not in streams:
            continue
        matches.append({
            "fingerprint": item.get("fingerprint"), "name": suggest.get("slot") or item["queue"],
            "transport": "cups", "queue": item["queue"],
            "status": item.get("status"), "reachable": True,
            "preferred_stream": suggest.get("raw_format"),
            "registered_as": item.get("registered_as"),
            "physical_device": item.get("physical_device"),
            "suggested_add": suggest,
        })
    for item in found.get("network") or []:
        fp = fingerprint.derive_fingerprint(item.get("uri"))["fingerprint"]
        if not matches_query(item.get("name"), item.get("uri"), fp):
            continue
        if transports and "ipp" not in transports and "socket" not in transports:
            continue
        if statuses and "new" not in statuses:
            continue
        matches.append({
            "fingerprint": fp, "name": item.get("name") or item.get("uri"),
            "transport": "ipp" if str(item.get("uri", "")).startswith("ipp") else "socket",
            "queue": None, "status": "new", "reachable": None,
            "preferred_stream": "pdf", "registered_as": None,
            "physical_device": fingerprint.device_id(fp),
            "suggested_add": {"args": ["--uri", item.get("uri")], "raw_format": "pdf"},
        })

    stale: list[dict] = []
    seen_fps = {item.get("fingerprint") for item in found.get("local") or []}
    seen_fps |= {fingerprint.derive_fingerprint(item.get("uri"))["fingerprint"]
                 for item in found.get("network") or []}
    seen_queues = {item["queue"] for item in found.get("local") or []}
    for slot, printer in data.get("printers", {}).items():
        fp = printer.get("fingerprint") or fingerprint.derive_fingerprint(
            uri=printer.get("uri"), queue=printer.get("queue"),
            transport=printer.get("transport"), host=printer.get("host"),
            port=printer.get("port"), model=printer.get("model"))["fingerprint"]
        visible = fp in seen_fps or (printer.get("queue") and printer["queue"] in seen_queues)
        if visible:
            continue
        if not matches_query(slot, printer.get("model"), printer.get("queue"),
                             *(printer.get("aliases") or [])):
            continue
        if transports and printer.get("transport") not in transports:
            continue
        if statuses and "stale" not in statuses:
            continue
        stale.append({"slot": slot, "fingerprint": fp, "transport": printer.get("transport"),
                      "queue": printer.get("queue"), "status": "stale"})

    if args.reachable:
        matches = [m for m in matches if m.get("reachable")]

    chosen = None
    if len(matches) == 1 and not stale:
        chosen = matches[0].get("registered_as") or matches[0].get("fingerprint")
        reason = "唯一匹配"
    elif not matches and not stale:
        reason = "未找到匹配的打印机"
    else:
        reason = "多个候选,需要用户选择"
    payload = {
        "ok": True, "query": query or None,
        "filters": {"transport": transports or None, "local": bool(local_only),
                    "status": statuses or None, "reachable": bool(args.reachable),
                    "stream": streams or None},
        "chosen": chosen, "matches": matches,
        "physical_devices": found.get("physical_devices") or [],
        "stale": stale, "reason": reason, "warnings": list(found.get("warnings") or []),
    }
    lines = [f"搜索: {query or '(全部)'} — {reason}"]
    for item in matches:
        mark = "已登记" if item["status"] == "registered" else "未登记"
        lines.append(f"  - [{mark}] {item.get('name')} · {item['transport']} "
                     f"{item['queue'] or item['fingerprint']} · 流={item.get('preferred_stream')}")
    for item in stale:
        lines.append(f"  - [不可见] {item['slot']} ({item.get('transport')} {item.get('queue')})")
    for warning in payload["warnings"]:
        lines.append(f"注意: {warning}")
    return payload, "\n".join(lines)


def cmd_printer_remove(args) -> tuple[dict, str]:
    data = registry.load_printers()
    slot = registry.remove_printer(data, args.reference)
    return {"ok": True, "removed": slot}, f"已移除: {slot}"


def cmd_printer_probe(args) -> tuple[dict, str]:
    data, _, slot, printer = _resolve_printer(args.reference)
    if printer.get("transport") == "socket":
        result = transport.probe(printer)
    else:
        result = discover.probe_queue(printer.get("queue"))
        if result.get("ok"):
            printer["capabilities"] = {
                "media": result.get("media", []),
                "duplex": bool(result.get("duplex")),
                "color": result.get("color"),
                "resolution": result.get("resolution", []),
                "options": result.get("options", {}),
            }
            registry.save_printers(data)
    payload = {"ok": bool(result.get("ok")), "slot": slot, "probe": result}
    return payload, (f"{slot}: {'可达' if result.get('ok') else '不可达'} "
                     f"{result.get('error') or result.get('state') or ''}").strip()


def cmd_printer_discover(args) -> tuple[dict, str]:
    data = registry.load_printers()
    payload = discover.discover(timeout=getattr(args, "timeout", 5.0),
                                network=not getattr(args, "no_network", False),
                                registry_data=data)
    payload["ok"] = True
    payload["show_status"] = True
    return payload, _human_discover(payload)


def cmd_printer_detect(args) -> tuple[dict, str]:
    _, _, slot, printer = _resolve_printer(args.reference)
    payload = detect.detect(slot, printer)
    rec = payload.get("recommendation")
    lines: list[str] = []
    if rec:
        if rec["transport"] in {"cups", "cups-remote"}:
            target = f"CUPS 队列 {rec.get('queue')}"
        else:
            target = f"raw {printer.get('host')}:{printer.get('port') or 9100}"
        lines.append(f"推荐: {rec['transport']} · {target} · stream={rec['stream']} "
                     f"· generator={rec.get('generator')} "
                     f"· 置信度 {rec['confidence']:.0%}")
        lines.append(f"依据: {rec['reason']}")
    else:
        lines.append("未找到离线证据;需要按校准顺序各试 1 页。")
    if payload.get("model"):
        lines.append(f"型号: {payload['model']}")
    if payload.get("evidence"):
        lines.append("证据:")
        for item in payload["evidence"]:
            lines.append(f"  - {item}")
    verified = payload.get("verified_streams") or {}
    failed = payload.get("failed_streams") or {}
    if verified:
        lines.append("已验证流: " + ", ".join(verified))
    if failed:
        lines.append("已失败流: " + ", ".join(
            f"{name}({record.get('error', 'failed')})"
            for name, record in failed.items()))
    lines.append("候选:")
    for item in payload.get("candidates", [])[:5]:
        lines.append(f"  - {item['transport']:<6} stream={item['stream']:<4} "
                     f"{item['confidence']:.0%}  {item['reason']}")
    if rec:
        lines.append("下一步:")
        if rec["transport"] in {"cups", "cups-remote"}:
            lines.append(f"  ph.py printer add --alias {slot} "
                         f"--queue {rec['queue']} --paper A4")
        else:
            lines.append(f"  ph.py run <文件> --printer {slot} "
                         f"--raw-format {rec['stream']} --dry-run")
    return payload, "\n".join(lines)


def cmd_printer_show(args) -> tuple[dict, str]:
    _, _, slot, printer = _resolve_printer(args.reference)
    lines = [f"slot: {slot}",
             f"别名: {' / '.join(printer.get('aliases', []))}",
             f"传输: {printer.get('transport')} {_describe_target(printer)}"]
    identity = printer.get("identity") or {}
    if any(identity.values()):
        lines.append("身份: " + ", ".join(
            f"{key}={value}" for key, value in identity.items() if value))
    lines.append(f"首选流: {printer.get('preferred_stream') or printer.get('raw_format')}")
    for name, record in (printer.get("streams") or {}).items():
        detail = str(record.get("status"))
        if record.get("error"):
            detail += f" ({record['error']})"
        lines.append(f"  - {name}: {detail}")
    capabilities = printer.get("capabilities") or {}
    lines.append(f"能力: media={capabilities.get('media')} "
                 f"duplex={capabilities.get('duplex')} "
                 f"color={capabilities.get('color')} "
                 f"resolution={capabilities.get('resolution')}")
    lines.append(f"默认: {printer.get('defaults')}")
    lines.append(f"历史: {printer.get('history')}")
    return {"ok": True, "slot": slot, "printer": printer}, "\n".join(lines)


def cmd_printer_stream(args) -> tuple[dict, str]:
    data, _, slot, printer = _resolve_printer(args.reference)
    if args.status == "clear":
        printer.get("streams", {}).pop(args.stream, None)
        registry.save_printers(data)
        record = None
    else:
        record = registry.set_stream_status(data, slot, args.stream, args.status,
                                            args.error)
    return {"ok": True, "slot": slot, "stream": args.stream,
            "status": args.status, "record": record}, f"{slot} · {args.stream}: {args.status}"


def cmd_plan(args) -> tuple[dict, str]:
    _, _, _, _, spec = _build_spec(args)
    return {"ok": True, "spec": spec}, _human_spec(spec)


def cmd_preview(args) -> tuple[dict, str]:
    _, _, _, _, spec = _build_spec(args)
    payload = {"ok": True, "job_id": spec["job_id"],
               "preview_png": spec["preview_png"], "pdf_path": spec["pdf_path"],
               "pages": spec["estimated_pages"]}
    return payload, (f"预览: {spec['preview_png']}\nPDF: {spec['pdf_path']}\n"
                     f"共 {spec['estimated_pages']} 页")


def _send_from_job(args) -> tuple[dict, dict, dict, str | None, int, bool, str | None]:
    spec = jobs.load_spec(args.job)
    if not Path(spec["pdf_path"]).exists():
        raise InputError(f"作业 PDF 不存在: {spec['pdf_path']}")
    data = registry.load_printers()
    reference = args.printer or spec["printer"].get("slot")
    slot, printer = registry.get_printer(data, reference)
    copies = args.copies if args.copies is not None else int(spec.get("copies", 1))
    duplex = bool(args.duplex or spec.get("duplex", False))
    raw_format = args.raw_format or spec.get("raw_format")
    return spec, printer, data, slot, copies, duplex, raw_format


def cmd_send(args) -> tuple[dict, str]:
    if bool(args.job) == bool(args.pdf):
        raise UsageError("请提供 --job <id> 或一个 PDF 文件(二选一)")

    if args.job:
        spec, printer, data, slot, copies, duplex, raw_format = _send_from_job(args)
        pdf_path = spec["pdf_path"]
        title = spec.get("title")
        pjl = args.pjl if args.pjl is not None else spec.get("pjl")
        quality = args.quality or "normal"
        job_id = spec["job_id"]
        pages = spec.get("estimated_pages")
        inputs = [item.get("input") for item in spec.get("outputs", [])]
        paper_name = spec["paper"]["name"]
    else:
        pdf_path = args.pdf
        if not args.printer:
            raise UsageError("直接发送 PDF 时需要 --printer")
        data, _, slot, printer = _resolve_printer(args.printer)
        copies = args.copies if args.copies is not None else 1
        duplex = bool(args.duplex)
        raw_format = args.raw_format or printer.get("raw_format")
        title = args.title or Path(pdf_path).stem
        pjl = args.pjl
        quality = args.quality or "normal"
        job_id = None
        pages = None
        inputs = [str(pdf_path)]
        paper_name = printer.get("paper") or "A4"

    if not args.dry_run and not args.yes:
        payload = {
            "job_id": job_id,
            "printer": slot,
            "target": _describe_target(printer),
            "pages": pages,
            "copies": copies,
            "pdf_path": pdf_path,
            "next": (f"ph.py send --job {job_id} --yes" if job_id
                     else f"ph.py send {pdf_path} --printer {slot} --yes"),
        }
        raise NeedsConfirmation("需要用户确认后才能发送打印任务", payload=payload)

    try:
        result = transport.send_pdf(
            pdf_path, printer, copies=copies, duplex=duplex, quality=quality,
            dry_run=args.dry_run, no_wait=args.no_wait, title=title,
            raw_format=raw_format, pjl=pjl, paper_name=paper_name)
    except PhError as exc:
        _audit_failure(exc, action="print", job_id=job_id, slot=slot,
                       printer=printer, pages=pages, copies=copies, inputs=inputs)
        registry.record_stream_result(
            data, slot, _stream_name(printer, raw_format=raw_format),
            ok=False, error=exc.message)
        raise
    jobs.audit({
        "action": "print", "job_id": job_id, "printer": slot,
        "transport": printer.get("transport"), "target": _describe_target(printer),
        "inputs": inputs, "pages": pages, "copies": copies,
        "result": result.get("job_status") or ("dry-run" if result.get("dry_run") else "sent"),
        "warnings": result.get("warnings", []),
    })
    if result.get("sent"):
        registry.touch(data, slot)
    payload = {"ok": True, "job_id": job_id, "printer": slot, "result": result}
    return payload, _human_send(result)


def cmd_run(args) -> tuple[dict, str]:
    data, slot, printer, options, spec = _build_spec(args)
    if args.dry_run:
        try:
            result = transport.send_pdf(
                spec["pdf_path"], printer, copies=options["copies"],
                duplex=options["duplex"], quality=options["quality"],
                dry_run=True, no_wait=args.no_wait, title=spec.get("title"),
                raw_format=options["raw_format"], pjl=options["pjl"],
                paper_name=options["paper_name"])
        except PhError as exc:
            _audit_failure(exc, action="dry-run", job_id=spec["job_id"], slot=slot,
                           printer=printer, pages=spec["estimated_pages"],
                           copies=options["copies"])
            raise
        jobs.audit({"action": "dry-run", "job_id": spec["job_id"], "printer": slot,
                    "transport": printer.get("transport"), "target": _describe_target(printer),
                    "pages": spec["estimated_pages"], "copies": options["copies"],
                    "result": "dry-run", "warnings": spec.get("warnings", [])})
        payload = {"ok": True, "spec": spec, "send": result}
        return payload, _human_spec(spec) + "\n" + _human_send(result)

    if not args.yes:
        raise NeedsConfirmation("需要用户确认后才能发送打印任务",
                                payload=_confirmation_payload(spec))

    try:
        result = transport.send_pdf(
            spec["pdf_path"], printer, copies=options["copies"],
            duplex=options["duplex"], quality=options["quality"],
            dry_run=False, no_wait=args.no_wait, title=spec.get("title"),
            raw_format=options["raw_format"], pjl=options["pjl"],
            paper_name=options["paper_name"])
    except PhError as exc:
        _audit_failure(exc, action="print", job_id=spec["job_id"], slot=slot,
                       printer=printer, pages=spec["estimated_pages"],
                       copies=options["copies"],
                       inputs=[item.get("input") for item in spec.get("outputs", [])])
        registry.record_stream_result(
            data, slot, _stream_name(printer, raw_format=options["raw_format"]),
            ok=False, error=exc.message)
        raise
    jobs.audit({"action": "print", "job_id": spec["job_id"], "printer": slot,
                "transport": printer.get("transport"), "target": _describe_target(printer),
                "inputs": [item.get("input") for item in spec.get("outputs", [])],
                "pages": spec["estimated_pages"], "copies": options["copies"],
                "result": result.get("job_status") or "sent",
                "warnings": result.get("warnings", [])})
    if result.get("sent"):
        registry.touch(data, slot)
    payload = {"ok": True, "spec": spec, "send": result}
    return payload, _human_spec(spec, show_next=False) + "\n" + _human_send(result)


def cmd_jobs(args) -> tuple[dict, str]:
    records = jobs.list_jobs(args.limit)
    lines = []
    for item in records:
        pages = item.get("pages")
        if pages is None:
            lines.append(f"{item.get('ts','')}  {item.get('action',''):<8} "
                         f"{item.get('printer') or item.get('job_id') or '-':<22} "
                         f"{item.get('target') or '-'}")
        else:
            lines.append(f"{item.get('ts','')}  {item.get('action',''):<8} "
                         f"{item.get('job_id') or '-':<22} {item.get('target') or '-':<26} "
                         f"{pages} 页 x{item.get('copies', 1)}  {item.get('result','')}")
    return {"ok": True, "jobs": records}, "\n".join(lines) or "暂无记录"


def cmd_prefs_get(args) -> tuple[dict, str]:
    prefs = registry.load_prefs()
    return {"ok": True, "preferences": prefs}, json.dumps(prefs, ensure_ascii=False, indent=2)


def cmd_prefs_set(args) -> tuple[dict, str]:
    value = registry.set_pref(args.key, args.value)
    return {"ok": True, "key": args.key, "value": value}, f"{args.key} = {value}"


def cmd_calibrate(args) -> tuple[dict, str]:
    data, _, slot, printer = _resolve_printer(args.printer)
    options = {
        "paper_name": "A4", "paper": parse_paper("A4"),
        "margins": parse_margins("normal")[0], "margin_mode": "normal",
        "orient": "portrait", "images": "one-per-page", "grid": "auto",
        "gap_mm": 5.0, "fill": False, "caption": False, "copies": 1,
        "duplex": False, "quality": "normal", "page_numbers": False,
        "bookmarks": False, "title": "printing-helper-skill calibration",
        "raw_format": args.raw_format or printer.get("raw_format") or "pdf",
        "pjl": False, "printer_slot": slot,
    }
    body = (
        "打印校准页 / PRINT CALIBRATION\n"
        "================================\n\n"
        f"打印机: {slot}  {_describe_target(printer)}\n"
        f"格式: {options['raw_format']}   纸张: A4   边距: normal\n\n"
        "如果本页文字清晰可读,说明当前 raw 格式正确。\n"
        "如果整页空白、乱码或打印机无反应:\n"
        f"  1) 用 --raw-format pcl 重试: ph.py calibrate --printer {slot} "
        f"--raw-format pcl --yes\n"
        "  2) 若仍失败,该 9100 设备可能只接受专用驱动,请改用 CUPS。\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as handle:
        handle.write(body)
        temp_path = handle.name
    try:
        spec = compose.build_job([temp_path], options=options, printer=printer)
    finally:
        Path(temp_path).unlink(missing_ok=True)
    if not args.yes and not args.dry_run:
        raise NeedsConfirmation("需要确认后发送校准页(会实际出纸)",
                                payload=_confirmation_payload(spec))
    try:
        result = transport.send_pdf(
            spec["pdf_path"], printer, copies=1, dry_run=args.dry_run,
            raw_format=options["raw_format"], pjl=False, title="calibration",
            paper_name="A4")
    except PhError as exc:
        _audit_failure(exc, action="calibrate", job_id=spec["job_id"], slot=slot,
                       printer=printer, pages=spec["estimated_pages"], copies=1,
                       inputs=["calibration"])
        registry.record_stream_result(
            data, slot, _stream_name(printer, raw_format=options["raw_format"]),
            ok=False, error=exc.message)
        raise
    jobs.audit({
        "action": "calibrate", "job_id": spec["job_id"], "printer": slot,
        "transport": printer.get("transport"), "target": _describe_target(printer),
        "inputs": ["calibration"], "pages": spec["estimated_pages"], "copies": 1,
        "result": result.get("job_status") or (
            "dry-run" if result.get("dry_run") else "sent"),
        "warnings": result.get("warnings", []),
    })
    if result.get("sent"):
        registry.touch(data, slot)
    return {"ok": True, "spec": spec, "send": result}, \
        _human_spec(spec, show_next=not result.get("sent")) + "\n" + _human_send(result)


def cmd_version(args) -> tuple[dict, str]:
    return {"ok": True, "version": VERSION, "data_dir": str(registry.data_dir())}, \
        f"printing-helper-skill {VERSION}\ndata: {registry.data_dir()}"


def cmd_doctor(args) -> tuple[dict, str]:
    result = doctor.run_doctor()
    return result, doctor.format_human(result)


def cmd_bootstrap(args) -> tuple[dict, str]:
    if not args.yes:
        preview = bootstrap.plan()
        raise NeedsConfirmation(
            "需要先确认:把运行期依赖安装到数据目录的 venv",
            payload={"dry_run": True, "action": "bootstrap",
                     "would_write": preview["would_write"],
                     "confirm_command": preview["confirm_command"],
                     "fix_commands": preview["fix_commands"]})
    result = bootstrap.apply()
    lines = [result["message"]]
    if result.get("fix_commands"):
        lines.append("仍需用户自行执行(需 sudo):")
        lines.extend(f"  {cmd}" for cmd in result["fix_commands"]
                     if cmd.startswith("sudo ") or cmd.startswith("chmod "))
    return result, "\n".join(lines)


# ------------------------------------------------------------------- parser

def _add_compose_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("inputs", nargs="+", help="要打印的文件(可混合)")
    _add_layout_options(parser)
    parser.add_argument("--json", action="store_true", help="输出 JSON")


def _add_layout_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--printer", help="打印机别名/slot;省略则用默认")
    parser.add_argument("--paper", help="纸张,如 A4 / Letter / 210x297mm")
    parser.add_argument("--margin", help="normal / narrow / none / T,R,B,L(mm)")
    parser.add_argument("--orient", choices=["auto", "portrait", "landscape"],
                        default="auto")
    parser.add_argument("--images", choices=["one-per-page", "nup"], default=None,
                        help="图片:每张一页 或 多张拼一页")
    parser.add_argument("--grid", default="auto", help="N-up 网格,如 2x2;默认 auto")
    parser.add_argument("--gap", type=float, default=5.0, help="N-up 间距(mm)")
    parser.add_argument("--fill", action="store_true", help="N-up 时裁剪填满格子")
    parser.add_argument("--caption", action="store_true", help="N-up 时显示文件名")
    parser.add_argument("--copies", type=int, default=None)
    parser.add_argument("--duplex", action="store_true")
    parser.add_argument("--quality", choices=["draft", "normal", "high"],
                        default="normal")
    parser.add_argument("--page-numbers", action="store_true")
    parser.add_argument("--no-bookmarks", action="store_true")
    parser.add_argument("--title")
    parser.add_argument("--raw-format", choices=sorted(transport.RAW_FORMATS),
                        help="socket 直发格式;默认取打印机配置")
    parser.add_argument("--pjl", action="store_true", default=None,
                        help="socket 直发时包裹 PJL(部分打印机需要)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ph.py", description="printing-helper-skill: 排版、记忆打印机、发送打印",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""示例:
  ph.py printer add --alias 网络打印机 --uri socket://192.168.1.42:9100 --default
  ph.py plan 合同.docx --printer 网络打印机 --margin narrow
  ph.py send --job 20261122-120000-ab12 --yes
  ph.py run a.jpg b.jpg c.jpg d.jpg --images nup --grid 2x2 --printer 网络打印机 --dry-run
""")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("printer", help="打印机管理")
    psub = p.add_subparsers(dest="printer_command", required=True)

    q = psub.add_parser("list", help="列出已登记打印机")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_list)

    q = psub.add_parser("add", help="添加/更新打印机")
    q.add_argument("--alias", action="append", help="可重复")
    q.add_argument("--slot", help="自定义 slot id")
    q.add_argument("--queue", help="本机 CUPS 队列名")
    q.add_argument("--uri", help="socket://host:port 或 ipp://host/printers/queue")
    q.add_argument("--host")
    q.add_argument("--port", type=int)
    q.add_argument("--transport", choices=["socket", "cups", "cups-remote"])
    q.add_argument("--model")
    q.add_argument("--location")
    q.add_argument("--notes")
    q.add_argument("--paper")
    q.add_argument("--raw-format", choices=sorted(transport.RAW_FORMATS))
    q.add_argument("--pjl", action="store_true", default=None)
    q.add_argument("--default", action="store_true")
    q.add_argument("--no-default", action="store_true")
    q.add_argument("--default-scope", choices=["registry", "both"], default=None)
    q.add_argument("--from-discovery", help="从发现结果按 fingerprint/queue 登记")
    q.add_argument("--timeout", type=float, default=5.0)
    q.add_argument("--dry-run", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_add)

    q = psub.add_parser("resolve", help="解析别名")
    q.add_argument("query")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_resolve)

    q = psub.add_parser("default", help="设置默认打印机")
    q.add_argument("reference", nargs="?")
    q.add_argument("--show", action="store_true", help="对比注册表与 CUPS 系统默认")
    q.add_argument("--scope", choices=["registry", "system", "both"], default=None)
    q.add_argument("--dry-run", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_default)

    q = psub.add_parser("alias", help="增加/移除打印机别名")
    q.add_argument("reference")
    q.add_argument("--add", action="append")
    q.add_argument("--remove", action="append")
    q.add_argument("--dry-run", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_alias)

    q = psub.add_parser("search", help="统一搜索已登记与发现的打印机(只读)")
    q.add_argument("--query")
    q.add_argument("--transport", help="comma list: cups,socket,ipp")
    q.add_argument("--local", action="store_true")
    q.add_argument("--network", action="store_true")
    q.add_argument("--no-network", action="store_true")
    q.add_argument("--status", help="comma list: registered,new,stale")
    q.add_argument("--reachable", action="store_true")
    q.add_argument("--stream", help="comma list: zjs,pdf,...")
    q.add_argument("--refresh", action="store_true")
    q.add_argument("--timeout", type=float, default=5.0)
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_search)

    q = psub.add_parser("remove", help="移除打印机")
    q.add_argument("reference")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_remove)

    q = psub.add_parser("probe", help="探测可达性并刷新能力")
    q.add_argument("reference")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_probe)

    q = psub.add_parser("discover", help="发现本机/网络打印机")
    q.add_argument("--timeout", type=float, default=5.0)
    q.add_argument("--no-network", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_discover)

    q = psub.add_parser("detect", help="离线检测推荐的流与传输(不打印)")
    q.add_argument("reference")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_detect)

    q = psub.add_parser("show", help="显示完整打印机档案")
    q.add_argument("reference")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_show)

    q = psub.add_parser("stream", help="记录/清除流验证结果")
    q.add_argument("reference")
    q.add_argument("stream")
    q.add_argument("status", choices=["verified", "failed", "unknown", "clear"])
    q.add_argument("--error")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_printer_stream)

    p = sub.add_parser("plan", help="排版并生成预览(不打印)")
    _add_compose_options(p)
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("compose", help="plan 的别名")
    _add_compose_options(p)
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("preview", help="生成并返回第一页预览")
    _add_compose_options(p)
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("send", help="发送已生成的作业或 PDF")
    p.add_argument("pdf", nargs="?")
    p.add_argument("--job")
    p.add_argument("--printer")
    p.add_argument("--copies", type=int)
    p.add_argument("--duplex", action="store_true")
    p.add_argument("--quality", choices=["draft", "normal", "high"], default="normal")
    p.add_argument("--raw-format", choices=sorted(transport.RAW_FORMATS))
    p.add_argument("--pjl", action="store_true", default=None)
    p.add_argument("--title")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--no-wait", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_send)

    p = sub.add_parser("run", help="排版 + 发送(--yes 才真正打印)")
    _add_compose_options(p)
    p.add_argument("--yes", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-wait", action="store_true")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("calibrate", help="生成/发送校准页(验证 raw 格式)")
    p.add_argument("--printer")
    p.add_argument("--raw-format", choices=sorted(transport.RAW_FORMATS))
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_calibrate)

    p = sub.add_parser("jobs", help="最近作业记录")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_jobs)

    p = sub.add_parser("prefs", help="用户偏好")
    psub = p.add_subparsers(dest="prefs_command", required=True)
    q = psub.add_parser("get")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_prefs_get)
    q = psub.add_parser("set")
    q.add_argument("key")
    q.add_argument("value")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_prefs_set)

    p = sub.add_parser("version", help="版本与数据目录")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_version)

    p = sub.add_parser("doctor", help="只读环境自检（不安装、不写状态）")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("bootstrap", help="把运行期依赖装到数据目录 venv（幂等）")
    p.add_argument("--yes", action="store_true", help="确认安装；缺省只预演并返回退出码 7")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_bootstrap)

    return parser


def main(argv: list[str] | None = None) -> int:
    global JSON_MODE
    parser = build_parser()
    args = parser.parse_args(argv)
    JSON_MODE = bool(getattr(args, "json", False))

    try:
        if IMPORT_ERROR and args.command not in {"doctor", "bootstrap", "version"}:
            fix = f"python3 {HERE / 'ph.py'} bootstrap --yes"
            raise PhError(
                f"缺少运行期依赖: {IMPORT_ERROR}。先执行: {fix}",
                payload={"doctor": f"python3 {HERE / 'ph.py'} doctor --json",
                         "fix_command": fix})
        result, human = args.func(args)
    except PhError as exc:
        if JSON_MODE:
            print(json.dumps(exc.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"错误: {exc.message}", file=sys.stderr)
        return exc.code
    except KeyboardInterrupt:
        print("已取消", file=sys.stderr)
        return 130
    except Exception as exc:  # unexpected: keep a stable exit code
        if JSON_MODE:
            print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}",
                              "code": 1}, ensure_ascii=False, indent=2))
        else:
            print(f"内部错误: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if JSON_MODE:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif human:
        print(human)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())