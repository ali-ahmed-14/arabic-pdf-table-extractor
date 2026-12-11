"""Row boundary detection and multi-line wrapped cell grouping."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from app.core.column_detector import ColumnDetector
from app.models.table import BBox, CellData, ColumnInfo, TableRow
from app.utils.arabic_text import (
    _is_visual_presentation_order,
    contains_arabic,
    decode_pdf_arabic_text,
)

# Word tuple: (x0, y0, x1, y1, text)
WordBox = Tuple[float, float, float, float, str]


class RowDetector:
    """Groups PDF words into logical rows using line boundaries or vertical overlap."""

    def __init__(self, column_detector: Optional[ColumnDetector] = None) -> None:
        self.column_detector = column_detector or ColumnDetector()

    def group_words_into_visual_lines(
        self, words: Sequence[WordBox], y_tolerance: float = 3.5
    ) -> List[Tuple[BBox, List[WordBox]]]:
        """Cluster words with overlapping Y-coordinates into single visual lines."""
        if not words:
            return []

        sorted_words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2.0, -w[2]))
        lines: List[Tuple[List[float], List[WordBox]]] = []

        for word in sorted_words:
            wx0, wy0, wx1, wy1, _ = word
            w_mid = (wy0 + wy1) / 2.0
            placed = False
            for bounds, line_words in lines:
                ly0, ly1 = bounds[1], bounds[3]
                l_mid = (ly0 + ly1) / 2.0
                # Overlap or close vertical center
                overlap = min(ly1, wy1) - max(ly0, wy0)
                if overlap > 1.5 or abs(w_mid - l_mid) <= y_tolerance:
                    bounds[0] = min(bounds[0], wx0)
                    bounds[1] = min(bounds[1], wy0)
                    bounds[2] = max(bounds[2], wx1)
                    bounds[3] = max(bounds[3], wy1)
                    line_words.append(word)
                    placed = True
                    break
            if not placed:
                lines.append(([wx0, wy0, wx1, wy1], [word]))

        # Sort lines top-to-bottom
        lines.sort(key=lambda item: item[0][1])
        return [(BBox(*b), lw) for b, lw in lines]

    def build_rows_from_horizontal_bands(
        self,
        page_num: int,
        words: Sequence[WordBox],
        y_bands: Sequence[Tuple[float, float]],
        columns: Sequence[ColumnInfo],
        source_type: str = "text",
    ) -> List[TableRow]:
        """Assign words strictly into explicit (y0, y1) horizontal row bands."""
        rows: List[TableRow] = []
        if not columns or not y_bands:
            return rows

        table_x0 = min(c.x0 for c in columns)
        table_x1 = max(c.x1 for c in columns)

        for r_idx, (band_y0, band_y1) in enumerate(y_bands):
            band_words = [
                w
                for w in words
                if ((w[1] + w[3]) / 2.0) >= band_y0 - 1.5
                and ((w[1] + w[3]) / 2.0) <= band_y1 + 1.5
            ]
            if not band_words:
                continue

            cells = self._assign_words_to_columns(band_words, columns, band_y0, band_y1)
            if not any(c.text for c in cells):
                continue

            rows.append(
                TableRow(
                    page_num=page_num,
                    row_index=r_idx,
                    bbox=BBox(table_x0, band_y0, table_x1, band_y1),
                    cells=cells,
                    is_header=False,
                    source_type=source_type,
                )
            )
        return rows

    def merge_wrapped_lines_into_rows(
        self,
        page_num: int,
        visual_lines: Sequence[Tuple[BBox, List[WordBox]]],
        columns: Sequence[ColumnInfo],
        source_type: str = "text",
    ) -> List[TableRow]:
        """Merge multi-line wrapped cells into logical rows for borderless tables.

        A new logical row starts when a visual line contains content in the
        serial ('م') column or when there is a larger vertical gap or both
        the entity/name columns already have content on the current row.
        """
        if not visual_lines or not columns:
            return []

        serial_idx = self.column_detector.find_serial_column_index(list(columns))
        entity_idx = self.column_detector.find_entity_column_index(list(columns))
        name_idx = next((c.index for c in columns if c.role == "name"), None)
        anchor_cols = [i for i in (serial_idx, entity_idx, name_idx) if i is not None]

        # Estimate typical line spacing
        gaps = [
            visual_lines[i + 1][0].y0 - visual_lines[i][0].y1
            for i in range(len(visual_lines) - 1)
            if visual_lines[i + 1][0].y0 >= visual_lines[i][0].y1 - 2.0
        ]
        median_gap = sorted(gaps)[len(gaps) // 2] if gaps else 4.0

        grouped_bands: List[Tuple[BBox, List[WordBox]]] = []
        for line_bbox, line_words in visual_lines:
            if not grouped_bands:
                grouped_bands.append((line_bbox, list(line_words)))
                continue

            prev_bbox, prev_words = grouped_bands[-1]
            v_gap = line_bbox.y0 - prev_bbox.y1

            line_cells = self._assign_words_to_columns(
                line_words, columns, line_bbox.y0, line_bbox.y1
            )
            has_serial = (
                serial_idx is not None
                and bool(self._cell_text_at(line_cells, serial_idx).strip())
            )
            prev_cells = self._assign_words_to_columns(
                prev_words, columns, prev_bbox.y0, prev_bbox.y1
            )

            # Continuation if it has no serial (when serial column exists) and small gap
            # and does not duplicate populated anchor columns unless serial column is absent.
            anchor_conflict = any(
                bool(self._cell_text_at(line_cells, idx).strip())
                and bool(self._cell_text_at(prev_cells, idx).strip())
                for idx in anchor_cols
            )
            is_continuation = (
                serial_idx is not None
                and not has_serial
                and v_gap <= max(6.0, median_gap * 1.45)
                and not anchor_conflict
            )

            if is_continuation:
                merged_bbox = BBox(
                    min(prev_bbox.x0, line_bbox.x0),
                    min(prev_bbox.y0, line_bbox.y0),
                    max(prev_bbox.x1, line_bbox.x1),
                    max(prev_bbox.y1, line_bbox.y1),
                )
                prev_words.extend(line_words)
                grouped_bands[-1] = (merged_bbox, prev_words)
            else:
                grouped_bands.append((line_bbox, list(line_words)))

        table_x0 = min(c.x0 for c in columns)
        table_x1 = max(c.x1 for c in columns)
        rows: List[TableRow] = []
        for idx, (bbox, row_words) in enumerate(grouped_bands):
            pad_y0 = max(0.0, bbox.y0 - 2.0)
            pad_y1 = bbox.y1 + 2.0
            cells = self._assign_words_to_columns(row_words, columns, pad_y0, pad_y1)
            rows.append(
                TableRow(
                    page_num=page_num,
                    row_index=idx,
                    bbox=BBox(table_x0, pad_y0, table_x1, pad_y1),
                    cells=cells,
                    is_header=False,
                    source_type=source_type,
                )
            )
        return rows

    def is_header_row(self, row: TableRow, columns: Sequence[ColumnInfo]) -> bool:
        """Return True if a row repeats the table column headers."""
        if not columns or not row.cells:
            return False
        matches = 0
        non_empty = 0
        for col in columns:
            cell_text = row.get_cell_text(col.index).strip()
            if not cell_text:
                continue
            non_empty += 1
            if self.column_detector.normalizer.normalize(cell_text) == col.normalized_name:
                matches += 1
        return non_empty > 0 and matches >= max(2, int(len(columns) * 0.5))

    def _assign_words_to_columns(
        self,
        words: Sequence[WordBox],
        columns: Sequence[ColumnInfo],
        y0: float,
        y1: float,
    ) -> List[CellData]:
        buckets: dict[int, List[WordBox]] = {col.index: [] for col in columns}
        for w in words:
            w_cx = (w[0] + w[2]) / 2.0
            best_col = min(
                columns,
                key=lambda c: 0.0
                if c.x0 <= w_cx <= c.x1
                else min(abs(w_cx - c.x0), abs(w_cx - c.x1)),
            )
            buckets[best_col.index].append(w)

        cells: List[CellData] = []
        for col in columns:
            col_words = buckets[col.index]
            raw_text = self._join_cell_words(col_words)
            logical_text = decode_pdf_arabic_text(raw_text)
            cells.append(
                CellData(
                    col_index=col.index,
                    text=logical_text,
                    raw_text=raw_text,
                    bbox=BBox(col.x0, y0, col.x1, y1),
                )
            )
        return cells

    @staticmethod
    def _join_cell_words(words: Sequence[WordBox]) -> str:
        """Join words inside a single cell line-by-line cleanly."""
        if not words:
            return ""
        # Group into sub-lines inside the cell
        sorted_y = sorted(words, key=lambda w: ((w[1] + w[3]) / 2.0, w[0]))
        sublines: List[List[WordBox]] = []
        for w in sorted_y:
            mid = (w[1] + w[3]) / 2.0
            if not sublines:
                sublines.append([w])
                continue
            prev_mid = sum((pw[1] + pw[3]) / 2.0 for pw in sublines[-1]) / len(sublines[-1])
            if abs(mid - prev_mid) <= 4.0:
                sublines[-1].append(w)
            else:
                sublines.append([w])

        rendered_lines: List[str] = []
        for sl in sublines:
            # Determine visual ordering inside the subline (left-to-right by x0)
            sl_ltr = sorted(sl, key=lambda w: w[0])
            joined_ltr = " ".join(w[4] for w in sl_ltr if w[4].strip())
            if _is_visual_presentation_order(joined_ltr):
                rendered_lines.append(joined_ltr)
            else:
                arabic_words = [w for w in sl if contains_arabic(w[4])]
                if len(arabic_words) > len(sl) / 2.0:
                    # RTL reading order: rightmost word first
                    sl_rtl = sorted(sl, key=lambda w: w[2], reverse=True)
                    rendered_lines.append(" ".join(w[4] for w in sl_rtl if w[4].strip()))
                else:
                    rendered_lines.append(joined_ltr)
        return "\n".join(rendered_lines).strip()

    @staticmethod
    def _cell_text_at(cells: Sequence[CellData], col_index: int) -> str:
        for c in cells:
            if c.col_index == col_index:
                return c.text
        return ""
