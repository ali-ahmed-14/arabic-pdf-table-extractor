"""Coordinate-based multi-strategy PDF table detection engine."""

from __future__ import annotations

import bisect
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import fitz

from app.core.column_detector import ColumnDetector
from app.core.row_detector import RowDetector, WordBox
from app.models.table import BBox, CellData, ColumnInfo, DetectedTable, TableRow
from app.utils.arabic_text import decode_pdf_arabic_text
from app.utils.logger import get_logger

logger = get_logger("table_detector")


class TableDetector:
    """Detects tables on text-layer PDF pages using coordinates and line geometry."""

    def __init__(
        self,
        column_detector: Optional[ColumnDetector] = None,
        row_detector: Optional[RowDetector] = None,
    ) -> None:
        self.column_detector = column_detector or ColumnDetector()
        self.row_detector = row_detector or RowDetector(self.column_detector)

    def detect_tables_on_page(
        self,
        fitz_page: fitz.Page,
        plumber_page: Optional[Any],
        page_num: int,
        carried_columns: Optional[List[ColumnInfo]] = None,
        plumber_page_getter: Optional[Callable[[], Any]] = None,
    ) -> List[DetectedTable]:
        """Detect tables on a page using PyMuPDF vector grids, pdfplumber, or word coordinates."""
        page_w = float(fitz_page.rect.width)
        page_h = float(fitz_page.rect.height)

        # Strategy 0 (Fast & Arabic-safe): PyMuPDF vector grid + word bucketing
        vector_table = self._detect_fitz_vector_grid_table(
            fitz_page=fitz_page,
            page_num=page_num,
            page_w=page_w,
            page_h=page_h,
            carried_columns=carried_columns,
        )
        if vector_table is not None:
            return [vector_table]

        if plumber_page is None and plumber_page_getter is not None:
            plumber_page = plumber_page_getter()

        # Strategy 1 & 2: pdfplumber line-based and hybrid strategies
        if plumber_page is not None:
            strategies = [
                ("pdfplumber_lines", {"vertical_strategy": "lines", "horizontal_strategy": "lines"}),
                (
                    "pdfplumber_hybrid_vlines",
                    {"vertical_strategy": "lines", "horizontal_strategy": "text"},
                ),
                (
                    "pdfplumber_hybrid_hlines",
                    {"vertical_strategy": "text", "horizontal_strategy": "lines"},
                ),
            ]
            for method_name, table_settings in strategies:
                try:
                    found_tables = plumber_page.find_tables(table_settings=table_settings) or []
                except Exception as exc:
                    logger.debug(f"فشلت استراتيجية {method_name} في الصفحة {page_num + 1}: {exc}")
                    found_tables = []

                parsed = self._parse_plumber_tables(
                    found_tables=found_tables,
                    fitz_page=fitz_page,
                    page_num=page_num,
                    page_w=page_w,
                    page_h=page_h,
                    method_name=method_name,
                    carried_columns=carried_columns,
                )
                if parsed:
                    return parsed

        # Strategy 3: Borderless / PyMuPDF drawings + word coordinate clustering
        borderless = self._detect_borderless_table(
            fitz_page=fitz_page,
            plumber_page=plumber_page,
            page_num=page_num,
            page_w=page_w,
            page_h=page_h,
            carried_columns=carried_columns,
        )
        return [borderless] if borderless else []

    def _parse_plumber_tables(
        self,
        found_tables: Sequence[Any],
        fitz_page: fitz.Page,
        page_num: int,
        page_w: float,
        page_h: float,
        method_name: str,
        carried_columns: Optional[List[ColumnInfo]],
    ) -> List[DetectedTable]:
        results: List[DetectedTable] = []
        fitz_words = self._extract_fitz_words(fitz_page)

        for tbl in found_tables:
            raw_rows = tbl.extract() or []
            row_objs = getattr(tbl, "rows", []) or []
            if not raw_rows or not row_objs:
                continue

            # Ignore tiny 1-row or 1-column decorative boxes
            col_count = max((len(r) for r in raw_rows), default=0)
            if col_count < 2 or len(raw_rows) < 2:
                if not (carried_columns and col_count >= 2 and len(raw_rows) >= 1):
                    continue

            # Compute column X boundaries from row cell bboxes in RTL order
            col_bounds = self._extract_col_bounds_from_plumber_table(row_objs, tbl.bbox)
            if not col_bounds:
                continue

            # Scan first up to 4 rows to find the actual column header row (skipping title banners)
            rtl_bounds = sorted(col_bounds, key=lambda b: (b[0] + b[1]) / 2.0, reverse=True)
            header_row: Optional[TableRow] = None
            columns: List[ColumnInfo] = []
            data_start_idx = 0

            for cand_idx in range(min(4, len(row_objs))):
                cand_bbox = BBox(*row_objs[cand_idx].bbox)
                cand_raw = raw_rows[cand_idx]
                cand_cells_rtl: List[str] = []
                for col_i, (bx0, bx1) in enumerate(rtl_bounds):
                    ltr_i = len(rtl_bounds) - 1 - col_i
                    raw_c = cand_raw[ltr_i] if ltr_i < len(cand_raw) and cand_raw[ltr_i] else ""
                    # Prefer fitz words inside the cell when available (preserves logical Arabic order)
                    cell_ws = [
                        w
                        for w in fitz_words
                        if bx0 - 1.5 <= (w[0] + w[2]) / 2.0 <= bx1 + 1.5
                        and cand_bbox.y0 - 1.5 <= (w[1] + w[3]) / 2.0 <= cand_bbox.y1 + 1.5
                    ]
                    if cell_ws:
                        txt = decode_pdf_arabic_text(self.row_detector._join_cell_words(cell_ws))
                    else:
                        txt = decode_pdf_arabic_text(str(raw_c))
                    cand_cells_rtl.append(txt)

                cand_cols = self.column_detector.build_columns_from_headers(
                    [(txt, b[0], b[1]) for txt, b in zip(cand_cells_rtl, rtl_bounds)]
                )
                if self._looks_like_header_row(cand_cols):
                    columns = cand_cols
                    header_row = TableRow(
                        page_num=page_num,
                        row_index=cand_idx,
                        bbox=cand_bbox,
                        cells=[
                            CellData(
                                col_index=c.index,
                                text=c.name,
                                raw_text=cand_cells_rtl[c.index]
                                if c.index < len(cand_cells_rtl)
                                else "",
                                bbox=BBox(c.x0, cand_bbox.y0, c.x1, cand_bbox.y1),
                            )
                            for c in columns
                        ],
                        is_header=True,
                        source_type="text",
                    )
                    data_start_idx = cand_idx + 1
                    break

            if not columns:
                if carried_columns:
                    if len(rtl_bounds) == len(carried_columns):
                        columns = [
                            ColumnInfo(
                                index=c.index,
                                name=c.name,
                                normalized_name=c.normalized_name,
                                role=c.role,
                                x0=rtl_bounds[c.index][0],
                                x1=rtl_bounds[c.index][1],
                            )
                            for c in carried_columns
                        ]
                    else:
                        columns = carried_columns
                    data_start_idx = 0
                else:
                    first_row_decoded = [decode_pdf_arabic_text(c or "") for c in raw_rows[0]]
                    first_cells_rtl = list(reversed(first_row_decoded))
                    first_row_bbox = BBox(*row_objs[0].bbox)
                    columns = self.column_detector.build_columns_from_headers(
                        [(txt, b[0], b[1]) for txt, b in zip(first_cells_rtl, rtl_bounds)]
                    )
                    header_row = TableRow(
                        page_num=page_num,
                        row_index=0,
                        bbox=first_row_bbox,
                        cells=[
                            CellData(
                                col_index=c.index,
                                text=c.name,
                                raw_text=first_cells_rtl[c.index]
                                if c.index < len(first_cells_rtl)
                                else "",
                                bbox=BBox(c.x0, first_row_bbox.y0, c.x1, first_row_bbox.y1),
                            )
                            for c in columns
                        ],
                        is_header=True,
                        source_type="text",
                    )
                    data_start_idx = 1

            table_rows: List[TableRow] = []
            for r_i in range(data_start_idx, len(row_objs)):
                r_bbox = BBox(*row_objs[r_i].bbox)
                raw_cells = raw_rows[r_i] if r_i < len(raw_rows) else []
                # Align cells RTL to match columns
                cells_rtl = list(reversed(raw_cells))
                cell_objs: List[CellData] = []
                for col in columns:
                    # Prefer fitz words inside the cell bbox so logical Arabic word order is preserved
                    cell_words = [
                        w
                        for w in fitz_words
                        if col.x0 - 1.5 <= (w[0] + w[2]) / 2.0 <= col.x1 + 1.5
                        and r_bbox.y0 - 1.5 <= (w[1] + w[3]) / 2.0 <= r_bbox.y1 + 1.5
                    ]
                    if cell_words:
                        raw_val = self.row_detector._join_cell_words(cell_words)
                        decoded_val = decode_pdf_arabic_text(raw_val)
                    else:
                        raw_val = (
                            cells_rtl[col.index]
                            if col.index < len(cells_rtl) and cells_rtl[col.index] is not None
                            else ""
                        )
                        decoded_val = decode_pdf_arabic_text(str(raw_val))
                    cell_objs.append(
                        CellData(
                            col_index=col.index,
                            text=decoded_val,
                            raw_text=str(raw_val),
                            bbox=BBox(col.x0, r_bbox.y0, col.x1, r_bbox.y1),
                        )
                    )

                if not any(c.text.strip() for c in cell_objs):
                    continue

                row_obj = TableRow(
                    page_num=page_num,
                    row_index=r_i,
                    bbox=r_bbox,
                    cells=cell_objs,
                    is_header=False,
                    source_type="text",
                )
                # Skip repeated header rows inside a multi-row table
                if header_row is not None and self.row_detector.is_header_row(row_obj, columns):
                    continue
                table_rows.append(row_obj)

            if table_rows or header_row:
                results.append(
                    DetectedTable(
                        page_num=page_num,
                        bbox=BBox(*tbl.bbox),
                        header_row=header_row,
                        columns=columns,
                        rows=table_rows,
                        detection_method=method_name,
                        page_width=page_w,
                        page_height=page_h,
                    )
                )

        return results

    def _detect_borderless_table(
        self,
        fitz_page: fitz.Page,
        plumber_page: Optional[Any],
        page_num: int,
        page_w: float,
        page_h: float,
        carried_columns: Optional[List[ColumnInfo]],
    ) -> Optional[DetectedTable]:
        words = self._extract_borderless_words(fitz_page, plumber_page)
        if len(words) < 4:
            return None

        visual_lines = self.row_detector.group_words_into_visual_lines(words)
        if len(visual_lines) < 2 and not carried_columns:
            return None

        # Compute full-table column bounds across all words on the page so
        # narrow header labels cover wider cell text in data rows below.
        global_col_bounds = self.column_detector.detect_column_bounds_from_words(
            words, page_w, min_gap=8.0
        )

        # Check horizontal lines drawn via vector paths
        h_lines = self._extract_vector_horizontal_lines(fitz_page)

        # Find header line among top visual lines
        header_line_idx: Optional[int] = None
        columns: List[ColumnInfo] = []
        header_row: Optional[TableRow] = None

        for idx, (line_bbox, line_words) in enumerate(visual_lines[:6]):
            col_bounds = (
                global_col_bounds
                if len(global_col_bounds) >= 2
                else self._infer_line_column_bounds(line_words, page_w)
            )
            if len(col_bounds) < 2:
                continue
            cand_headers = self._words_to_header_tuples(line_words, col_bounds)
            cand_cols = self.column_detector.build_columns_from_headers(cand_headers)
            if self._looks_like_header_row(cand_cols):
                header_line_idx = idx
                columns = cand_cols
                header_cells = [
                    CellData(
                        col_index=c.index,
                        text=c.name,
                        raw_text=c.name,
                        bbox=BBox(c.x0, line_bbox.y0, c.x1, line_bbox.y1),
                    )
                    for c in columns
                ]
                header_row = TableRow(
                    page_num=page_num,
                    row_index=0,
                    bbox=BBox(
                        min(c.x0 for c in columns),
                        max(0.0, line_bbox.y0 - 2.0),
                        max(c.x1 for c in columns),
                        line_bbox.y1 + 2.0,
                    ),
                    cells=header_cells,
                    is_header=True,
                    source_type="text",
                )
                break

        if not columns:
            if carried_columns:
                columns = carried_columns
                data_lines = visual_lines
            else:
                col_bounds = self.column_detector.detect_column_bounds_from_words(words, page_w)
                if len(col_bounds) < 2:
                    return None
                first_bbox, first_words = visual_lines[0]
                columns = self.column_detector.build_columns_from_headers(
                    self._words_to_header_tuples(first_words, col_bounds)
                )
                header_row = TableRow(
                    page_num=page_num,
                    row_index=0,
                    bbox=first_bbox,
                    cells=[
                        CellData(col_index=c.index, text=c.name, raw_text=c.name)
                        for c in columns
                    ],
                    is_header=True,
                    source_type="text",
                )
                data_lines = visual_lines[1:]
        else:
            assert header_line_idx is not None
            data_lines = visual_lines[header_line_idx + 1 :]

        if not data_lines:
            return None

        # If vector horizontal lines enclose rows cleanly, use them as row bands
        data_y_start = header_row.bbox.y1 if header_row else 0.0
        relevant_h = sorted(y for y in h_lines if y >= data_y_start - 2.0)
        if len(relevant_h) >= 2:
            y_bands = [
                (relevant_h[i], relevant_h[i + 1])
                for i in range(len(relevant_h) - 1)
                if relevant_h[i + 1] - relevant_h[i] >= 8.0
            ]
            data_words = [w for _, lw in data_lines for w in lw]
            rows = self.row_detector.build_rows_from_horizontal_bands(
                page_num=page_num,
                words=data_words,
                y_bands=y_bands,
                columns=columns,
                source_type="text",
            )
            method = "vector_hlines"
        else:
            rows = self.row_detector.merge_wrapped_lines_into_rows(
                page_num=page_num,
                visual_lines=data_lines,
                columns=columns,
                source_type="text",
            )
            method = "coordinate_borderless"

        rows = [r for r in rows if not self.row_detector.is_header_row(r, columns)]
        if not rows:
            return None

        all_bboxes = ([header_row.bbox] if header_row else []) + [r.bbox for r in rows]
        table_bbox = BBox(
            min(b.x0 for b in all_bboxes),
            min(b.y0 for b in all_bboxes),
            max(b.x1 for b in all_bboxes),
            max(b.y1 for b in all_bboxes),
        )
        return DetectedTable(
            page_num=page_num,
            bbox=table_bbox,
            header_row=header_row,
            columns=columns,
            rows=rows,
            detection_method=method,
            page_width=page_w,
            page_height=page_h,
        )

    @staticmethod
    def _extract_fitz_words(fitz_page: fitz.Page) -> List[WordBox]:
        raw = fitz_page.get_text("words") or []
        return [(float(w[0]), float(w[1]), float(w[2]), float(w[3]), str(w[4])) for w in raw]

    @staticmethod
    def _extract_borderless_words(
        fitz_page: fitz.Page, plumber_page: Optional[Any]
    ) -> List[WordBox]:
        """Prefer pdfplumber words with tight x_tolerance to avoid merging adjacent columns."""
        if plumber_page is not None:
            try:
                p_words = plumber_page.extract_words(x_tolerance=2.0, y_tolerance=3.0) or []
                if p_words:
                    return [
                        (
                            float(w["x0"]),
                            float(w["top"]),
                            float(w["x1"]),
                            float(w["bottom"]),
                            str(w["text"]),
                        )
                        for w in p_words
                    ]
            except Exception:
                pass
        return TableDetector._extract_fitz_words(fitz_page)

    @staticmethod
    def _extract_col_bounds_from_plumber_table(
        row_objs: Sequence[Any], tbl_bbox: Tuple[float, float, float, float]
    ) -> List[Tuple[float, float]]:
        for row_obj in row_objs:
            cells = getattr(row_obj, "cells", None) or []
            if cells and all(c is not None for c in cells):
                return [(float(c[0]), float(c[2])) for c in cells]
        # Fallback: inspect first row even with None merged cells
        first_cells = [c for c in (getattr(row_objs[0], "cells", None) or []) if c is not None]
        if first_cells:
            return [(float(c[0]), float(c[2])) for c in first_cells]
        return [(float(tbl_bbox[0]), float(tbl_bbox[2]))]

    def _looks_like_header_row(self, columns: Sequence[ColumnInfo]) -> bool:
        recognized = sum(1 for c in columns if c.role != "other")
        has_key_role = any(c.role in ("entity", "name", "serial") for c in columns)
        return recognized >= 2 or (recognized >= 1 and has_key_role and len(columns) >= 3)

    @staticmethod
    def _infer_line_column_bounds(
        line_words: Sequence[WordBox], page_w: float, gap: float = 10.0
    ) -> List[Tuple[float, float]]:
        sorted_w = sorted(line_words, key=lambda w: w[0])
        groups: List[List[float]] = []
        for w in sorted_w:
            if not groups or w[0] > groups[-1][1] + gap:
                groups.append([w[0], w[2]])
            else:
                groups[-1][1] = max(groups[-1][1], w[2])
        bounds_ltr: List[Tuple[float, float]] = []
        for idx, (gx0, gx1) in enumerate(groups):
            left = max(0.0, gx0 - 6.0) if idx == 0 else (groups[idx - 1][1] + gx0) / 2.0
            right = (
                min(page_w, gx1 + 6.0)
                if idx == len(groups) - 1
                else (gx1 + groups[idx + 1][0]) / 2.0
            )
            bounds_ltr.append((left, right))
        return list(reversed(bounds_ltr))

    def _words_to_header_tuples(
        self, line_words: Sequence[WordBox], col_bounds_rtl: Sequence[Tuple[float, float]]
    ) -> List[Tuple[str, float, float]]:
        tuples: List[Tuple[str, float, float]] = []
        for x0, x1 in col_bounds_rtl:
            c_words = [
                w for w in line_words if x0 - 1.0 <= (w[0] + w[2]) / 2.0 <= x1 + 1.0
            ]
            raw = self.row_detector._join_cell_words(c_words)
            text = decode_pdf_arabic_text(raw)
            tuples.append((text, x0, x1))
        return tuples

    @staticmethod
    def _extract_vector_horizontal_lines(fitz_page: fitz.Page) -> List[float]:
        ys: List[float] = []
        try:
            for drawing in fitz_page.get_drawings() or []:
                for item in drawing.get("items", []):
                    kind = item[0]
                    if kind == "l":
                        p1, p2 = item[1], item[2]
                        if abs(p1.y - p2.y) <= 1.5 and abs(p1.x - p2.x) >= 60.0:
                            ys.append(float((p1.y + p2.y) / 2.0))
                    elif kind == "re":
                        r = item[1]
                        if r.width >= 60.0:
                            ys.append(float(r.y0))
                            ys.append(float(r.y1))
        except Exception:
            return []
        # Deduplicate close Y values
        ys.sort()
        deduped: List[float] = []
        for y in ys:
            if not deduped or abs(y - deduped[-1]) > 2.5:
                deduped.append(y)
        return deduped

    def _detect_fitz_vector_grid_table(
        self,
        fitz_page: fitz.Page,
        page_num: int,
        page_w: float,
        page_h: float,
        carried_columns: Optional[List[ColumnInfo]],
    ) -> Optional[DetectedTable]:
        """Fast coordinate-based table detection using PyMuPDF vector drawings and words."""
        xs: List[float] = []
        ys: List[float] = []
        try:
            drawings = fitz_page.get_drawings() or []
        except Exception:
            return None

        for drawing in drawings:
            for item in drawing.get("items", []):
                kind = item[0]
                if kind == "l":
                    p1, p2 = item[1], item[2]
                    if abs(p1.y - p2.y) <= 1.5 and abs(p1.x - p2.x) >= 25.0:
                        ys.append(float((p1.y + p2.y) / 2.0))
                    elif abs(p1.x - p2.x) <= 1.5 and abs(p1.y - p2.y) >= 25.0:
                        xs.append(float((p1.x + p2.x) / 2.0))
                elif kind == "re":
                    r = item[1]
                    if r.height <= 3.0 and r.width >= 25.0:
                        ys.append(float((r.y0 + r.y1) / 2.0))
                    elif r.width <= 3.0 and r.height >= 25.0:
                        xs.append(float((r.x0 + r.x1) / 2.0))
                    elif r.width >= 10.0 and r.height >= 8.0:
                        xs.extend([float(r.x0), float(r.x1)])
                        ys.extend([float(r.y0), float(r.y1)])

        cx = self._cluster_coords(xs, tol=2.0)
        cy = self._cluster_coords(ys, tol=2.0)
        if len(cx) < 3 or len(cy) < 2:
            return None

        col_bands_ltr = [
            (cx[i], cx[i + 1]) for i in range(len(cx) - 1) if cx[i + 1] - cx[i] >= 6.0
        ]
        row_bands = [
            (cy[i], cy[i + 1]) for i in range(len(cy) - 1) if cy[i + 1] - cy[i] >= 8.0
        ]
        if len(col_bands_ltr) < 2 or not row_bands:
            return None
        if len(row_bands) < 2 and not carried_columns:
            return None

        words = self._extract_fitz_words(fitz_page)
        if not words:
            return None

        # Bucket words into (row_idx, col_idx_ltr) in O(W log N)
        col_edges = [col_bands_ltr[0][0]] + [b[1] for b in col_bands_ltr]
        row_edges = [row_bands[0][0]] + [b[1] for b in row_bands]
        grid: Dict[Tuple[int, int], List[WordBox]] = {}
        for w in words:
            mx = (w[0] + w[2]) / 2.0
            my = (w[1] + w[3]) / 2.0
            ri = bisect.bisect_right(row_edges, my) - 1
            ci = bisect.bisect_right(col_edges, mx) - 1
            if 0 <= ri < len(row_bands) and 0 <= ci < len(col_bands_ltr):
                grid.setdefault((ri, ci), []).append(w)

        if not grid:
            return None

        col_bands_rtl = list(reversed(col_bands_ltr))
        num_cols = len(col_bands_rtl)

        def _row_cells_rtl(ri: int) -> List[str]:
            vals: List[str] = []
            for rtl_idx in range(num_cols):
                ltr_idx = num_cols - 1 - rtl_idx
                c_words = grid.get((ri, ltr_idx), [])
                if c_words:
                    joined = self.row_detector._join_cell_words(c_words)
                    vals.append(decode_pdf_arabic_text(joined))
                else:
                    vals.append("")
            return vals

        header_row: Optional[TableRow] = None
        columns: List[ColumnInfo] = []
        data_start_idx = 0

        for cand_ri in range(min(4, len(row_bands))):
            cand_vals = _row_cells_rtl(cand_ri)
            if sum(1 for v in cand_vals if v.strip()) < 2:
                continue
            cand_cols = self.column_detector.build_columns_from_headers(
                [(txt, b[0], b[1]) for txt, b in zip(cand_vals, col_bands_rtl)]
            )
            if self._looks_like_header_row(cand_cols):
                columns = cand_cols
                ry0, ry1 = row_bands[cand_ri]
                header_row = TableRow(
                    page_num=page_num,
                    row_index=cand_ri,
                    bbox=BBox(col_edges[0], ry0, col_edges[-1], ry1),
                    cells=[
                        CellData(
                            col_index=c.index,
                            text=c.name,
                            raw_text=cand_vals[c.index] if c.index < len(cand_vals) else "",
                            bbox=BBox(c.x0, ry0, c.x1, ry1),
                        )
                        for c in columns
                    ],
                    is_header=True,
                    source_type="text",
                )
                data_start_idx = cand_ri + 1
                break

        if not columns:
            if carried_columns and len(col_bands_rtl) == len(carried_columns):
                columns = [
                    ColumnInfo(
                        index=c.index,
                        name=c.name,
                        normalized_name=c.normalized_name,
                        role=c.role,
                        x0=col_bands_rtl[c.index][0],
                        x1=col_bands_rtl[c.index][1],
                    )
                    for c in carried_columns
                ]
                data_start_idx = 0
            elif carried_columns:
                return None
            else:
                first_vals = _row_cells_rtl(0)
                columns = self.column_detector.build_columns_from_headers(
                    [(txt, b[0], b[1]) for txt, b in zip(first_vals, col_bands_rtl)]
                )
                ry0, ry1 = row_bands[0]
                header_row = TableRow(
                    page_num=page_num,
                    row_index=0,
                    bbox=BBox(col_edges[0], ry0, col_edges[-1], ry1),
                    cells=[
                        CellData(
                            col_index=c.index,
                            text=c.name,
                            raw_text=first_vals[c.index] if c.index < len(first_vals) else "",
                            bbox=BBox(c.x0, ry0, c.x1, ry1),
                        )
                        for c in columns
                    ],
                    is_header=True,
                    source_type="text",
                )
                data_start_idx = 1

        table_rows: List[TableRow] = []
        for r_i in range(data_start_idx, len(row_bands)):
            ry0, ry1 = row_bands[r_i]
            vals = _row_cells_rtl(r_i)
            if not any(v.strip() for v in vals):
                continue
            cell_objs = [
                CellData(
                    col_index=col.index,
                    text=vals[col.index] if col.index < len(vals) else "",
                    raw_text=vals[col.index] if col.index < len(vals) else "",
                    bbox=BBox(col.x0, ry0, col.x1, ry1),
                )
                for col in columns
            ]
            row_obj = TableRow(
                page_num=page_num,
                row_index=r_i,
                bbox=BBox(col_edges[0], ry0, col_edges[-1], ry1),
                cells=cell_objs,
                is_header=False,
                source_type="text",
            )
            if header_row is not None and self.row_detector.is_header_row(row_obj, columns):
                continue
            table_rows.append(row_obj)

        if not table_rows and header_row is None:
            return None

        return DetectedTable(
            page_num=page_num,
            bbox=BBox(col_edges[0], row_edges[0], col_edges[-1], row_edges[-1]),
            header_row=header_row,
            columns=columns,
            rows=table_rows,
            detection_method="fitz_vector_grid",
            page_width=page_w,
            page_height=page_h,
        )

    @staticmethod
    def _cluster_coords(values: Sequence[float], tol: float = 2.0) -> List[float]:
        if not values:
            return []
        sorted_vals = sorted(values)
        groups: List[List[float]] = [[sorted_vals[0]]]
        for val in sorted_vals[1:]:
            if val - groups[-1][-1] <= tol:
                groups[-1].append(val)
            else:
                groups.append([val])
        return [sum(g) / len(g) for g in groups]
