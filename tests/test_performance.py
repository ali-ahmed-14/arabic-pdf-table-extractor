"""Performance and cooperative cancellation tests on small, medium, and large PDFs."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.record_extractor import RecordExtractor
from app.models.extraction_result import ExtractionSettings
from tests.conftest import SYNTHETIC_ROWS_RTL, build_text_table_pdf


def _generate_rows(total_rows: int):
    rows = []
    for i in range(total_rows):
        base = SYNTHETIC_ROWS_RTL[i % len(SYNTHETIC_ROWS_RTL)]
        rows.append([str(i + 1), str(50000 + i), f"{base[2]} {i + 1}", base[3], base[4], base[5]])
    return rows


def test_small_medium_large_extraction_and_cancel(tmp_path: Path):
    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    extractor = RecordExtractor()

    # Small (20 rows)
    small_pdf = build_text_table_pdf(tmp_path / "small.pdf", _generate_rows(20))
    res_small = extractor.extract(small_pdf, settings)
    assert len(res_small.records) == 10  # 5/10 ratio

    # Medium (150 rows)
    med_pdf = build_text_table_pdf(tmp_path / "medium.pdf", _generate_rows(150))
    res_med = extractor.extract(med_pdf, settings)
    assert len(res_med.records) == 75

    # Large (500 rows across ~20+ pages)
    large_pdf = build_text_table_pdf(tmp_path / "large.pdf", _generate_rows(500))
    res_large = extractor.extract(large_pdf, settings)
    assert len(res_large.records) == 250
    assert res_large.stats.processing_seconds < 60.0

    # Safe mid-run cancellation after 2 pages
    pages_seen = 0

    def cancel_after_two() -> bool:
        nonlocal pages_seen
        pages_seen += 1
        return pages_seen > 2

    res_cancelled = extractor.extract(large_pdf, settings, cancel_check=cancel_after_two)
    assert res_cancelled.cancelled is True
    assert len(res_cancelled.records) < 250
