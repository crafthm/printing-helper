"""Functional negative tests for documented limitations and error handling."""

from __future__ import annotations

import json

import fitz
import pytest

import ph
from converters import docx_pdf

pytestmark = [pytest.mark.functional, pytest.mark.no_print]


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def test_lm01_unsupported_word_formats(ph_cli, tmp_path, capsys):
    for name in ("legacy.doc", "legacy.rtf", "legacy.odt"):
        path = tmp_path / name
        path.write_text("legacy", encoding="utf-8")
        assert ph_cli("plan", str(path), "--printer", "办公室", "--json") == 3
        payload = _json(capsys)
        assert payload["ok"] is False
        assert "不支持" in payload["error"] or "暂不支持" in payload["error"]


def test_lm02_lm03_lm07_unsupported_options_are_rejected(sample_pdf, capsys):
    unsupported = [
        ["--pages", "1-2"],
        ["--color", "mono"],
        ["--tray", "2"],
        ["--scale", "120"],
        ["--no-duplex"],
    ]
    for option in unsupported:
        with pytest.raises(SystemExit):
            ph.main(["plan", str(sample_pdf), "--printer", "办公室", *option, "--json"])
        capsys.readouterr()


def test_lm05_pdf_margin_scaling_is_announced(ph_cli, sample_pdf, capsys):
    assert ph_cli("plan", str(sample_pdf), "--printer", "办公室",
                  "--margin", "narrow", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["outputs"][0]["method"] == "pdf-scale"
    assert any("等比缩放" in warning for warning in spec["warnings"])


def test_lm06_docx_fidelity_is_announced(ph_cli, tmp_path, capsys, monkeypatch):
    path = tmp_path / "contract.docx"
    path.write_bytes(b"PK\x03\x04fake")

    def fake_convert(source, target, **kwargs):
        doc = fitz.open()
        doc.new_page()
        doc.save(target)
        doc.close()
        return {"pages": 1, "method": "fake", "warnings": []}

    monkeypatch.setattr(docx_pdf, "convert", fake_convert)
    assert ph_cli("plan", str(path), "--printer", "办公室", "--json") == 0
    spec = _json(capsys)["spec"]
    assert spec["fidelity"] == "reduced"
    assert any("Mammoth" in warning or "版式" in warning for warning in spec["warnings"])


def test_lm08_encrypted_pdf_is_rejected(ph_cli, tmp_path, capsys):
    path = tmp_path / "locked.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    doc.close()
    assert ph_cli("plan", str(path), "--printer", "办公室", "--json") == 5
    payload = _json(capsys)
    assert payload["ok"] is False
    assert "加密" in payload["error"]


def test_lm04_one_job_has_one_printer(ph_cli, sample_pdf, capsys):
    assert ph_cli("plan", str(sample_pdf), "--printer", "办公室", "--json") == 0
    spec = _json(capsys)["spec"]
    assert isinstance(spec["printer"], dict)
    assert "slot" in spec["printer"]
    assert "printers" not in spec
