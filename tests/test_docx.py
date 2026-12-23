"""DOCX conversion tests (L-9, L-10).

Verifies the mammoth+Chrome PDF pipeline:
  - L-9:  plan produces PDF with fidelity: reduced
  - L-10: docx gets true reflow, not scale-only; geometry matches spec paper
  - Agent path: plan → preview_png generated → send --dry-run payload is PDF
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import fitz
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skill" / "printing-helper-skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import discover
import ph
import registry


@pytest.fixture
def cli(data_dir, monkeypatch):
    """Add one fake socket printer and return an invoker helper."""
    # Reload modules to pick up new PH_DATA_DIR
    importlib.reload(ph)
    importlib.reload(discover)
    importlib.reload(registry)

    monkeypatch.setattr(discover, "probe_socket",
                        lambda host, port, timeout=3.0: {
                            "ok": True, "reachable": True, "host": host,
                            "port": port})
    monkeypatch.setattr(ph.discover, "probe_socket",
                        lambda host, port, timeout=3.0: {
                            "ok": True, "reachable": True, "host": host,
                            "port": port})
    registry.add_printer(registry.load_printers(), aliases=["办公室"],
                         transport="socket", host="192.168.1.42", port=9100)

    def run(*args):
        return ph.main(list(args))

    return run


@pytest.fixture
def sample_docx(tmp_path):
    """Create a minimal but realistic .docx fixture using python-docx."""
    from docx import Document

    doc = Document()
    doc.add_heading("测试合同文档", level=1)
    doc.add_paragraph("本合同由以下双方于2026年1月1日签署。")
    doc.add_paragraph("甲方（买方）：张三")
    doc.add_paragraph("乙方（卖方）：李四")

    # Add a table — Mammoth renders this as HTML <table>
    table = doc.add_table(rows=4, cols=4, style="Table Grid")
    for i, h in enumerate(["序号", "商品名称", "单价(元)", "数量"]):
        table.rows[0].cells[i].text = h
    data = [("1", "笔记本电脑", "5999", "10"), ("2", "显示器", "1999", "10")]
    for r, row_data in enumerate(data):
        for c, val in enumerate(row_data):
            table.rows[r + 1].cells[c].text = val

    doc.add_heading("第二条 交付方式", level=2)
    doc.add_paragraph("乙方应在合同签订后15个工作日内送达指定地点。")
    doc.save(str(tmp_path / "contract.docx"))
    return tmp_path / "contract.docx"


# ── L-9: basic docx conversion via plan ──────────────────────────────

def test_l9_plan_produces_pdf_with_reduced_fidelity(cli, capsys, sample_docx):
    """L-9: docx plan → PDF output + fidelity: reduced."""
    result = cli("plan", str(sample_docx), "--printer", "办公室",
                 "--paper", "A4", "--margin", "narrow", "--json")
    assert result == 0, f"plan failed: stderr={capsys.readouterr().err}"
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    spec = out["spec"]

    # Check PDF exists
    pdf_path = Path(spec["pdf_path"])
    assert pdf_path.exists(), f"PDF not generated: {pdf_path}"
    assert pdf_path.stat().st_size > 0, "PDF is empty"

    # Check preview PNG exists
    png_path = Path(spec["preview_png"])
    assert png_path.exists(), "preview PNG not generated"
    assert png_path.stat().st_size > 0, "preview PNG is empty"

    # Check fidelity marker
    assert spec["fidelity"] == "reduced", \
        f"fidelity should be 'reduced', got {spec['fidelity']!r}"

    # Check output record
    outputs = spec["outputs"]
    assert len(outputs) >= 1
    first = outputs[0]
    assert first["kind"] == "docx"
    assert first["method"] == "mammoth+chrome"
    assert first.get("fidelity") == "reduced"
    assert first["pages"] >= 1

    # Verify PDF page count matches
    with fitz.open(pdf_path) as doc:
        assert doc.page_count == first["pages"]


# ── L-10: true reflow for docx vs text ──────────────────────────────

def test_l10_docx_gets_true_reflow(cli, capsys, tmp_path, sample_docx):
    """L-10: docx goes through real re-layout (not scale-only).

    We compare block positions between docx-rendered PDF and a comparable
    text PDF — they should differ because docx uses Mammoth→HTML→reflow.
    """
    # Create comparable text input
    txt = tmp_path / "contract.txt"
    txt.write_text(
        "测试合同文档\n\n"
        "本合同由以下双方于2026年1月1日签署。\n"
        "甲方（买方）：张三\n乙方（卖方）：李四\n\n"
        "第一条 采购内容\n甲方向乙方采购以下商品。\n\n"
        "序号\t商品名称\t单价(元)\t数量\n"
        "1\t笔记本电脑\t5999\t10\n"
        "2\t显示器\t1999\t10\n\n"
        "第二条 交付方式\n"
        "乙方应在合同签订后15个工作日内送达指定地点。\n",
        encoding="utf-8",
    )

    # Run both plans
    result_docx = cli("plan", str(sample_docx), "--printer", "办公室",
                      "--paper", "A4", "--margin", "narrow", "--json")
    assert result_docx == 0, f"docx plan failed: {capsys.readouterr().err}"
    out_docx = json.loads(capsys.readouterr().out)

    result_txt = cli("plan", str(txt), "--printer", "办公室",
                     "--paper", "A4", "--margin", "narrow", "--json")
    assert result_txt == 0, f"text plan failed: {capsys.readouterr().err}"
    out_txt = json.loads(capsys.readouterr().out)

    pdf_docx = Path(out_docx["spec"]["pdf_path"])
    pdf_txt = Path(out_txt["spec"]["pdf_path"])

    # Both should have valid PDFs of the same paper size
    with fitz.open(pdf_docx) as d, fitz.open(pdf_txt) as t:
        assert d.page_count >= 1
        assert t.page_count >= 1
        assert abs(d[0].rect.width - 595.276) < 1  # A4 width ±1pt
        assert abs(t[0].rect.width - 595.276) < 1

        # Key distinction: docx uses different methods and block layouts
        assert out_docx["spec"]["outputs"][0]["method"] == "mammoth+chrome"
        assert out_txt["spec"]["outputs"][0]["method"] == "chrome"

        # Block-level layout comparison: docx will have more granular blocks
        # due to Mammoth extracting semantic structure from OOXML
        docx_blocks = d[0].get_text("blocks")
        txt_blocks = t[0].get_text("blocks")

        # They should NOT have identical block structures
        # (docx has separate paragraphs/tables extracted by Mammoth)
        assert len(docx_blocks) != len(txt_blocks) or \
            any(a[4] != b[4] for a, b in zip(docx_blocks, txt_blocks)), \
            "docx and text PDFs should have different block layouts"

        # docx should include table-related content (Mammoth extracts tables)
        docx_text = "".join(b[4] for b in docx_blocks)
        assert "笔记本电脑" in docx_text, \
            "docx should contain table cell content extracted by Mammoth"


# ── Agent path: plan → preview → dry-run send ───────────────────────

def test_l9_agent_path_dry_run_is_pdf(cli, capsys, sample_docx):
    """Agent path: plan → preview_png generated → send --dry-run payload is PDF."""
    importlib.reload(ph)

    # Step 1: plan generates job with PDF + preview
    result_plan = cli("plan", str(sample_docx), "--printer", "办公室",
                      "--paper", "A4", "--margin", "narrow", "--json")
    assert result_plan == 0, f"plan failed: {capsys.readouterr().err}"
    plan_out = json.loads(capsys.readouterr().out)
    job_id = plan_out["spec"]["job_id"]
    pdf_path = plan_out["spec"]["pdf_path"]

    # Step 2: verify preview PNG exists
    png_path = Path(plan_out["spec"]["preview_png"])
    assert png_path.exists() and png_path.stat().st_size > 0

    # Step 3: send --dry-run returns a PDF payload (check nested result)
    result_send = cli("send", "--job", job_id, "--dry-run", "--json")
    assert result_send == 0, f"send failed: {capsys.readouterr().err}"
    send_out = json.loads(capsys.readouterr().out)
    
    # The send response wraps result in "result" key
    send_result = send_out.get("result", {})
    assert send_result.get("dry_run") is True
    assert send_result.get("sent") is False
    
    # The dry-run bytes magic should be PDF (magic field on result)
    magic = send_result.get("magic", "")
    assert magic.startswith("25504446"), \
        f"dry-run payload magic should be %PDF (25504446), got {magic}"

    # Confirm it matches the actual PDF file
    actual_magic = Path(pdf_path).read_bytes()[:4].hex()
    assert magic == actual_magic


# ── Fallback when mammoth is unavailable ────────────────────────────

def test_docx_available_detectable(monkeypatch):
    """verify docx_pdf.available() detects missing mammoth gracefully."""
    from converters import docx_pdf

    original_find_spec = __import__("importlib.util").util.find_spec
    def fake_find_spec(name, *args, **kwargs):
        if name == "mammoth":
            return None
        return original_find_spec(name, *args, **kwargs)
    monkeypatch.setattr("importlib.util.find_spec", fake_find_spec)

    assert docx_pdf.available() is False


# ── detect_kind still identifies .docx properly ─────────────────────

def test_detect_kind_docx():
    """compose.detect_kind should identify .docx extension."""
    from compose import detect_kind
    from docx import Document
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        docx_file = Path(td) / "test.docx"
        doc = Document()
        doc.add_heading("Test", level=1)
        doc.save(str(docx_file))
        assert detect_kind(docx_file) == "docx"
