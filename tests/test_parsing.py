"""Unit tests for paper/margin/grid parsing and layout helpers."""

import pytest

import compose
from converters import (MM_TO_PT, PAPER_SIZES, content_box, html_document,
                        mm, orientation_size, parse_margins, parse_paper,
                        read_text_auto)
from errors import ComposeError, InputError, UsageError


class TestParsePaper:
    def test_named_sizes(self):
        assert parse_paper("A4") == PAPER_SIZES["A4"]
        assert parse_paper("letter") == PAPER_SIZES["Letter"]  # case-insensitive
        assert parse_paper("LEGAL") == PAPER_SIZES["Legal"]

    def test_empty_defaults_to_a4(self):
        assert parse_paper(None) == PAPER_SIZES["A4"]
        assert parse_paper("") == PAPER_SIZES["A4"]

    def test_custom_mm(self):
        assert parse_paper("210x297mm") == pytest.approx(
            (210 * MM_TO_PT, 297 * MM_TO_PT))

    def test_custom_cm(self):
        assert parse_paper("21x29.7cm") == pytest.approx(
            (210 * MM_TO_PT, 297 * MM_TO_PT), rel=1e-3)

    def test_custom_pt_and_unicode_x(self):
        assert parse_paper("595x842pt") == pytest.approx((595.0, 842.0))
        assert parse_paper("210×297") == pytest.approx((210 * MM_TO_PT, 297 * MM_TO_PT))

    def test_invalid_raises(self):
        with pytest.raises(UsageError):
            parse_paper("Envelope")
        with pytest.raises(UsageError):
            parse_paper("A4mm extra")


class TestParseMargins:
    def test_presets(self):
        for name, value in [("normal", 25.4), ("narrow", 12.7), ("none", 0.0)]:
            margins, mode = parse_margins(name)
            assert mode == name
            assert margins == pytest.approx((mm(value),) * 4)

    def test_default_is_normal(self):
        assert parse_margins(None)[1] == "normal"

    def test_custom_four_values_top_right_bottom_left(self):
        margins, mode = parse_margins("20,15,20,15")
        assert mode == "custom"
        assert margins == pytest.approx(
            (mm(20), mm(15), mm(20), mm(15)))

    def test_custom_separators(self):
        assert parse_margins("20 15 20 15") == parse_margins("20,15,20,15")

    def test_wrong_count_raises(self):
        with pytest.raises(UsageError):
            parse_margins("20,15,20")

    def test_non_numeric_raises(self):
        with pytest.raises(UsageError):
            parse_margins("a,b,c,d")


class TestOrientationAndBox:
    def test_orientation_size(self):
        paper = (595.0, 842.0)
        assert orientation_size(paper, "portrait") == (595.0, 842.0)
        assert orientation_size(paper, "landscape") == (842.0, 595.0)

    def test_auto_orientation_rejected(self):
        with pytest.raises(UsageError):
            orientation_size((595.0, 842.0), "auto")

    def test_content_box(self):
        margins = (mm(20), mm(20), mm(20), mm(20))
        box = content_box((595.0, 842.0), margins, "portrait")
        assert box == pytest.approx((mm(20), mm(20), 595.0 - mm(20), 842.0 - mm(20)))

    def test_margins_larger_than_page(self):
        with pytest.raises(ComposeError):
            content_box((100.0, 100.0), (mm(60),) * 4, "portrait")


class TestParseGrid:
    def test_explicit_grids(self):
        assert compose.parse_grid("2x2") == (2, 2)
        assert compose.parse_grid("3×2") == (3, 2)
        assert compose.parse_grid("2 * 3") == (2, 3)

    def test_auto_and_empty(self):
        assert compose.parse_grid(None) is None
        assert compose.parse_grid("auto") is None
        assert compose.parse_grid("AUTO") is None

    def test_invalid(self):
        with pytest.raises(InputError):
            compose.parse_grid("square")
        with pytest.raises(InputError):
            compose.parse_grid("0x2")


class TestReadTextAuto:
    def test_utf8(self, tmp_path):
        path = tmp_path / "a.txt"
        path.write_text("你好,打印", encoding="utf-8")
        text, encoding = read_text_auto(path)
        assert text == "你好,打印"
        assert encoding in {"utf-8", "utf-8-sig"}

    def test_gbk_fallback(self, tmp_path):
        path = tmp_path / "gbk.txt"
        path.write_bytes("中文内容".encode("gb18030"))
        text, encoding = read_text_auto(path)
        assert "中文" in text
        assert encoding == "gb18030"


class TestHtmlDocument:
    def test_page_css_uses_margins(self):
        margins = (mm(20), mm(15), mm(20), mm(15))
        doc = html_document("<p>hi</p>", paper=(595.0, 842.0),
                            margins=margins, orientation="portrait")
        assert "@page" in doc
        assert f"size: 595.00pt 842.00pt" in doc
        assert f"margin: {mm(20):.2f}pt {mm(15):.2f}pt" in doc
        assert "<p>hi</p>" in doc
