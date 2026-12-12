"""Unit tests for input file type detection in compose.detect_kind."""

import zipfile

import pytest
from PIL import Image

import compose
from errors import InputError


def test_extension_based(tmp_path):
    text = tmp_path / "a.txt"
    text.write_text("hello")
    md = tmp_path / "b.md"
    md.write_text("# hi")
    assert compose.detect_kind(text) == "text"
    assert compose.detect_kind(md) == "text"

    img = tmp_path / "c.png"
    Image.new("RGB", (10, 10)).save(img)
    assert compose.detect_kind(img) == "image"


def test_missing_and_empty(tmp_path):
    with pytest.raises(InputError):
        compose.detect_kind(tmp_path / "nope.txt")
    empty = tmp_path / "empty.txt"
    empty.write_text("")
    with pytest.raises(InputError):
        compose.detect_kind(empty)


def test_unsupported_word_formats(tmp_path):
    for suffix in (".doc", ".rtf", ".odt"):
        path = tmp_path / f"file{suffix}"
        path.write_text("x")
        with pytest.raises(InputError):
            compose.detect_kind(path)


def test_header_sniffing_without_extension(tmp_path):
    pdf_like = tmp_path / "mystery-pdf"
    pdf_like.write_bytes(b"%PDF-1.4\n...")
    assert compose.detect_kind(pdf_like) == "pdf"

    docx_like = tmp_path / "mystery-docx"
    with zipfile.ZipFile(docx_like, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    assert compose.detect_kind(docx_like) == "docx"

    img_like = tmp_path / "mystery-img"
    Image.new("RGB", (8, 8)).save(img_like, format="PNG")
    assert compose.detect_kind(img_like) == "image"

    text_like = tmp_path / "mystery-txt"
    text_like.write_text("just plain bytes", encoding="utf-8")
    assert compose.detect_kind(text_like) == "text"
