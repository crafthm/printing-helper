"""Unit tests for image layout: one-per-page, N-up, auto grid, captions."""

import math

import fitz
import pytest

from converters import MM_TO_PT, content_box, mm
from converters import image_layout
from errors import ComposeError

PAPER = (595.276, 841.89)  # A4
MARGINS = (mm(25.4),) * 4
GAP = 5.0 * MM_TO_PT


def _append(paths, tmp_path, **overrides):
    kwargs = dict(paper=PAPER, margins=MARGINS, orientation="auto",
                  layout="one-per-page", grid=None, gap=GAP, fill=False,
                  caption=False, workdir=tmp_path / "work")
    kwargs.update(overrides)
    out = fitz.open()
    info = image_layout.append_images(out, paths, **kwargs)
    return out, info


class TestAutoGrid:
    def test_covers_all_images(self):
        cols, rows, orient = image_layout.auto_grid(
            6, PAPER, MARGINS, GAP, [0.75] * 6)
        assert cols * rows >= 6
        assert orient in {"portrait", "landscape"}

    def test_four_square_images_picked_as_2x2(self):
        cols, rows, _ = image_layout.auto_grid(
            4, PAPER, MARGINS, GAP, [1.0, 1.0, 1.0, 1.0])
        assert (cols, rows) == (2, 2)

    def test_deterministic(self):
        first = image_layout.auto_grid(5, PAPER, MARGINS, GAP, [1.2, 0.8, 1.0])
        second = image_layout.auto_grid(5, PAPER, MARGINS, GAP, [1.2, 0.8, 1.0])
        assert first == second


class TestAppendImages:
    def test_one_per_page(self, sample_images, tmp_path):
        out, info = _append(sample_images, tmp_path)
        assert info["pages"] == 6
        assert out.page_count == 6
        # portrait images on A4 stay portrait
        page = out[0]
        assert page.rect.height > page.rect.width
        out.close()

    def test_one_per_page_fill(self, sample_images, tmp_path):
        out, info = _append(sample_images, tmp_path, fill=True)
        assert out.page_count == 6
        out.close()

    def test_nup_explicit_grid(self, sample_images, tmp_path):
        out, info = _append(sample_images, tmp_path, layout="nup", grid=(2, 2))
        assert info["pages"] == math.ceil(6 / 4)  # 2 pages for 2x2
        assert out.page_count == 2
        out.close()

    def test_nup_grid_larger_than_images(self, sample_images, tmp_path):
        out, info = _append(sample_images[:4], tmp_path, layout="nup", grid=(3, 3))
        assert info["pages"] == 1
        out.close()

    def test_nup_auto_grid(self, sample_images, tmp_path):
        out, info = _append(sample_images, tmp_path, layout="nup", grid=None)
        assert info["pages"] == 1  # 6 images fit on one sheet
        out.close()

    def test_caption_draws_filenames(self, sample_images, tmp_path):
        out, info = _append(sample_images[:2], tmp_path, layout="nup",
                            grid=(2, 1), caption=True)  # noqa: slice in body ok
        text = out[0].get_text()
        assert "img0.png" in text
        assert "img1.png" in text
        out.close()

    def test_unknown_layout_raises(self, sample_images, tmp_path):
        with pytest.raises(ComposeError):
            _append(sample_images[:1], tmp_path, layout="poster")

    def test_margins_respected(self, sample_images, tmp_path):
        out, _ = _append(sample_images[:1], tmp_path)
        box = content_box(PAPER, MARGINS, "portrait")
        # the single image must be placed inside the content box
        images = out[0].get_image_rects(out[0].get_images()[0][0])
        rect = images[0]
        assert rect.x0 >= box[0] - 0.5 and rect.y0 >= box[1] - 0.5
        assert rect.x1 <= box[2] + 0.5 and rect.y1 <= box[3] + 0.5
        out.close()
