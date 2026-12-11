"""Reporting service for generating Arabic extraction & validation summaries."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

from app.models.extraction_result import ExportResult, ExtractionResult


class ReportService:
    """Formats structured Arabic summary reports for the UI and text export."""

    @staticmethod
    def build_summary_dict(
        extraction: ExtractionResult, export_res: ExportResult | None = None
    ) -> Dict[str, object]:
        stats = extraction.stats
        included_count = sum(1 for r in extraction.records if r.included)
        excluded_count = sum(1 for r in extraction.records if not r.included)
        needs_review = sum(1 for r in extraction.records if r.included and r.needs_review)

        return {
            "pages_scanned": stats.pages_scanned,
            "text_pages": stats.text_pages,
            "scanned_pages": stats.scanned_pages,
            "mixed_pages": stats.mixed_pages,
            "total_rows_discovered": stats.total_rows_discovered,
            "matched_records": included_count,
            "excluded_records": excluded_count,
            "needs_review_count": needs_review,
            "ocr_errors": stats.ocr_errors,
            "processing_seconds": stats.processing_seconds,
            "output_pdf_path": export_res.output_pdf_path if export_res else "",
            "total_output_pages": export_res.total_output_pages if export_res else 0,
        }

    @staticmethod
    def render_text_report(
        extraction: ExtractionResult, export_res: ExportResult | None = None
    ) -> str:
        s = ReportService.build_summary_dict(extraction, export_res)
        lines = [
            "=== تقرير استخراج السجلات — Dhamar PDF Records Extractor ===",
            f"الملف المصدر: {extraction.source_pdf}",
            f"الجهة المستهدفة: {extraction.target_entity}",
            "",
            f"عدد الصفحات المفحوصة: {s['pages_scanned']}",
            f"عدد الصفحات النصية: {s['text_pages']}",
            f"عدد الصفحات المصورة: {s['scanned_pages']}",
            f"عدد الصفحات المختلطة: {s['mixed_pages']}",
            f"إجمالي الصفوف المكتشفة: {s['total_rows_discovered']}",
            f"عدد السجلات المطابقة (المشمولة): {s['matched_records']}",
            f"عدد السجلات المستبعدة: {s['excluded_records']}",
            f"عدد السجلات التي تحتاج مراجعة: {s['needs_review_count']}",
            f"عدد أخطاء OCR: {s['ocr_errors']}",
            f"زمن المعالجة: {s['processing_seconds']} ثانية",
        ]
        if export_res and export_res.success:
            lines.extend(
                [
                    "",
                    f"ملف PDF الناتج: {export_res.output_pdf_path}",
                    f"عدد صفحات الملف الناتج: {export_res.total_output_pages}",
                ]
            )
            if export_res.output_csv_path:
                lines.append(f"ملف CSV المرفق: {export_res.output_csv_path}")

        if extraction.validation:
            lines.extend(["", "--- نتائج التحقق (Validation Engine) ---"])
            for chk in extraction.validation.checks:
                mark = "ناجح" if chk.passed else ("تحذير" if chk.severity == "warning" else "فشل")
                lines.append(f"[{mark}] {chk.title}: {chk.details}")

        if extraction.errors:
            lines.extend(["", "--- الملاحظات والأخطاء ---"])
            lines.extend(f"- {e}" for e in extraction.errors)

        return "\n".join(lines)

    @staticmethod
    def save_text_report(
        extraction: ExtractionResult,
        target_path: str | Path,
        export_res: ExportResult | None = None,
    ) -> Path:
        path = Path(target_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            ReportService.render_text_report(extraction, export_res),
            encoding="utf-8-sig",
        )
        return path
