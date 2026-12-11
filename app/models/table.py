"""Data models for PDF table geometry, cells, columns, and rows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class BBox:
    """Axis-aligned bounding box in PDF points (top-left origin)."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return max(0.0, self.x1 - self.x0)

    @property
    def height(self) -> float:
        return max(0.0, self.y1 - self.y0)

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2.0

    def as_tuple(self) -> Tuple[float, float, float, float]:
        return (self.x0, self.y0, self.x1, self.y1)

    def intersects(self, other: "BBox", tol: float = 0.5) -> bool:
        return not (
            self.x1 <= other.x0 + tol
            or self.x0 >= other.x1 - tol
            or self.y1 <= other.y0 + tol
            or self.y0 >= other.y1 - tol
        )


@dataclass
class ColumnInfo:
    """Detected table column metadata."""

    index: int
    name: str
    normalized_name: str
    role: str = "other"  # serial, entity, name, hire_date, ...
    x0: float = 0.0
    x1: float = 0.0


@dataclass
class CellData:
    """Single cell content and bounds inside a table row."""

    col_index: int
    text: str
    raw_text: str = ""
    bbox: Optional[BBox] = None
    confidence: Optional[float] = None


@dataclass
class TableRow:
    """Detected row in a PDF table (header or data row)."""

    page_num: int  # 0-based
    row_index: int
    bbox: BBox
    cells: List[CellData] = field(default_factory=list)
    is_header: bool = False
    source_type: str = "text"  # "text" or "ocr"
    ocr_confidence: Optional[float] = None

    def get_cell_text(self, col_index: int) -> str:
        for cell in self.cells:
            if cell.col_index == col_index:
                return cell.text
        return ""


@dataclass
class DetectedTable:
    """Full table detected on a single PDF page."""

    page_num: int  # 0-based
    bbox: BBox
    header_row: Optional[TableRow]
    columns: List[ColumnInfo] = field(default_factory=list)
    rows: List[TableRow] = field(default_factory=list)
    detection_method: str = "pdfplumber_lines"
    page_width: float = 595.0
    page_height: float = 842.0
