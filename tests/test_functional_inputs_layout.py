"""Functional tests for input types, layout options and image N-up.

Chrome/docx conversion is replaced with a tiny local PDF writer so these tests
do not depend on a browser or external document tool.
"""

from __future__ import annotations

import json
from pathlib import Path

import fitz
import pytest
from PIL import Image

import compose
import converters
import ph
from converters import text_pdf, docx_pdf

pytestmark = [pytest.mark.functional, pytest.mark.no_print]


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def _fake_pdf_convert(path, out_pdf, **kwargs):
    doc = fitz.open()
    page = doc.new_page(width=595.276, height=841.89)
    page.insert_text((72, 100), Path(path).name, fontsize=12)
    doc.save(out_pdf)
    doc.close()
    return {"pages": 1, "method": "fake-chrome", "warnings": []}


@pytest.fixture
def fake_text_conversion(monkeypatch):
    monkeypatch.setattr(text_pdf, "convert", _fake_pdf_convert)
    monkeypatch.setattr(docx_pdf, "convert", _fake_pdf_convert)


# ------------------------------------------------------------- IN: input types

def test_in01_all_text_extensions_are_accepted(ph_cli, capsys, tmp_path, fake_text_conversion):
    names = ["a.txt", "a.md", "a.html", "a.csv", "a.json", "a.xml", "a.yaml", "a.py"]
    paths = []
    for name in names:
        path = tmp_path / name
        path.write_text("printing-helper-skill functional test\n# heading\n", encoding="utf-8")
        paths.append(str(path))
    assert ph_cli("plan", *paths, "--printer", "办公室", "--json") == 0
    spec = _json(capsys)["spec"]
    assert len(spec["outputs"]) == len(paths)
    assert all(item["kind"] == "text" for item in spec["outputs"])
    assert spec["estimated_pages"] == len(paths)


