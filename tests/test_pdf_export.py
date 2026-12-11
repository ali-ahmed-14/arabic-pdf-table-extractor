"""Tests for original-layout PDF export and UTF-8 BOM CSV output."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import fitz
from pypdf import PdfReader

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.record_extractor import RecordExtractor
from app.models.extraction_result import ExtractionSettings
from app.services.export_service import ExportService
from app.utils.arabic_text import decode_pdf_arabic_text


def test_pdf_export_preserves_rows_and_repeats_headers(
    multipage_text_pdf_path: Path, tmp_path: Path
):
    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    extractor = RecordExtractor()
    ext_res = extractor.extract(multipage_text_pdf_path, settings)
    assert len(ext_res.records) >= 15

    out_pdf = tmp_path / "Dhamar_Records_test.pdf"
    export_svc = ExportService()
    exp_res = export_svc.export(
        ext_res,
        out_pdf,
        settings,
        export_csv=True,
    )

    assert exp_res.success
    assert out_pdf.exists()
    assert exp_res.exported_count == len(ext_res.records)
    assert exp_res.total_output_pages >= 1
    assert exp_res.validation_report is not None
    assert exp_res.validation_report.overall_passed

    # Verify generated PDF opens cleanly in both PyMuPDF and pypdf
    reader = PdfReader(str(out_pdf))
    assert len(reader.pages) == exp_res.total_output_pages

    with fitz.open(str(out_pdf)) as doc:
        assert len(doc) == exp_res.total_output_pages
        full_text = "\n".join(decode_pdf_arabic_text(p.get_text("text")) for p in doc)
        # New numbering header & sequential numbers present
        assert "التسلسل" in full_text
        assert "1" in full_text
        assert str(exp_res.exported_count) in full_text
        # Original records preserved
        assert "1001" in full_text

    # Verify UTF-8 BOM CSV output
    csv_path = Path(exp_res.output_csv_path)
    assert csv_path.exists()
    raw_bytes = csv_path.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert len(rows) == exp_res.exported_count + 1
    assert rows[0][0] == "التسلسل الجديد"
