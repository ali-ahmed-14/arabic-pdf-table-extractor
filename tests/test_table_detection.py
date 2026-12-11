"""Tests for PDF classification, table detection, and entity-column isolation."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.pdf_analyzer import PDFAnalyzer
from app.core.record_extractor import RecordExtractor
from app.models.extraction_result import ExtractionSettings


def test_text_pdf_extraction_excludes_name_trap(text_pdf_path: Path):
    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    extractor = RecordExtractor()
    res = extractor.extract(text_pdf_path, settings)

    assert not res.cancelled
    assert res.analysis is not None
    assert res.analysis.pdf_type == "text"

    # Expected matches from SYNTHETIC_ROWS_RTL: 101, 103, 105, 107, 109 (5 rows)
    # Row 104 has "ذمار علي حسن" in Name column and "مكتب التربية (إب)" in Entity -> MUST NOT match
    orig_serials = [r.original_serial for r in res.records]
    assert orig_serials == ["101", "103", "105", "107", "109"]
    assert [r.new_serial for r in res.records] == [1, 2, 3, 4, 5]


def test_multipage_table_continuation_preserves_order(multipage_text_pdf_path: Path):
    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    extractor = RecordExtractor()
    res = extractor.extract(multipage_text_pdf_path, settings)

    assert res.analysis is not None
    assert res.analysis.total_pages >= 2
    assert len(res.records) > 10
    # Strict monotonic order across pages
    keys = [(r.source_page, r.source_row_index) for r in res.records]
    assert keys == sorted(keys)
    assert [r.new_serial for r in res.records] == list(range(1, len(res.records) + 1))


def test_borderless_coordinate_table_detection(borderless_pdf_path: Path):
    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    extractor = RecordExtractor()
    res = extractor.extract(borderless_pdf_path, settings)

    orig_serials = [r.original_serial for r in res.records]
    assert orig_serials == ["1", "3"]


def test_mixed_pdf_analysis_detects_text_and_scanned_pages(mixed_pdf_path: Path):
    analyzer = PDFAnalyzer()
    analysis = analyzer.analyze(mixed_pdf_path, tesseract_ready=True)
    assert analysis.pdf_type == "mixed"
    assert analysis.text_pages >= 1
    assert analysis.scanned_pages >= 1


def test_table_with_merged_title_banner_row_extracts_correctly(tmp_path: Path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    from tests.conftest import STANDARD_HEADERS_RTL, SYNTHETIC_ROWS_RTL, _register_test_font, _shape_row_cells
    from app.utils.arabic_text import shape_arabic_for_pdf

    font_name = _register_test_font()
    pdf_path = tmp_path / "banner_table.pdf"
    doc = SimpleDocTemplate(str(pdf_path), pagesize=landscape(A4))
    banner_row = [shape_arabic_for_pdf("كشف تجريبي للمحالين"), "", "", "", "", ""]
    data = [banner_row, _shape_row_cells(STANDARD_HEADERS_RTL)] + [
        _shape_row_cells(r) for r in SYNTHETIC_ROWS_RTL[:5]
    ]
    tbl = Table(data, colWidths=[75, 95, 195, 165, 85, 45])
    tbl.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (-1, 0)),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("GRID", (0, 0), (-1, -1), 0.7, colors.black),
            ]
        )
    )
    doc.build([tbl])

    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    res = RecordExtractor().extract(pdf_path, settings)
    assert [r.original_serial for r in res.records] == ["101", "103", "105"]