def test_in02_docx_fidelity_warning(ph_cli, capsys, tmp_path, fake_text_conversion):
    path = tmp_path / "contract.docx"
    path.write_bytes(b"PK\x03\x04not-real-docx")
    assert ph_cli("plan", str(path), "--printer", "办公室", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["fidelity"] == "reduced"
    assert any("Mammoth" in warning or "版式" in warning for warning in spec["warnings"])


def test_in03_in05_pdf_and_mixed_input_order(ph_cli, capsys, sample_pdf, sample_images):
    inputs = [str(sample_pdf), str(sample_images[0]), str(sample_images[1])]
    assert ph_cli("plan", *inputs, "--printer", "办公室",
                  "--images", "one-per-page", "--json") == 0
    spec = _json(capsys)["spec"]
    assert [item["kind"] for item in spec["outputs"]] == ["pdf", "image"]
    assert spec["outputs"][1]["count"] == 2
    assert spec["estimated_pages"] == 4


def test_in04_image_formats(ph_cli, capsys, tmp_path):
    paths = []
    for index, suffix in enumerate((".png", ".jpg", ".webp", ".bmp", ".tif", ".gif")):
        path = tmp_path / f"image-{index}{suffix}"
        Image.new("RGB", (120, 160), (40 * index, 90, 180)).save(path)
        paths.append(str(path))
    assert ph_cli("plan", *paths, "--printer", "办公室",
                  "--images", "one-per-page", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["estimated_pages"] == len(paths)


def test_in06_in07_unsupported_empty_missing_inputs(ph_cli, capsys, tmp_path):
    for name in ("legacy.doc", "legacy.rtf", "legacy.odt"):
        path = tmp_path / name
        path.write_text("legacy", encoding="utf-8")
        assert ph_cli("plan", str(path), "--printer", "办公室", "--json") == 3
        assert _json(capsys)["ok"] is False

    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    assert ph_cli("plan", str(empty), "--printer", "办公室", "--json") == 3
    _json(capsys)
    assert ph_cli("plan", str(tmp_path / "does-not-exist.pdf"),
                  "--printer", "办公室", "--json") == 3
    _json(capsys)


def test_in08_encrypted_pdf_is_rejected(ph_cli, capsys, tmp_path):
    path = tmp_path / "encrypted.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    doc.close()
    assert ph_cli("plan", str(path), "--printer", "办公室", "--json") == 5
    payload = _json(capsys)
    assert payload["ok"] is False
    assert "加密" in payload["error"]


# --------------------------------------------------------- LY: layout controls

def test_ly01_ly02_paper_sizes_and_custom_units(ph_cli, capsys, make_pdf):
    source = make_pdf()
    cases = [
        ("A5", 419.528, 595.276),
        ("Letter", 612.0, 792.0),
        ("210x297mm", 595.276, 841.89),
        ("21x29.7cm", 595.276, 841.89),
        ("595x842pt", 595.0, 842.0),
    ]
    for paper, width, height in cases:
        assert ph_cli("plan", str(source), "--printer", "办公室",
                      "--paper", paper, "--margin", "normal", "--json") == 0
        spec = _json(capsys)["spec"]
        assert spec["paper"]["size_pt"][0] == pytest.approx(width, abs=0.5)
        assert spec["paper"]["size_pt"][1] == pytest.approx(height, abs=0.5)
        with fitz.open(spec["pdf_path"]) as doc:
            assert doc[0].rect.width == pytest.approx(width, abs=0.5)
            assert doc[0].rect.height == pytest.approx(height, abs=0.5)


def test_ly03_orientation(ph_cli, capsys, make_pdf):
    source = make_pdf()
    assert ph_cli("plan", str(source), "--printer", "办公室",
                  "--orient", "landscape", "--margin", "normal", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["orientation"] == "landscape"
    with fitz.open(spec["pdf_path"]) as doc:
        assert doc[0].rect.width > doc[0].rect.height

    assert ph_cli("plan", str(source), "--printer", "办公室",
                  "--orient", "portrait", "--margin", "normal", "--json") == 0
    spec = _json(capsys)["spec"]
    with fitz.open(spec["pdf_path"]) as doc:
        assert doc[0].rect.height > doc[0].rect.width


def test_ly04_ly05_margins_and_pdf_scale_semantics(ph_cli, capsys, make_pdf):
    source = make_pdf()
    for mode in ("normal", "narrow", "none"):
        assert ph_cli("plan", str(source), "--printer", "办公室",
                      "--margin", mode, "--json") == 0
        spec = _json(capsys)["spec"]
        assert spec["margin"]["mode"] == mode
        if mode == "none":
            assert spec["outputs"][0]["method"] == "pdf-passthrough"
        else:
            assert spec["outputs"][0]["method"] == "pdf-scale"

    assert ph_cli("plan", str(source), "--printer", "办公室",
                  "--margin", "20,15,20,15", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["margin"]["mode"] == "custom"
    assert spec["margin"]["pt"]["top"] == pytest.approx(20 * 72 / 25.4, abs=0.2)
    assert spec["margin"]["pt"]["right"] == pytest.approx(15 * 72 / 25.4, abs=0.2)


def test_ly07_ly08_copies_duplex_quality_page_numbers_title(ph_cli, capsys, make_pdf):
    source = make_pdf()
    assert ph_cli("plan", str(source), "--printer", "办公室", "--copies", "2",
                  "--duplex", "--quality", "high", "--page-numbers",
                  "--no-bookmarks", "--title", "功能测试标题", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["copies"] == 2
    assert spec["duplex"] is True
    assert spec["title"] == "功能测试标题"
    with fitz.open(spec["pdf_path"]) as doc:
        assert doc.get_toc() == []
        assert "1/1" in doc[0].get_text()


def test_ly09_invalid_layout_parameters(ph_cli, capsys, sample_images):
    source = sample_images[0]
    bad_cases = [
        (("--margin", "too-many"), 2),
        (("--paper", "no-such-paper"), 2),
        (("--images", "nup", "--grid", "0x0"), 3),
        (("--copies", "0"), 2),
    ]
    for extra, expected in bad_cases:
        assert ph_cli("plan", str(source), "--printer", "办公室", *extra, "--json") == expected
        payload = _json(capsys)
        assert payload["ok"] is False


def test_ly10_default_layout_values(ph_cli, capsys, sample_pdf):
    assert ph_cli("plan", str(sample_pdf), "--printer", "办公室", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["paper"]["name"] == "A4"
    assert spec["margin"]["mode"] == "normal"
    assert spec["copies"] == 1


# ---------------------------------------------------------- IM: images / N-up

def test_im01_one_per_page(ph_cli, capsys, sample_images):
    assert ph_cli("plan", *[str(p) for p in sample_images], "--printer", "办公室",
                  "--images", "one-per-page", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["estimated_pages"] == 6
    assert spec["outputs"][0]["layout"] == "one-per-page"


def test_im02_im03_nup_auto_and_fixed_grid(ph_cli, capsys, sample_images):
    assert ph_cli("plan", *[str(p) for p in sample_images], "--printer", "办公室",
                  "--images", "nup", "--grid", "auto", "--json") == 0
    auto = _json(capsys)["spec"]
    assert auto["outputs"][0]["layout"] == "nup"
    assert auto["estimated_pages"] <= 2

    assert ph_cli("plan", *[str(p) for p in sample_images], "--printer", "办公室",
                  "--images", "nup", "--grid", "2x2", "--json") == 0
    fixed = _json(capsys)["spec"]
    assert fixed["outputs"][0]["grid"] == "2x2"
    assert fixed["estimated_pages"] == 2


def test_im04_im05_im06_gap_fill_caption(ph_cli, capsys, sample_images):
    assert ph_cli("plan", *[str(p) for p in sample_images[:4]], "--printer", "办公室",
                  "--images", "nup", "--grid", "2x2", "--gap", "8",
                  "--fill", "--caption", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["outputs"][0]["grid"] == "2x2"
    with fitz.open(spec["pdf_path"]) as doc:
        text = "\n".join(page.get_text() for page in doc)
        assert "img0.png" in text


def test_im08_one_per_page_ignores_grid(ph_cli, capsys, sample_images):
    assert ph_cli("plan", str(sample_images[0]), "--printer", "办公室",
                  "--images", "one-per-page", "--grid", "2x2", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["outputs"][0]["layout"] == "one-per-page"
    assert any("grid" in warning for warning in spec["warnings"])
