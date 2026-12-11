"""Safe context-managed PDF loader for PyMuPDF and pdfplumber."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import fitz
import numpy as np
import pdfplumber

from app.models.table import BBox
from app.utils.logger import get_logger

logger = get_logger("pdf_loader")


class PDFLoader:
    """Provides low-memory, on-demand access to PDF pages and rendered crops."""

    def __init__(self, pdf_path: str | Path) -> None:
        self.path = Path(pdf_path)
        self._fitz_doc: Optional[fitz.Document] = None
        self._plumber_doc: Optional[Any] = None
        self._plumber_attempted: bool = False

    def __enter__(self) -> "PDFLoader":
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def open(self) -> None:
        """Open the source PDF in read-only mode (pdfplumber is opened lazily if needed)."""
        if not self.path.exists():
            raise FileNotFoundError(f"ملف PDF غير موجود: {self.path}")
        if self._fitz_doc is None:
            self._fitz_doc = fitz.open(str(self.path))

    def close(self) -> None:
        """Release all open PDF handles."""
        if self._plumber_doc is not None:
            try:
                self._plumber_doc.close()
            except Exception:
                pass
            self._plumber_doc = None
        if self._fitz_doc is not None:
            try:
                self._fitz_doc.close()
            except Exception:
                pass
            self._fitz_doc = None

    @property
    def page_count(self) -> int:
        self._ensure_open()
        assert self._fitz_doc is not None
        return len(self._fitz_doc)

    @property
    def fitz_doc(self) -> fitz.Document:
        self._ensure_open()
        assert self._fitz_doc is not None
        return self._fitz_doc

    @property
    def plumber_doc(self) -> Optional[Any]:
        self._ensure_open()
        if not self._plumber_attempted and self._plumber_doc is None:
            self._plumber_attempted = True
            try:
                self._plumber_doc = pdfplumber.open(str(self.path))
            except Exception as exc:
                logger.warning(f"تعذر فتح الملف عبر pdfplumber، سيتم الاعتماد على PyMuPDF: {exc}")
                self._plumber_doc = None
        return self._plumber_doc

    def get_page_size(self, page_num: int) -> tuple[float, float]:
        """Return (width, height) in PDF points for a 0-based page."""
        page = self.fitz_doc[page_num]
        rect = page.rect
        return float(rect.width), float(rect.height)

    def get_metadata(self) -> Dict[str, Any]:
        """Return basic PDF metadata safely."""
        self._ensure_open()
        assert self._fitz_doc is not None
        return dict(self._fitz_doc.metadata or {})

    def render_page_rgb(self, page_num: int, dpi: int = 300) -> np.ndarray:
        """Render a single page to an RGB numpy array and release pixmap immediately."""
        page = self.fitz_doc[page_num]
        zoom = max(72, dpi) / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        try:
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width, pix.n
            )
            return arr.copy()
        finally:
            pix = None

    def render_clip_png_bytes(
        self, page_num: int, clip_bbox: BBox, dpi: int = 180
    ) -> bytes:
        """Render a cropped row/region on demand for preview without storing in RAM."""
        page = self.fitz_doc[page_num]
        pad = 2.0
        rect = fitz.Rect(
            max(0.0, clip_bbox.x0 - pad),
            max(0.0, clip_bbox.y0 - pad),
            min(page.rect.width, clip_bbox.x1 + pad),
            min(page.rect.height, clip_bbox.y1 + pad),
        )
        zoom = max(72, dpi) / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=rect, alpha=False)
        try:
            return pix.tobytes("png")
        finally:
            pix = None

    def _ensure_open(self) -> None:
        if self._fitz_doc is None:
            self.open()
