"""Tests for OCREngine, Tesseract status diagnostics, and scanned PDF extraction."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.image_preprocessor import ImagePreprocessor
from app.core.ocr_engine import OCREngine
from app.core.pdf_loader import PDFLoader
from app.core.record_extractor import RecordExtractor
from app.models.extraction_result import ExtractionSettings


def test_missing_tesseract_path_does_not_crash():
    engine = OCREngine()
    status = engine.check_status(r"C:\non_existent_dir_12345\tesseract.exe")
    # If system tesseract exists, discover_tesseract falls back gracefully; test explicit discover
    assert isinstance(status.available, bool)
    if not status.available:
        assert status.error_message != ""
        assert status.install_instructions != ""


def test_image_preprocessor_detects_scanned_table_grid(scanned_pdf_path: Path):
    pre = ImagePreprocessor()
    with PDFLoader(scanned_pdf_path) as loader:
        rgb = loader.render_page_rgb(0, dpi=200)
    gray, binary = pre.preprocess(rgb)
    assert gray.ndim == 2
    grid = pre.detect_table_grid(binary)
    assert grid is not None
    assert len(grid.row_bands) >= 3
    assert len(grid.col_bands_rtl) >= 4


def test_scanned_pdf_ocr_extraction(scanned_pdf_path: Path):
    engine = OCREngine()
    status = engine.check_status()
    if not status.available:
        import pytest
        pytest.skip("Tesseract غير مثبت في البيئة.")

    settings = ExtractionSettings(
        target_entity="Dhamar",
        match_mode="contains",
        ocr_enabled=True,
        ocr_lang="eng",
        dpi=200,
    )
    extractor = RecordExtractor(ocr_engine=engine)
    res = extractor.extract(scanned_pdf_path, settings)

    assert res.analysis is not None
    assert res.analysis.pdf_type == "scanned"
    # Rows 1 (Health Office (Dhamar)) and 3 (Finance Office (Dhamar)); row 2 has Dhamar only in Name
    orig = [r.original_serial for r in res.records]
    assert "1" in orig
    assert "3" in orig
    assert "2" not in orig
    assert all(r.ocr_confidence is not None for r in res.records)


def test_scanned_arabic_pdf_ocr_extraction(fixtures_dir: Path):
    from tests.conftest import build_text_table_pdf, rasterize_pdf_to_scanned

    engine = OCREngine()
    status = engine.check_status()
    if not (status.available and status.has_ara):
        import pytest
        pytest.skip("Tesseract أو بيانات العربية غير متوفرة.")

    src = build_text_table_pdf(
        fixtures_dir / "ara_scan_src.pdf",
        [
            ["1", "5001", "سالم عبدالله", "مكتب الصحة (ذمار)", "2020-01-01", "80000"],
            ["2", "5002", "ذمار صالح", "مكتب التربية (إب)", "2021-01-01", "75000"],
            ["3", "5003", "أحمد ناصر", "مكتب المالية (ذمار)", "2019-01-01", "85000"],
        ],
        with_borders=True,
    )
    scanned_ara = rasterize_pdf_to_scanned(src, fixtures_dir / "ara_scanned.pdf", dpi=250)

    settings = ExtractionSettings(
        target_entity="ذمار",
        match_mode="contains",
        ocr_enabled=True,
        ocr_lang="ara+eng",
        dpi=250,
    )
    extractor = RecordExtractor(ocr_engine=engine)
    res = extractor.extract(scanned_ara, settings)

    assert res.analysis is not None
    assert res.analysis.pdf_type == "scanned"
    assert len(res.records) >= 1
    assert all(r.ocr_confidence is not None for r in res.records)

