"""Tests for the 10-point ValidationEngine (positive and negative cases)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.record_extractor import RecordExtractor
from app.core.validation_engine import ValidationEngine
from app.models.extraction_result import ExtractionSettings
from app.services.export_service import ExportService


def test_validation_passes_clean_export(text_pdf_path: Path, tmp_path: Path):
    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    ext = RecordExtractor().extract(text_pdf_path, settings)
    out_pdf = tmp_path / "validated.pdf"
    exp = ExportService().export(ext, out_pdf, settings)

    assert exp.validation_report is not None
    assert exp.validation_report.overall_passed
    assert len(exp.validation_report.checks) == 10
    assert all(c.passed for c in exp.validation_report.checks)


def test_validation_detects_broken_numbering_and_wrong_entity(text_pdf_path: Path):
    settings = ExtractionSettings(target_entity="ذمار", match_mode="contains")
    ext = RecordExtractor().extract(text_pdf_path, settings)

    # Corrupt serial numbering & entity value on first record
    ext.records[0].new_serial = 99
    ext.records[0].entity_value = "مكتب الصحة (عدن)"

    report = ValidationEngine().validate_records(ext.records, settings, ext.column_names)
    assert not report.overall_passed
    failed_codes = {c.code for c in report.checks if not c.passed}
    assert "V01_ENTITY_MATCH" in failed_codes
    assert "V05_SEQUENTIAL_NUMBERING" in failed_codes
