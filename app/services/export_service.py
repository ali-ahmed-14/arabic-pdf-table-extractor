"""Export service for generating the output PDF, optional UTF-8 BOM CSV, and validation."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path
from typing import Callable, Optional

from app.core.pdf_exporter import PDFExporter
from app.core.validation_engine import ValidationEngine
from app.models.extraction_result import (
    ExportResult,
    ExtractionResult,
    ExtractionSettings,
)
from app.utils.file_manager import FileManager
from app.utils.logger import get_logger
from app.utils.resource_paths import get_writable_dir

logger = get_logger("export_service")


class ExportService:
    """Orchestrates PDF creation, optional CSV export, and post-export validation."""

    def __init__(self) -> None:
        self.exporter = PDFExporter()
        self.validator = ValidationEngine()

    @staticmethod
    def default_filename() -> str:
        """Return default output filename: Dhamar_Records_YYYY-MM-DD.pdf."""
        return f"Dhamar_Records_{date.today().isoformat()}.pdf"

    @staticmethod
    def default_output_dir(settings: ExtractionSettings) -> Path:
        configured = settings.export.default_output_dir.strip()
        if configured and Path(configured).is_absolute():
            p = Path(configured)
            p.mkdir(parents=True, exist_ok=True)
            return p
        return get_writable_dir(configured or "output")

    @staticmethod
    def estimate_output_pages(result: ExtractionResult) -> int:
        """Estimate output PDF page count based on included row heights."""
        included = [r for r in result.records if r.included]
        if not included:
            return 0
        usable_h = (included[0].page_height or 842.0) - 90.0
        avg_row_h = sum(max(14.0, r.row_bbox.height) for r in included) / len(included)
        rows_per_page = max(1, int(usable_h // max(14.0, avg_row_h)))
        return (len(included) + rows_per_page - 1) // rows_per_page

    def export(
        self,
        extraction_result: ExtractionResult,
        output_pdf_path: str | Path,
        settings: ExtractionSettings,
        export_csv: bool = False,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> ExportResult:
        """Export PDF (mandatory primary output), optional CSV, and validate PDF."""
        safe_pdf_path = FileManager.ensure_distinct_output_path(
            Path(extraction_result.source_pdf), Path(output_pdf_path)
        )
        pdf_res = self.exporter.export(
            source_pdf=extraction_result.source_pdf,
            records=extraction_result.records,
            output_pdf=safe_pdf_path,
            settings=settings,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )
        if not pdf_res.success:
            return pdf_res

        if export_csv:
            csv_path = safe_pdf_path.with_suffix(".csv")
            self.export_csv_report(extraction_result, csv_path, settings)
            pdf_res.output_csv_path = str(csv_path)

        pdf_res.validation_report = self.validator.validate_exported_pdf(
            records=extraction_result.records,
            output_pdf_path=safe_pdf_path,
            layout_items=pdf_res.layout_items,
            settings=settings,
            expected_columns=extraction_result.column_names,
        )
        extraction_result.validation = pdf_res.validation_report
        return pdf_res

    def export_csv_report(
        self,
        extraction_result: ExtractionResult,
        csv_path: str | Path,
        settings: ExtractionSettings,
    ) -> Path:
        """Export included records to UTF-8 BOM CSV compatible with Arabic Excel."""
        path = Path(csv_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        included = [r for r in extraction_result.records if r.included]

        col_names = list(extraction_result.column_names)
        if not col_names and included:
            col_names = list(included[0].column_names)

        serial_header = settings.numbering.header_text or "التسلسل الجديد"
        headers = [serial_header] + col_names + ["رقم الصفحة المصدر", "درجة ثقة OCR", "حالة المطابقة"]

        # UTF-8 with BOM (utf-8-sig) ensures Excel renders Arabic properly
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for rec in included:
                row = [rec.new_serial if rec.new_serial is not None else ""]
                for col in col_names:
                    row.append(rec.cells.get(col, ""))
                row.append(rec.display_page)
                row.append(
                    f"{rec.ocr_confidence:.1f}%"
                    if rec.ocr_confidence is not None
                    else "نص أصلي"
                )
                row.append(
                    "يحتاج مراجعة" if rec.needs_review else "مؤكد"
                )
                writer.writerow(row)

        logger.info(f"تم تصدير تقرير CSV بترميز UTF-8 BOM إلى {path}")
        return path
