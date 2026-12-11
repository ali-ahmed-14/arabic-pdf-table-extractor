"""End-to-end page-by-page record extraction orchestrator."""

from __future__ import annotations

import gc
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

from app.core.column_detector import ColumnDetector
from app.core.entity_filter import EntityFilter
from app.core.numbering_engine import NumberingEngine
from app.core.ocr_engine import OCREngine
from app.core.page_classifier import PageClassifier
from app.core.pdf_loader import PDFLoader
from app.core.table_detector import TableDetector
from app.models.extraction_result import (
    ExtractionResult,
    ExtractionSettings,
    ExtractionStats,
    PDFAnalysisResult,
    PageAnalysis,
)
from app.models.record import ExtractedRecord
from app.models.table import BBox, ColumnInfo, DetectedTable
from app.utils.logger import get_logger

logger = get_logger("record_extractor")


class RecordExtractor:
    """Extracts and filters entity records across text, scanned, and mixed PDFs."""

    def __init__(
        self,
        classifier: Optional[PageClassifier] = None,
        table_detector: Optional[TableDetector] = None,
        ocr_engine: Optional[OCREngine] = None,
        column_detector: Optional[ColumnDetector] = None,
        entity_filter: Optional[EntityFilter] = None,
        numbering_engine: Optional[NumberingEngine] = None,
    ) -> None:
        self.classifier = classifier or PageClassifier()
        self.column_detector = column_detector or ColumnDetector()
        self.table_detector = table_detector or TableDetector(self.column_detector)
        self.ocr_engine = ocr_engine or OCREngine(column_detector=self.column_detector)
        self.entity_filter = entity_filter or EntityFilter()
        self.numbering_engine = numbering_engine or NumberingEngine()

    def extract(
        self,
        pdf_path: str | Path,
        settings: ExtractionSettings,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> ExtractionResult:
        """Process a PDF page-by-page, filtering records strictly by Entity column."""
        t0 = time.perf_counter()
        path = Path(pdf_path)
        stats = ExtractionStats()
        errors: List[str] = []
        pages_meta: List[PageAnalysis] = []
        records: List[ExtractedRecord] = []
        seen_keys: Set[Tuple[int, str, str, str]] = set()

        carried_columns: Optional[List[ColumnInfo]] = None
        last_header_bbox: Optional[BBox] = None
        last_header_page: int = 0
        master_column_names: List[str] = []
        cancelled = False

        ocr_status = self.ocr_engine.check_status(settings.tesseract_path)

        with PDFLoader(path) as loader:
            total_pages = loader.page_count
            for page_idx in range(total_pages):
                if cancel_check and cancel_check():
                    cancelled = True
                    errors.append("تم إيقاف عملية الاستخراج بناءً على طلب المستخدم.")
                    logger.info("تم إلغاء الاستخراج من قبل المستخدم.")
                    break

                try:
                    fitz_page = loader.fitz_doc[page_idx]
                    pa = self.classifier.classify_page(fitz_page, page_idx)
                    pages_meta.append(pa)
                    stats.pages_scanned += 1

                    if pa.page_type == "text":
                        stats.text_pages += 1
                    elif pa.page_type == "scanned":
                        stats.scanned_pages += 1
                    elif pa.page_type == "mixed":
                        stats.mixed_pages += 1

                    tables: List[DetectedTable] = []

                    # 1. Text extraction first on text/mixed pages (avoid unnecessary OCR)
                    if pa.page_type in ("text", "mixed"):
                        tables = self.table_detector.detect_tables_on_page(
                            fitz_page=fitz_page,
                            plumber_page=None,
                            page_num=page_idx,
                            carried_columns=carried_columns,
                            plumber_page_getter=lambda p_i=page_idx: (
                                loader.plumber_doc.pages[p_i]
                                if loader.plumber_doc and p_i < len(loader.plumber_doc.pages)
                                else None
                            ),
                        )

                    # 2. OCR fallback for scanned pages or mixed/text pages where table detection failed
                    needs_ocr = (
                        pa.page_type == "scanned"
                        or (pa.page_type == "mixed" and not any(t.rows for t in tables))
                    )
                    if needs_ocr:
                        if not settings.ocr_enabled:
                            msg = f"الصفحة {page_idx + 1} مصورة لكن خيار OCR معطل في الإعدادات."
                            errors.append(msg)
                            logger.warning(msg)
                        elif not ocr_status.available:
                            stats.ocr_errors += 1
                            msg = f"الصفحة {page_idx + 1} مصورة: {ocr_status.error_message}"
                            if msg not in errors:
                                errors.append(msg)
                            logger.warning(msg)
                        else:
                            rgb_img = loader.render_page_rgb(page_idx, dpi=settings.dpi)
                            try:
                                ocr_table, ocr_err = self.ocr_engine.extract_table_from_image(
                                    rgb_image=rgb_img,
                                    page_num=page_idx,
                                    page_width_pts=pa.width,
                                    page_height_pts=pa.height,
                                    settings=settings,
                                    carried_columns=carried_columns,
                                )
                                if ocr_err:
                                    stats.ocr_errors += 1
                                    errors.append(f"الصفحة {page_idx + 1}: {ocr_err}")
                                elif ocr_table is not None:
                                    tables = [ocr_table]
                            finally:
                                del rgb_img
                                gc.collect()

                    # 3. Process detected tables & filter records by Entity column
                    for tbl in tables:
                        if tbl.columns:
                            carried_columns = tbl.columns
                        if tbl.header_row is not None:
                            last_header_bbox = tbl.header_row.bbox
                            last_header_page = page_idx

                        cols = tbl.columns or carried_columns or []
                        if not cols:
                            continue

                        if not master_column_names or (
                            not records and any(c.role == "entity" for c in cols)
                        ):
                            master_column_names = [c.name for c in cols]

                        entity_col_idx = self.column_detector.find_entity_column_index(
                            cols, settings.search_column
                        )
                        if entity_col_idx is None:
                            logger.warning(
                                f"لم يتم التعرف على عمود الجهة في الصفحة {page_idx + 1}."
                            )
                            continue
                        serial_col_idx = self.column_detector.find_serial_column_index(cols)

                        for row in tbl.rows:
                            stats.total_rows_discovered += 1
                            entity_val = row.get_cell_text(entity_col_idx).strip()
                            decision = self.entity_filter.match(
                                entity_cell_text=entity_val,
                                target_entity=settings.target_entity,
                                mode=settings.match_mode,
                                fuzzy_threshold=settings.fuzzy_threshold,
                            )
                            if not decision.matched:
                                continue

                            orig_serial = (
                                row.get_cell_text(serial_col_idx).strip()
                                if serial_col_idx is not None
                                else ""
                            )
                            cells_dict: Dict[str, str] = {}
                            raw_list: List[str] = []
                            col_names: List[str] = []
                            for col in cols:
                                val = row.get_cell_text(col.index).strip()
                                cells_dict[col.name] = val
                                raw_list.append(val)
                                col_names.append(col.name)

                            # Deduplicate within the same page/row content
                            dedup_key = (
                                page_idx,
                                orig_serial,
                                entity_val,
                                "|".join(raw_list[:4]),
                            )
                            if dedup_key in seen_keys:
                                continue
                            seen_keys.add(dedup_key)

                            review_reasons: List[str] = []
                            if decision.needs_review and decision.review_reason:
                                review_reasons.append(decision.review_reason)
                            if (
                                row.ocr_confidence is not None
                                and row.ocr_confidence < settings.min_ocr_confidence
                            ):
                                review_reasons.append(
                                    f"ثقة OCR منخفضة ({row.ocr_confidence:.1f}% < {settings.min_ocr_confidence:.0f}%)"
                                )

                            rec = ExtractedRecord(
                                record_id=f"p{page_idx + 1}_r{row.row_index}_{len(records) + 1}",
                                new_serial=None,
                                original_serial=orig_serial,
                                source_page=page_idx,
                                source_row_index=row.row_index,
                                row_bbox=row.bbox,
                                header_bbox=last_header_bbox,
                                header_page=last_header_page,
                                page_width=tbl.page_width,
                                page_height=tbl.page_height,
                                cells=cells_dict,
                                raw_cells=raw_list,
                                column_names=col_names,
                                entity_value=entity_val,
                                matched=True,
                                match_mode=decision.match_mode,
                                match_score=decision.score,
                                ocr_confidence=row.ocr_confidence,
                                source_type=row.source_type,
                                needs_review=bool(review_reasons),
                                review_reasons=review_reasons,
                                included=True,
                            )
                            records.append(rec)

                except Exception as exc:
                    err_msg = f"خطأ أثناء معالجة الصفحة {page_idx + 1}: {exc}"
                    errors.append(err_msg)
                    logger.exception(err_msg)

                if progress_cb:
                    pct = int(((page_idx + 1) / max(1, total_pages)) * 100)
                    progress_cb(
                        pct,
                        f"تم فحص الصفحة {page_idx + 1} من {total_pages} | السجلات المطابقة: {len(records)}",
                    )

        # Assign initial sequential numbering 1..N
        if settings.numbering.enabled:
            self.numbering_engine.assign_serials(
                records, start_from=settings.numbering.start_from
            )

        stats.matched_records = len(records)
        stats.excluded_records = sum(1 for r in records if not r.included)
        stats.needs_review_count = sum(1 for r in records if r.needs_review)
        stats.processing_seconds = round(time.perf_counter() - t0, 2)

        analysis = PDFAnalysisResult(
            file_path=str(path),
            file_name=path.name,
            total_pages=len(pages_meta),
            pdf_type=(
                "text"
                if stats.scanned_pages == 0 and stats.mixed_pages == 0 and stats.text_pages > 0
                else (
                    "scanned"
                    if stats.text_pages == 0 and stats.mixed_pages == 0 and stats.scanned_pages > 0
                    else "mixed"
                )
            ),
            text_pages=stats.text_pages,
            scanned_pages=stats.scanned_pages,
            mixed_pages=stats.mixed_pages,
            empty_pages=sum(1 for p in pages_meta if p.page_type == "empty"),
            detected_columns=carried_columns or [],
            pages=pages_meta,
            tesseract_ready=ocr_status.available and ocr_status.has_ara,
            warnings=list(errors),
        )

        logger.info(
            f"اكتمل الاستخراج: {len(records)} سجل مطابق من أصل {stats.total_rows_discovered} صف خلال {stats.processing_seconds}ث."
        )
        return ExtractionResult(
            source_pdf=str(path),
            target_entity=settings.target_entity,
            analysis=analysis,
            records=records,
            column_names=master_column_names,
            stats=stats,
            errors=errors,
            cancelled=cancelled,
        )
