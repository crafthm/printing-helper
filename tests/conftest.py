"""Shared pytest setup for printing-helper-skill.

The skill scripts are plain modules (no package install); we put the skill's
``scripts/`` directory on ``sys.path`` and isolate every test's runtime data
directory through ``PH_DATA_DIR`` so tests never touch the real registry,
prefs, job history or a real printer.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skill" / "printing-helper-skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Point printing-helper-skill's data dir at a fresh temp directory."""
    path = tmp_path / "ph-data"
    path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PH_DATA_DIR", str(path))
    return path


@pytest.fixture
def sample_pdf(tmp_path):
    """A tiny two-page PDF for transport/compose tests."""
    import fitz

    path = tmp_path / "sample.pdf"
    doc = fitz.open()
    for _ in range(2):
        page = doc.new_page(width=595.276, height=841.89)
        page.insert_text((72, 100), "printing-helper-skill test page", fontsize=12)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def sample_images(tmp_path):
    """Six small portrait PNG images."""
    from PIL import Image

    paths = []
    for index in range(6):
        path = tmp_path / f"img{index}.png"
        Image.new("RGB", (300, 400), (index * 30, 120, 200)).save(path)
        paths.append(path)
    return paths

@pytest.fixture
def make_pdf(tmp_path):
    """Create a simple PDF with the given page count and page size."""
    def _make(name: str = "doc.pdf", pages: int = 1,
              width: float = 595.276, height: float = 841.89):
        import fitz
        path = tmp_path / name
        doc = fitz.open()
        for index in range(pages):
            page = doc.new_page(width=width, height=height)
            page.insert_text((72, 100), f"functional test page {index + 1}", fontsize=12)
        doc.save(path)
        doc.close()
        return path
    return _make


@pytest.fixture
def ph_cli(data_dir, monkeypatch):
    """Invoke ph.main with an isolated data dir and a fake socket printer."""
    import discover
    import ph
    import registry

    monkeypatch.setattr(discover, "probe_socket",
                        lambda host, port, timeout=3.0: {
                            "ok": True, "reachable": True, "host": host, "port": port})
    monkeypatch.setattr(ph.discover, "probe_socket",
                        lambda host, port, timeout=3.0: {
                            "ok": True, "reachable": True, "host": host, "port": port})
    monkeypatch.setattr(discover, "probe_queue",
                        lambda queue, *a, **k: {
                            "ok": True, "media": ["A4"], "duplex": False,
                            "color": None, "resolution": [], "options": {}})
    monkeypatch.setattr(ph.discover, "probe_queue",
                        lambda queue, *a, **k: {
                            "ok": True, "media": ["A4"], "duplex": False,
                            "color": None, "resolution": [], "options": {}})
    registry.add_printer(registry.load_printers(), aliases=["办公室"],
                         transport="socket", host="192.168.1.42", port=9100,
                         raw_format="pdf")

    def run(*args):
        return ph.main(list(args))

    return run


@pytest.fixture
def fake_send(monkeypatch):
    """Replace transport.send_pdf so --yes tests never touch a real printer."""
    import transport
    calls = []

    def _send(pdf_path, printer, **kwargs):
        dry = bool(kwargs.get("dry_run"))
        calls.append({"pdf_path": str(pdf_path), "printer": dict(printer), **kwargs})
        return {
            "sent": not dry,
            "dry_run": dry,
            "transport": printer.get("transport"),
            "queue": printer.get("queue"),
            "target": f"{printer.get('host')}:{printer.get('port')}" if printer.get("host") else printer.get("queue"),
            "job_id": None if dry else f"fake-job-{len(calls)}",
            "job_status": None if dry else "completed",
            "warnings": [],
            "copies": kwargs.get("copies", 1),
            "format": kwargs.get("raw_format", "pdf"),
            "bytes": 1,
        }

    monkeypatch.setattr(transport, "send_pdf", _send)
    return calls
