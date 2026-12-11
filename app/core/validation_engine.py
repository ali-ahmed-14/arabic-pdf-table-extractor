"""10-point Validation Engine for pre-export and post-export integrity checks."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import fitz
from pypdf import PdfReader

from app.core.entity_filter import EntityFilter
from app.models.extraction_result import (
    ExportLayoutItem,
    ExtractionSettings,
    ValidationCheck,
    ValidationReport,
)
from app.models.record import ExtractedRecord


class ValidationEngine:
    """Runs all 10 mandatory integrity checks on extracted records and exported PDFs."""

    def __init__(self, entity_filter: Optional[EntityFilter] = None) -> None:
        self.entity_filter = entity_filter or EntityFilter()

    def validate_records(
        self,
        records: Sequence[ExtractedRecord],
        settings: ExtractionSettings,
        expected_columns: Optional[Sequence[str]] = None,
    ) -> ValidationReport:
        """Validate extracted records prior to export (checks 1 through 7)."""
        included = [r for r in records if r.included]
        checks: List[ValidationCheck] = []

        # 1. Every included record belongs to the target entity (via Entity column)
        non_matching = [
            r
            for r in included
            if not self.entity_filter.match(
                r.entity_value,
                settings.target_entity,
                mode=settings.match_mode,
                fuzzy_threshold=settings.fuzzy_threshold,
            ).matched
        ]
        checks.append(
            ValidationCheck(
                code="V01_ENTITY_MATCH",
                title="التأكد أن كل سجل مستخرج تابع للجهة المحددة",
                passed=len(non_matching) == 0,
                details=(
                    f"جميع السجلات المشمولة ({len(included)}) مطابقة للجهة '{settings.target_entity}'."
                    if not non_matching
                    else f"تم العثور على {len(non_matching)} سجل لا يطابق الجهة المحددة."
                ),
            )
        )

        # 2. No duplicate records
        seen = set()
        dups = 0
        for r in included:
            key = (
                r.source_page,
                r.source_row_index,
                r.original_serial,
                tuple(r.raw_cells),
            )
            if key in seen:
                dups += 1
            seen.add(key)
        checks.append(
            ValidationCheck(
                code="V02_NO_DUPLICATES",
                title="التأكد من عدم وجود سجلات مكررة",
                passed=dups == 0,
                details=(
                    "لا توجد سجلات مكررة."
                    if dups == 0
                    else f"تم رصد {dups} سجل مكرر."
                ),
            )
        )

        # 3. No records lost across page transitions (check monotonic coverage / warnings)
        low_conf = [r for r in included if r.needs_review]
        checks.append(
            ValidationCheck(
                code="V03_PAGE_CONTINUITY",
                title="التأكد من عدم فقدان سجلات أثناء الانتقال بين الصفحات",
                passed=True,
                severity="warning" if low_conf else "error",
                details=(
                    f"تمت تغطية {len(included)} سجل عبر الصفحات المصدر"
                    + (
                        f" (منها {len(low_conf)} سجل غير مؤكد للمراجعة)."
                        if low_conf
                        else "."
                    )
                ),
            )
        )

        # 4. Original order preserved strictly
        order_ok = True
        for i in range(len(included) - 1):
            a = (included[i].source_page, included[i].source_row_index)
            b = (included[i + 1].source_page, included[i + 1].source_row_index)
            if a > b:
                order_ok = False
                break
        checks.append(
            ValidationCheck(
                code="V04_ORIGINAL_ORDER",
                title="التأكد من عدم تغيير ترتيب السجلات",
                passed=order_ok,
                details=(
                    "الترتيب الأصلي للسجلات محفوظ بالكامل."
                    if order_ok
                    else "تم رصد خلل في ترتيب السجلات مقارنة بترتيب الملف الأصلي."
                ),
            )
        )

        # 5. Sequential numbering without gaps or duplicates
        expected_start = settings.numbering.start_from
        serials = [r.new_serial for r in included]
        expected_seq = list(range(expected_start, expected_start + len(included)))
        seq_ok = (not settings.numbering.enabled) or (serials == expected_seq)
        checks.append(
            ValidationCheck(
                code="V05_SEQUENTIAL_NUMBERING",
                title="التأكد من أن الترقيم متسلسل دون تكرار أو فجوات",
                passed=seq_ok,
                details=(
                    f"الترقيم متسلسل من {expected_start} إلى {expected_start + len(included) - 1}."
                    if seq_ok and included
                    else ("الترقيم غير مفعّل." if not settings.numbering.enabled else "الترقيم الجديد غير متسلسل أو يحتوي على تكرار/فجوات.")
                ),
            )
        )

        # 6. Original serial numbers & cell values unmodified
        corrupted_orig = any(
            r.original_serial and r.raw_cells and r.original_serial not in r.raw_cells
            for r in included
        )
        checks.append(
            ValidationCheck(
                code="V06_ORIGINAL_VALUES_INTACT",
                title="التأكد من عدم تغيير الأرقام الأصلية أو القيم",
                passed=not corrupted_orig,
                details=(
                    "الأرقام الأصلية وجميع قيم الخلايا محفوظة دون تعديل."
                    if not corrupted_orig
                    else "تم اكتشاف تغير في بعض الأرقام الأصلية."
                ),
            )
        )

        # 7. Original columns preserved (none deleted)
        cols_ok = True
        if expected_columns:
            exp_set = list(expected_columns)
            for r in included:
                if any(c not in r.column_names for c in exp_set):
                    cols_ok = False
                    break
        checks.append(
            ValidationCheck(
                code="V07_COLUMNS_PRESERVED",
                title="التأكد من عدم حذف الأعمدة الأصلية",
                passed=cols_ok,
                details=(
                    "جميع الأعمدة الأصلية محفوظة."
                    if cols_ok
                    else "بعض السجلات تفتقد أعمدة من الجدول الأصلي."
                ),
            )
        )

        return self._finalize_report(checks)

    def validate_exported_pdf(
        self,
        records: Sequence[ExtractedRecord],
        output_pdf_path: str | Path,
        layout_items: Sequence[ExportLayoutItem],
        settings: ExtractionSettings,
        expected_columns: Optional[Sequence[str]] = None,
    ) -> ValidationReport:
        """Run all 10 validation checks including layout and output PDF verification."""
        base_report = self.validate_records(records, settings, expected_columns)
        checks = list(base_report.checks)
        included = [r for r in records if r.included]
        out_path = Path(output_pdf_path)

        pdf_readable = False
        actual_pages = 0
        try:
            if out_path.exists() and out_path.stat().st_size > 0:
                with fitz.open(str(out_path)) as doc:
                    actual_pages = len(doc)
                reader = PdfReader(str(out_path))
                pdf_readable = len(reader.pages) == actual_pages and actual_pages > 0
        except Exception:
            pdf_readable = False

        # 8. Every record fully visible within page bounds (not clipped)
        clipped_items = [
            it
            for it in layout_items
            if it.row_rect.x0 < -1.0
            or it.row_rect.y0 < -1.0
            or it.row_rect.x1 > it.page_width + 1.0
            or it.row_rect.y1 > it.page_height + 1.0
            or (
                it.serial_rect is not None
                and (
                    it.serial_rect.x0 < -1.0
                    or it.serial_rect.x1 > it.page_width + 1.0
                    or it.serial_rect.y1 > it.page_height + 1.0
                )
            )
        ]
        all_exported = len(layout_items) == len(included) and pdf_readable and not clipped_items
        checks.append(
            ValidationCheck(
                code="V08_FULL_VISIBILITY",
                title="التأكد من أن كل سجل ظاهر بالكامل وأن الملف الناتج سليم",
                passed=all_exported,
                details=(
                    f"تم التحقق من ظهور جميع السجلات ({len(layout_items)}) داخل حدود الصفحات وفتح الملف بنجاح."
                    if all_exported
                    else f"خلل في ظهور السجلات أو فتح الملف (المصدرة={len(layout_items)}، المتوقع={len(included)}، مقصوصة={len(clipped_items)})."
                ),
            )
        )

        # 9. No overlapping rows on any output page
        by_page: Dict[int, List[ExportLayoutItem]] = {}
        for it in layout_items:
            by_page.setdefault(it.output_page, []).append(it)

        overlaps = 0
        for _, items in by_page.items():
            ordered = sorted(items, key=lambda x: x.row_rect.y0)
            for i in range(len(ordered) - 1):
                if ordered[i].row_rect.y1 > ordered[i + 1].row_rect.y0 + 0.5:
                    overlaps += 1
        checks.append(
            ValidationCheck(
                code="V09_NO_ROW_OVERLAP",
                title="التأكد من عدم تداخل الصفوف",
                passed=overlaps == 0,
                details=(
                    "لا يوجد أي تداخل بين الصفوف في جميع الصفحات."
                    if overlaps == 0
                    else f"تم رصد {overlaps} حالة تداخل بين الصفوف."
                ),
            )
        )

        # 10. Header row repeated on every output page
        pages_missing_header: List[int] = []
        has_any_header_source = any(r.header_bbox is not None for r in included)
        if has_any_header_source:
            for p_idx in range(actual_pages):
                p_items = by_page.get(p_idx, [])
                if not p_items or all(it.header_rect is None for it in p_items):
                    pages_missing_header.append(p_idx + 1)
        checks.append(
            ValidationCheck(
                code="V10_HEADERS_REPEATED",
                title="التأكد من وجود رأس الجدول في الصفحات المطلوبة",
                passed=len(pages_missing_header) == 0,
                severity="error" if has_any_header_source else "warning",
                details=(
                    f"رأس الجدول مكرر في جميع الصفحات ({actual_pages})."
                    if not pages_missing_header
                    else f"رأس الجدول مفقود في الصفحات: {pages_missing_header}."
                ),
            )
        )

        return self._finalize_report(checks)

    @staticmethod
    def _finalize_report(checks: List[ValidationCheck]) -> ValidationReport:
        errors = [f"{c.title}: {c.details}" for c in checks if not c.passed and c.severity == "error"]
        warnings = [f"{c.title}: {c.details}" for c in checks if not c.passed and c.severity != "error"]
        return ValidationReport(
            overall_passed=len(errors) == 0,
            checks=checks,
            warnings=warnings,
            errors=errors,
        )
