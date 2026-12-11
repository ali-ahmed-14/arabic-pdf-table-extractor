"""Data model for an extracted administrative record."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from app.models.table import BBox


@dataclass
class ExtractedRecord:
    """Represents a single matched (or candidate) row extracted from a PDF table."""

    record_id: str
    new_serial: Optional[int]
    original_serial: str
    source_page: int  # 0-based
    source_row_index: int
    row_bbox: BBox
    header_bbox: Optional[BBox]
    header_page: int  # 0-based
    page_width: float
    page_height: float
    cells: Dict[str, str] = field(default_factory=dict)
    raw_cells: List[str] = field(default_factory=list)
    column_names: List[str] = field(default_factory=list)
    entity_value: str = ""
    matched: bool = True
    match_mode: str = "contains"
    match_score: float = 100.0
    ocr_confidence: Optional[float] = None
    source_type: str = "text"  # "text" or "ocr"
    needs_review: bool = False
    review_reasons: List[str] = field(default_factory=list)
    included: bool = True

    @property
    def display_page(self) -> int:
        """1-based source page number for display."""
        return self.source_page + 1

    def get_display_value(self, candidates: List[str]) -> str:
        """Return the first non-empty cell value matching any candidate column name."""
        for key in candidates:
            if key in self.cells and self.cells[key]:
                return self.cells[key]
        for col_name, val in self.cells.items():
            for key in candidates:
                if key in col_name and val:
                    return val
        return ""
