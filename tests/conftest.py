"""Shared pytest setup for printing-helper.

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
SCRIPTS = ROOT / "skill" / "printing-helper" / "scripts"
sys.path.insert(0, str(SCRIPTS))


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Point printing-helper's data dir at a fresh temp directory."""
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
        page.insert_text((72, 100), "printing-helper test page", fontsize=12)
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
