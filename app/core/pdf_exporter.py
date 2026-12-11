"""Original-layout PDF exporter preserving vector/image rows and adding RTL numbering."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional, Tuple

import fitz

from app.core.numbering_engine import NumberingEngine
from app.models.extraction_result import (
    ExportLayoutItem,
    ExportResult,
    ExtractionSettings,
)
from app.models.record import ExtractedRecord
from app.models.table import BBox
from app.utils.arabic_text import shape_arabic_for_pdf
from app.utils.logger import get_logger
from app.utils.resource_paths import get_resource_path

logger = get_logger("pdf_exporter")


class PDFExporter:
    """Builds a new PDF preserving original table row appearance via PyMuPDF clipping."""

    def __init__(self, numbering_engine: Optional[NumberingEngine] = None) -> None:
        self.numbering_engine = numbering_engine or NumberingEngine()

    def export(
        self,
        source_pdf: str | Path,
        records: List[ExtractedRecord],
        output_pdf: str | Path,
        settings: ExtractionSettings,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> ExportResult:
        """Create a new PDF with all included records in original order + 'التسلسل الجديد' column."""
        src_path = Path(source_pdf)
        out_path = Path(output_pdf)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        # Prevent overwriting original file
        if src_path.resolve() == out_path.resolve():
            return ExportResult(
                success=False,
                error_message="لا يمكن حفظ ملف النتائج فوق ملف المصدر الأصلي.",
            )

        included_records = [r for r in records if r.included]
        if not included_records:
            return ExportResult(
                success=False,
                error_message="لا توجد سجلات مشمولة للتصدير.",
            )

        # Ensure contiguous numbering before export
        if settings.numbering.enabled:
            self.numbering_engine.assign_serials(
                records, start_from=settings.numbering.start_from
            )

        font_regular, font_bold = self._resolve_arabic_fonts()
        num_cfg = settings.numbering
        exp_cfg = settings.export

        layout_items: List[ExportLayoutItem] = []
        src_doc: Optional[fitz.Document] = None
        out_doc: Optional[fitz.Document] = None

        try:
            src_doc = fitz.open(str(src_path))
            out_doc = fitz.open()

            margin_top = 34.0
            margin_bottom = 36.0
            margin_lr = 24.0
            add_serial_col = bool(num_cfg.enabled)
            serial_col_w = float(num_cfg.column_width) if add_serial_col else 0.0

            current_page: Optional[fitz.Page] = None
            current_y = margin_top
            page_w = 595.0
            page_h = 842.0
            scale_factor = 1.0
            table_dest_x0 = margin_lr
            table_dest_x1 = margin_lr
            serial_x0 = margin_lr
            serial_x1 = margin_lr

            total_recs = len(included_records)

            def _compute_geometry(rec: ExtractedRecord) -> Tuple[float, float, float, float, float, float, float]:
                """Compute output page width/height, uniform scale, table X bounds, and serial X bounds."""
                ref_w = rec.page_width or float(src_doc[rec.source_page].rect.width)
                ref_h = rec.page_height or float(src_doc[rec.source_page].rect.height)
                src_table_w = max(10.0, rec.row_bbox.width)

                if exp_cfg.preserve_page_size:
                    pw = ref_w
                    ph = ref_h
                    usable_w = max(100.0, pw - (2.0 * margin_lr))
                    needed_w = src_table_w + serial_col_w
                    sc = min(1.0, usable_w / needed_w) if needed_w > usable_w else 1.0
                    s_w = serial_col_w * sc
                    total_w = src_table_w * sc + s_w
                    start_x = max(margin_lr, (pw - total_w) / 2.0)
                else:
                    usable_base = max(ref_w, src_table_w + serial_col_w + (2.0 * margin_lr))
                    pw = usable_base
                    ph = ref_h
                    sc = 1.0
                    s_w = serial_col_w
                    total_w = src_table_w + s_w
                    start_x = max(margin_lr, (pw - total_w) / 2.0)

                if num_cfg.position == "left":
                    sx0 = start_x
                    sx1 = start_x + s_w
                    tx0 = sx1
                    tx1 = tx0 + src_table_w * sc
                else:
                    # RTL standard: new column on the far right of the table
                    tx0 = start_x
                    tx1 = start_x + src_table_w * sc
                    sx0 = tx1
                    sx1 = sx0 + s_w

                return pw, ph, sc, tx0, tx1, sx0, sx1

            def _start_new_page(rec: ExtractedRecord) -> Optional[BBox]:
                nonlocal current_page, current_y, page_w, page_h, scale_factor
                nonlocal table_dest_x0, table_dest_x1, serial_x0, serial_x1

                (
                    page_w,
                    page_h,
                    scale_factor,
                    table_dest_x0,
                    table_dest_x1,
                    serial_x0,
                    serial_x1,
                ) = _compute_geometry(rec)

                current_page = out_doc.new_page(width=page_w, height=page_h)
                self._register_fonts_on_page(current_page, font_regular, font_bold)
                current_y = margin_top

                # Render repeated table header at the top of every page
                header_bbox = rec.header_bbox
                if header_bbox is None:
                    return None

                hdr_h = max(14.0, header_bbox.height * scale_factor)
                src_hdr_rect = fitz.Rect(
                    header_bbox.x0,
                    header_bbox.y0,
                    header_bbox.x1,
                    header_bbox.y1,
                )
                dest_hdr_rect = fitz.Rect(
                    table_dest_x0,
                    current_y,
                    table_dest_x1,
                    current_y + hdr_h,
                )
                current_page.show_pdf_page(
                    dest_hdr_rect,
                    src_doc,
                    rec.header_page,
                    clip=src_hdr_rect,
                )

                if add_serial_col:
                    hdr_bg = (
                        self._sample_header_fill_color(
                            src_doc[rec.header_page], header_bbox
                        )
                        if exp_cfg.preserve_colors
                        else (0.90, 0.94, 0.96)
                    )
                    self._draw_serial_cell(
                        page=current_page,
                        x0=serial_x0,
                        y0=current_y,
                        x1=serial_x1,
                        y1=current_y + hdr_h,
                        text=num_cfg.header_text,
                        fill_color=hdr_bg,
                        is_header=True,
                        has_font_regular=font_regular is not None,
                        has_font_bold=font_bold is not None,
                    )

                full_hdr_bbox = BBox(
                    min(table_dest_x0, serial_x0) if add_serial_col else table_dest_x0,
                    current_y,
                    max(table_dest_x1, serial_x1) if add_serial_col else table_dest_x1,
                    current_y + hdr_h,
                )
                current_y += hdr_h
                return full_hdr_bbox

            current_header_rect: Optional[BBox] = None

            for idx, rec in enumerate(included_records):
                if cancel_check and cancel_check():
                    logger.info("تم إلغاء إنشاء ملف PDF.")
                    out_doc.close()
                    out_doc = None
                    if out_path.exists():
                        try:
                            out_path.unlink()
                        except OSError:
                            pass
                    return ExportResult(
                        success=False,
                        error_message="تم إلغاء التصدير بناءً على طلب المستخدم.",
                    )

                if current_page is None:
                    current_header_rect = _start_new_page(rec)

                row_h = max(12.0, rec.row_bbox.height * scale_factor)
                # Ensure row fits cleanly without splitting across pages
                if current_y + row_h > (page_h - margin_bottom):
                    current_header_rect = _start_new_page(rec)
                    row_h = max(12.0, rec.row_bbox.height * scale_factor)

                assert current_page is not None
                src_row_rect = fitz.Rect(
                    rec.row_bbox.x0,
                    rec.row_bbox.y0,
                    rec.row_bbox.x1,
                    rec.row_bbox.y1,
                )
                dest_row_rect = fitz.Rect(
                    table_dest_x0,
                    current_y,
                    table_dest_x1,
                    current_y + row_h,
                )
                current_page.show_pdf_page(
                    dest_row_rect,
                    src_doc,
                    rec.source_page,
                    clip=src_row_rect,
                )

                serial_bbox: Optional[BBox] = None
                if add_serial_col:
                    row_bg = (
                        self._sample_row_fill_color(
                            src_doc[rec.source_page], rec.row_bbox
                        )
                        if exp_cfg.preserve_colors
                        else (1.0, 1.0, 1.0)
                    )
                    self._draw_serial_cell(
                        page=current_page,
                        x0=serial_x0,
                        y0=current_y,
                        x1=serial_x1,
                        y1=current_y + row_h,
                        text=str(rec.new_serial if rec.new_serial is not None else idx + 1),
                        fill_color=row_bg,
                        is_header=False,
                        has_font_regular=font_regular is not None,
                        has_font_bold=font_bold is not None,
                    )
                    serial_bbox = BBox(serial_x0, current_y, serial_x1, current_y + row_h)

                layout_items.append(
                    ExportLayoutItem(
                        output_page=len(out_doc) - 1,
                        record_id=rec.record_id,
                        new_serial=rec.new_serial,
                        row_rect=BBox(
                            dest_row_rect.x0,
                            dest_row_rect.y0,
                            dest_row_rect.x1,
                            dest_row_rect.y1,
                        ),
                        serial_rect=serial_bbox,
                        header_rect=current_header_rect,
                        page_width=page_w,
                        page_height=page_h,
                    )
                )
                current_y += row_h

                if progress_cb:
                    pct = int(((idx + 1) / max(1, total_recs)) * 95)
                    progress_cb(pct, f"تصدير السجل {idx + 1} من {total_recs}...")

            # Add clean Arabic page footer on each generated page
            total_out_pages = len(out_doc)
            for p_i in range(total_out_pages):
                p = out_doc[p_i]
                footer_txt = shape_arabic_for_pdf(
                    f"صفحة {p_i + 1} من {total_out_pages} | مستخرج سجلات ذمار"
                )
                font_name = "ar_reg" if font_regular else "helv"
                footer_rect = fitz.Rect(24.0, p.rect.height - 24.0, p.rect.width - 24.0, p.rect.height - 8.0)
                p.insert_textbox(
                    footer_rect,
                    footer_txt,
                    fontsize=8.0,
                    fontname=font_name,
                    color=(0.35, 0.38, 0.42),
                    align=fitz.TEXT_ALIGN_CENTER,
                )

            out_doc.save(str(out_path), garbage=3, deflate=True)
            if progress_cb:
                progress_cb(100, "اكتمل إنشاء ملف PDF بنجاح.")

            logger.info(
                f"تم تصدير {len(included_records)} سجل إلى {out_path} ({total_out_pages} صفحة)."
            )
            return ExportResult(
                success=True,
                output_pdf_path=str(out_path),
                exported_count=len(included_records),
                total_output_pages=total_out_pages,
                layout_items=layout_items,
            )

        except Exception as exc:
            logger.exception(f"فشل تصدير PDF: {exc}")
            return ExportResult(
                success=False,
                error_message=f"حدث خطأ أثناء إنشاء ملف PDF: {exc}",
            )
        finally:
            if out_doc is not None:
                try:
                    out_doc.close()
                except Exception:
                    pass
            if src_doc is not None:
                try:
                    src_doc.close()
                except Exception:
                    pass

    @staticmethod
    def _resolve_arabic_fonts() -> Tuple[Optional[Path], Optional[Path]]:
        candidates_reg = [
            get_resource_path("assets/fonts/arial.ttf"),
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\tahoma.ttf"),
        ]
        candidates_bold = [
            get_resource_path("assets/fonts/arialbd.ttf"),
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
            Path(r"C:\Windows\Fonts\tahomabd.ttf"),
        ]
        reg = next((p for p in candidates_reg if p.exists()), None)
        bold = next((p for p in candidates_bold if p.exists()), reg)
        return reg, bold

    @staticmethod
    def _register_fonts_on_page(
        page: fitz.Page, font_regular: Optional[Path], font_bold: Optional[Path]
    ) -> None:
        if font_regular and font_regular.exists():
            page.insert_font(fontname="ar_reg", fontfile=str(font_regular))
        if font_bold and font_bold.exists():
            page.insert_font(fontname="ar_bold", fontfile=str(font_bold))

    @staticmethod
    def _draw_serial_cell(
        page: fitz.Page,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        text: str,
        fill_color: Tuple[float, float, float],
        is_header: bool,
        has_font_regular: bool,
        has_font_bold: bool,
    ) -> None:
        rect = fitz.Rect(x0, y0, x1, y1)
        shape = page.new_shape()
        shape.draw_rect(rect)
        shape.finish(
            color=(0.25, 0.28, 0.32),
            fill=fill_color,
            width=0.6,
        )
        shape.commit()

        shaped = shape_arabic_for_pdf(text)
        font_name = (
            ("ar_bold" if has_font_bold else "helv")
            if is_header
            else ("ar_reg" if has_font_regular else "helv")
        )
        cell_h = max(10.0, y1 - y0)
        fontsize = 8.5 if is_header else 9.0
        if cell_h < 18.0:
            fontsize = 7.5

        text_h = fontsize * 1.35
        v_pad = max(1.0, (cell_h - text_h) / 2.0)
        txt_rect = fitz.Rect(x0 + 2.0, y0 + v_pad, x1 - 2.0, y1 - 1.0)

        # Contrast-aware text color
        luminance = 0.299 * fill_color[0] + 0.587 * fill_color[1] + 0.114 * fill_color[2]
        txt_color = (1.0, 1.0, 1.0) if luminance < 0.45 else (0.08, 0.10, 0.12)

        rc = page.insert_textbox(
            txt_rect,
            shaped,
            fontsize=fontsize,
            fontname=font_name,
            color=txt_color,
            align=fitz.TEXT_ALIGN_CENTER,
        )
        if rc < 0 and fontsize > 6.5:
            page.insert_textbox(
                fitz.Rect(x0 + 1.0, y0 + 1.0, x1 - 1.0, y1 - 1.0),
                shaped,
                fontsize=6.5,
                fontname=font_name,
                color=txt_color,
                align=fitz.TEXT_ALIGN_CENTER,
            )

    @staticmethod
    def _sample_header_fill_color(
        src_page: fitz.Page, header_bbox: BBox
    ) -> Tuple[float, float, float]:
        """Inspect source PDF vector fills or pixel sample near header center."""
        try:
            for d in src_page.get_drawings() or []:
                r = d.get("rect")
                fill = d.get("fill")
                if r and fill and len(fill) == 3:
                    if (
                        r.x0 <= header_bbox.center_x <= r.x1
                        and r.y0 <= header_bbox.center_y <= r.y1
                    ):
                        return (float(fill[0]), float(fill[1]), float(fill[2]))
        except Exception:
            pass
        return (0.90, 0.94, 0.96)

    @staticmethod
    def _sample_row_fill_color(
        src_page: fitz.Page, row_bbox: BBox
    ) -> Tuple[float, float, float]:
        try:
            for d in src_page.get_drawings() or []:
                r = d.get("rect")
                fill = d.get("fill")
                if r and fill and len(fill) == 3:
                    if (
                        r.x0 <= row_bbox.center_x <= r.x1
                        and r.y0 <= row_bbox.center_y <= r.y1
                        and abs(r.height - row_bbox.height) < 12.0
                    ):
                        return (float(fill[0]), float(fill[1]), float(fill[2]))
        except Exception:
            pass
        return (1.0, 1.0, 1.0)
