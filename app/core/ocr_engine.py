"""Local Tesseract OCR Engine with Arabic/English validation and coordinate extraction."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np
import pytesseract

from app.core.column_detector import ColumnDetector
from app.core.image_preprocessor import DetectedGrid, ImagePreprocessor
from app.core.row_detector import RowDetector, WordBox
from app.models.extraction_result import ExtractionSettings
from app.models.table import BBox, CellData, ColumnInfo, DetectedTable, TableRow
from app.utils.logger import get_logger
from app.utils.resource_paths import get_resource_path

logger = get_logger("ocr_engine")


@dataclass
class TesseractStatus:
    """Diagnostic status of local Tesseract installation and language data."""

    available: bool
    executable_path: str = ""
    version: str = ""
    tessdata_dir: str = ""
    languages: List[str] = field(default_factory=list)
    has_ara: bool = False
    has_eng: bool = False
    error_message: str = ""
    install_instructions: str = ""


class OCREngine:
    """Runs local Tesseract OCR on scanned pages and builds structured DetectedTable."""

    DEFAULT_INSTALL_GUIDE = (
        "لتفعيل التعرف الضوئي على النصوص العربية (OCR):\n"
        "1. ثبّت Tesseract OCR for Windows في المسار C:\\Program Files\\Tesseract-OCR\\\n"
        "2. حمّل ملف اللغة العربية ara.traineddata (من tessdata_fast) وضعه في مجلد tessdata "
        "أو داخل مجلد assets\\tessdata بجوار البرنامج.\n"
        "3. أعد فحص المسار من شاشة الإعدادات. يمكنك الاستمرار في معالجة ملفات PDF النصية بدون OCR."
    )

    def __init__(
        self,
        preprocessor: Optional[ImagePreprocessor] = None,
        column_detector: Optional[ColumnDetector] = None,
        row_detector: Optional[RowDetector] = None,
    ) -> None:
        self.preprocessor = preprocessor or ImagePreprocessor()
        self.column_detector = column_detector or ColumnDetector()
        self.row_detector = row_detector or RowDetector(self.column_detector)

    def discover_tesseract(self, configured_path: str = "") -> Optional[Path]:
        """Locate tesseract.exe from config, bundled portable folder, PATH, or standard dirs."""
        candidates: List[Path] = []
        if configured_path and configured_path.strip():
            candidates.append(Path(configured_path.strip()))

        bundled_exe = get_resource_path("tesseract/tesseract.exe")
        candidates.append(bundled_exe)

        env_path = shutil.which("tesseract")
        if env_path:
            candidates.append(Path(env_path))

        candidates.extend(
            [
                Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
                Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
            ]
        )

        for cand in candidates:
            if cand.exists() and cand.is_file():
                return cand
        return None

    def discover_tessdata_dir(self, tesseract_exe: Path) -> Optional[Path]:
        """Pick the best tessdata directory, preferring one containing ara.traineddata."""
        candidates: List[Path] = []
        app_tess = get_resource_path("assets/tessdata")
        candidates.append(app_tess)
        bundled_tess = tesseract_exe.parent / "tessdata"
        candidates.append(bundled_tess)
        env_prefix = os.environ.get("TESSDATA_PREFIX", "").strip()
        if env_prefix:
            candidates.append(Path(env_prefix))

        existing = [c for c in candidates if c.exists() and c.is_dir()]
        for c in existing:
            if (c / "ara.traineddata").exists() and (c / "eng.traineddata").exists():
                return c
        for c in existing:
            if (c / "ara.traineddata").exists():
                return c
        for c in existing:
            if (c / "eng.traineddata").exists():
                return c
        return existing[0] if existing else None

    def check_status(self, configured_path: str = "") -> TesseractStatus:
        """Check Tesseract binary, version, path validity, and Arabic/English tessdata."""
        exe = self.discover_tesseract(configured_path)
        if exe is None:
            return TesseractStatus(
                available=False,
                error_message="لم يتم العثور على برنامج Tesseract OCR (tesseract.exe) على الجهاز.",
                install_instructions=self.DEFAULT_INSTALL_GUIDE,
            )

        pytesseract.pytesseract.tesseract_cmd = str(exe)
        version = ""
        try:
            proc = subprocess.run(
                [str(exe), "--version"],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            first_line = (proc.stdout or proc.stderr or "").splitlines()
            if first_line:
                version = first_line[0].strip()
        except Exception as exc:
            return TesseractStatus(
                available=False,
                executable_path=str(exe),
                error_message=f"تعذر تشغيل Tesseract في المسار المحدد: {exc}",
                install_instructions=self.DEFAULT_INSTALL_GUIDE,
            )

        tessdata_dir = self.discover_tessdata_dir(exe)
        langs: List[str] = []
        if tessdata_dir is not None:
            langs = sorted(p.stem for p in tessdata_dir.glob("*.traineddata"))
        else:
            try:
                langs = sorted(pytesseract.get_languages(config=""))
            except Exception:
                langs = []

        has_ara = "ara" in langs
        has_eng = "eng" in langs

        err_parts: List[str] = []
        if not has_ara:
            err_parts.append("ملف اللغة العربية (ara.traineddata) غير موجود.")
        if not has_eng:
            err_parts.append("ملف اللغة الإنجليزية (eng.traineddata) غير موجود.")

        return TesseractStatus(
            available=True,
            executable_path=str(exe),
            version=version,
            tessdata_dir=str(tessdata_dir) if tessdata_dir else "",
            languages=langs,
            has_ara=has_ara,
            has_eng=has_eng,
            error_message=" ".join(err_parts),
            install_instructions="" if (has_ara and has_eng) else self.DEFAULT_INSTALL_GUIDE,
        )

    def resolve_ocr_lang(self, requested_lang: str, status: TesseractStatus) -> str:
        """Select a valid installed Tesseract language string matching available traineddata."""
        requested_parts = [p.strip() for p in (requested_lang or "ara+eng").split("+") if p.strip()]
        available = [p for p in requested_parts if p in status.languages]
        if available:
            return "+".join(available)
        if status.has_ara and status.has_eng:
            return "ara+eng"
        if status.has_ara:
            return "ara"
        if status.has_eng:
            return "eng"
        return requested_lang or "eng"

    def extract_table_from_image(
        self,
        rgb_image: np.ndarray,
        page_num: int,
        page_width_pts: float,
        page_height_pts: float,
        settings: ExtractionSettings,
        carried_columns: Optional[List[ColumnInfo]] = None,
    ) -> Tuple[Optional[DetectedTable], Optional[str]]:
        """Run OpenCV preprocessing + Tesseract OCR on a scanned page image."""
        status = self.check_status(settings.tesseract_path)
        if not status.available:
            return None, status.error_message

        pytesseract.pytesseract.tesseract_cmd = status.executable_path
        lang = self.resolve_ocr_lang(settings.ocr_lang, status)
        if status.tessdata_dir:
            os.environ["TESSDATA_PREFIX"] = str(Path(status.tessdata_dir).resolve())
        base_config = "--psm 6"

        gray, binary = self.preprocessor.preprocess(rgb_image, settings.image_enhancement)
        # Keep an un-CLAHE grayscale copy for crisp header/cell polarity handling
        raw_gray = (
            cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
            if rgb_image.ndim == 3
            else rgb_image.copy()
        )
        img_h, img_w = gray.shape[:2]
        scale_x = page_width_pts / max(1.0, float(img_w))
        scale_y = page_height_pts / max(1.0, float(img_h))

        grid = self.preprocessor.detect_table_grid(binary)
        if grid is not None:
            table = self._ocr_with_detected_grid(
                gray=raw_gray,
                grid=grid,
                page_num=page_num,
                page_w=page_width_pts,
                page_h=page_height_pts,
                scale_x=scale_x,
                scale_y=scale_y,
                lang=lang,
                base_config=base_config,
                carried_columns=carried_columns,
            )
            if table and (table.rows or table.header_row):
                return table, None

        # Fallback: full-page word-level OCR grouped by coordinates
        table = self._ocr_full_page_words(
            gray=gray,
            page_num=page_num,
            page_w=page_width_pts,
            page_h=page_height_pts,
            scale_x=scale_x,
            scale_y=scale_y,
            lang=lang,
            base_config=base_config,
            carried_columns=carried_columns,
        )
        return table, None

    def _ocr_with_detected_grid(
        self,
        gray: np.ndarray,
        grid: DetectedGrid,
        page_num: int,
        page_w: float,
        page_h: float,
        scale_x: float,
        scale_y: float,
        lang: str,
        base_config: str,
        carried_columns: Optional[List[ColumnInfo]],
    ) -> Optional[DetectedTable]:
        row_texts: List[List[Tuple[str, float]]] = []
        for ry0, ry1 in grid.row_bands:
            row_cells: List[Tuple[str, float]] = []
            for cx0, cx1 in grid.col_bands_rtl:
                inset_x = 4 if (cx1 - cx0) > 16 else 2
                inset_y = 4 if (ry1 - ry0) > 16 else 2
                pad_x0 = min(cx1, cx0 + inset_x)
                pad_x1 = max(pad_x0 + 1, cx1 - inset_x)
                pad_y0 = min(ry1, ry0 + inset_y)
                pad_y1 = max(pad_y0 + 1, ry1 - inset_y)
                crop = gray[pad_y0:pad_y1, pad_x0:pad_x1]
                txt, conf = self._ocr_crop(crop, lang=lang, config=base_config)
                row_cells.append((txt, conf))
            row_texts.append(row_cells)

        if not row_texts:
            return None

        col_bounds_pts = [
            (cx0 * scale_x, cx1 * scale_x) for cx0, cx1 in grid.col_bands_rtl
        ]
        first_headers = [
            (row_texts[0][i][0], col_bounds_pts[i][0], col_bounds_pts[i][1])
            for i in range(len(col_bounds_pts))
        ]
        cand_cols = self.column_detector.build_columns_from_headers(first_headers)
        recognized = sum(1 for c in cand_cols if c.role != "other")

        header_row: Optional[TableRow] = None
        columns: List[ColumnInfo] = []
        start_row = 0

        if recognized >= 1 or not carried_columns:
            columns = cand_cols
            hy0, hy1 = grid.row_bands[0]
            h_bbox = BBox(
                grid.table_box[0] * scale_x,
                hy0 * scale_y,
                grid.table_box[2] * scale_x,
                hy1 * scale_y,
            )
            header_row = TableRow(
                page_num=page_num,
                row_index=0,
                bbox=h_bbox,
                cells=[
                    CellData(
                        col_index=c.index,
                        text=c.name,
                        raw_text=c.name,
                        bbox=BBox(c.x0, h_bbox.y0, c.x1, h_bbox.y1),
                        confidence=row_texts[0][c.index][1],
                    )
                    for c in columns
                ],
                is_header=True,
                source_type="ocr",
            )
            start_row = 1
        else:
            if len(col_bounds_pts) == len(carried_columns):
                columns = [
                    ColumnInfo(
                        index=c.index,
                        name=c.name,
                        normalized_name=c.normalized_name,
                        role=c.role,
                        x0=col_bounds_pts[c.index][0],
                        x1=col_bounds_pts[c.index][1],
                    )
                    for c in carried_columns
                ]
            else:
                columns = carried_columns
            start_row = 0

        data_rows: List[TableRow] = []
        for r_i in range(start_row, len(grid.row_bands)):
            ry0, ry1 = grid.row_bands[r_i]
            r_bbox = BBox(
                grid.table_box[0] * scale_x,
                ry0 * scale_y,
                grid.table_box[2] * scale_x,
                ry1 * scale_y,
            )
            cells: List[CellData] = []
            confs: List[float] = []
            for col in columns:
                txt, conf = (
                    row_texts[r_i][col.index]
                    if col.index < len(row_texts[r_i])
                    else ("", 0.0)
                )
                if txt.strip() and conf >= 0:
                    confs.append(conf)
                cells.append(
                    CellData(
                        col_index=col.index,
                        text=txt,
                        raw_text=txt,
                        bbox=BBox(col.x0, r_bbox.y0, col.x1, r_bbox.y1),
                        confidence=conf,
                    )
                )

            if not any(c.text.strip() for c in cells):
                continue

            avg_conf = round(sum(confs) / len(confs), 1) if confs else 0.0
            row_obj = TableRow(
                page_num=page_num,
                row_index=r_i,
                bbox=r_bbox,
                cells=cells,
                is_header=False,
                source_type="ocr",
                ocr_confidence=avg_conf,
            )
            if header_row is not None and self.row_detector.is_header_row(row_obj, columns):
                continue
            data_rows.append(row_obj)

        return DetectedTable(
            page_num=page_num,
            bbox=BBox(
                grid.table_box[0] * scale_x,
                grid.table_box[1] * scale_y,
                grid.table_box[2] * scale_x,
                grid.table_box[3] * scale_y,
            ),
            header_row=header_row,
            columns=columns,
            rows=data_rows,
            detection_method="ocr_grid",
            page_width=page_w,
            page_height=page_h,
        )

    def _ocr_full_page_words(
        self,
        gray: np.ndarray,
        page_num: int,
        page_w: float,
        page_h: float,
        scale_x: float,
        scale_y: float,
        lang: str,
        base_config: str,
        carried_columns: Optional[List[ColumnInfo]],
    ) -> Optional[DetectedTable]:
        data = pytesseract.image_to_data(
            gray,
            lang=lang,
            config=base_config,
            output_type=pytesseract.Output.DICT,
        )
        words: List[WordBox] = []
        word_confs: List[Tuple[WordBox, float]] = []

        n = len(data.get("text", []))
        for i in range(n):
            txt = (data["text"][i] or "").strip()
            if not txt:
                continue
            try:
                conf = float(data["conf"][i])
            except (TypeError, ValueError):
                conf = 0.0
            if conf < 0:
                continue
            x = float(data["left"][i]) * scale_x
            y = float(data["top"][i]) * scale_y
            w = float(data["width"][i]) * scale_x
            h = float(data["height"][i]) * scale_y
            wb: WordBox = (x, y, x + w, y + h, txt)
            words.append(wb)
            word_confs.append((wb, conf))

        if len(words) < 3:
            return None

        visual_lines = self.row_detector.group_words_into_visual_lines(words, y_tolerance=5.0)
        if not visual_lines:
            return None

        header_row: Optional[TableRow] = None
        if carried_columns:
            columns = carried_columns
            data_lines = visual_lines
        else:
            bounds = self.column_detector.detect_column_bounds_from_words(words, page_w)
            if len(bounds) < 2:
                return None
            first_bbox, first_words = visual_lines[0]
            header_tuples = [
                (
                    self.row_detector._join_cell_words(
                        [w for w in first_words if bx0 <= (w[0] + w[2]) / 2.0 <= bx1]
                    ),
                    bx0,
                    bx1,
                )
                for bx0, bx1 in bounds
            ]
            columns = self.column_detector.build_columns_from_headers(header_tuples)
            header_row = TableRow(
                page_num=page_num,
                row_index=0,
                bbox=first_bbox,
                cells=[
                    CellData(col_index=c.index, text=c.name, raw_text=c.name)
                    for c in columns
                ],
                is_header=True,
                source_type="ocr",
            )
            data_lines = visual_lines[1:]

        rows = self.row_detector.merge_wrapped_lines_into_rows(
            page_num=page_num,
            visual_lines=data_lines,
            columns=columns,
            source_type="ocr",
        )
        for row in rows:
            confs = [
                conf
                for wb, conf in word_confs
                if row.bbox.y0 - 2.0 <= (wb[1] + wb[3]) / 2.0 <= row.bbox.y1 + 2.0
            ]
            row.ocr_confidence = round(sum(confs) / len(confs), 1) if confs else 0.0

        if not rows and not header_row:
            return None

        all_boxes = ([header_row.bbox] if header_row else []) + [r.bbox for r in rows]
        return DetectedTable(
            page_num=page_num,
            bbox=BBox(
                min(b.x0 for b in all_boxes),
                min(b.y0 for b in all_boxes),
                max(b.x1 for b in all_boxes),
                max(b.y1 for b in all_boxes),
            ),
            header_row=header_row,
            columns=columns,
            rows=rows,
            detection_method="ocr_words",
            page_width=page_w,
            page_height=page_h,
        )

    @staticmethod
    def _ocr_crop(crop: np.ndarray, lang: str, config: str) -> Tuple[str, float]:
        """OCR a single cropped cell image with polarity normalization and white padding."""
        if crop.size == 0 or crop.shape[0] < 4 or crop.shape[1] < 4:
            return "", 0.0

        work = crop.copy()
        if float(np.median(work)) < 127.0:
            work = cv2.bitwise_not(work)
        # Upscale low-DPI/small cell crops so Tesseract sees crisp character strokes
        if work.shape[0] < 80 or work.shape[1] < 120:
            work = cv2.resize(work, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        _, th = cv2.threshold(work, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        padded = cv2.copyMakeBorder(
            th, 14, 14, 14, 14, cv2.BORDER_CONSTANT, value=255
        )
        # Prefer single-line mode (--psm 7) for compact cell crops
        cell_cfg = config.replace("--psm 6", "--psm 7") if work.shape[0] < 140 else config
        data = pytesseract.image_to_data(
            padded, lang=lang, config=cell_cfg, output_type=pytesseract.Output.DICT
        )
        tokens: List[str] = []
        confs: List[float] = []
        for txt, raw_conf in zip(data.get("text", []), data.get("conf", [])):
            clean = (txt or "").strip()
            if not clean:
                continue
            try:
                conf = float(raw_conf)
            except (TypeError, ValueError):
                conf = 0.0
            if conf >= 0:
                tokens.append(clean)
                confs.append(conf)
        avg_conf = round(sum(confs) / len(confs), 1) if confs else 0.0
        return " ".join(tokens).strip(), avg_conf
