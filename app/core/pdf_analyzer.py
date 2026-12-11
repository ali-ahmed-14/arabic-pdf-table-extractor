"""PDF document analyzer: classifies pages, summarizes type, and detects columns."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from app.core.page_classifier import PageClassifier
from app.core.pdf_loader import PDFLoader
from app.core.table_detector import TableDetector
from app.models.extraction_result import PDFAnalysisResult, PageAnalysis
from app.models.table import ColumnInfo
from app.utils.logger import get_logger

logger = get_logger("pdf_analyzer")


class PDFAnalyzer:
    """Inspects a PDF file to classify pages and discover table structure."""

    def __init__(
        self,
        classifier: Optional[PageClassifier] = None,
        table_detector: Optional[TableDetector] = None,
    ) -> None:
        self.classifier = classifier or PageClassifier()
        self.table_detector = table_detector or TableDetector()

    def analyze(
        self,
        pdf_path: str | Path,
        tesseract_ready: bool = False,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> PDFAnalysisResult:
        """Analyze all pages of a PDF and return summary metadata and columns."""
        path = Path(pdf_path)
        pages: List[PageAnalysis] = []
        detected_columns: List[ColumnInfo] = []
        warnings: List[str] = []

        with PDFLoader(path) as loader:
            total = loader.page_count
            for idx in range(total):
                if cancel_check and cancel_check():
                    warnings.append("تم إلغاء تحليل الملف من قبل المستخدم.")
                    break

                fitz_page = loader.fitz_doc[idx]
                pa = self.classifier.classify_page(fitz_page, idx)
                pages.append(pa)

                # Discover initial columns from early tabular text/mixed pages (prefer a table with Entity column)
                has_entity_col = any(c.role == "entity" for c in detected_columns)
                if not has_entity_col and pa.page_type in ("text", "mixed") and idx < 6:
                    tables = self.table_detector.detect_tables_on_page(
                        fitz_page=fitz_page,
                        plumber_page=None,
                        page_num=idx,
                        plumber_page_getter=lambda p_i=idx: (
                            loader.plumber_doc.pages[p_i]
                            if loader.plumber_doc and p_i < len(loader.plumber_doc.pages)
                            else None
                        ),
                    )
                    if tables and tables[0].columns:
                        if not detected_columns or any(c.role == "entity" for c in tables[0].columns):
                            detected_columns = tables[0].columns

                if progress_cb:
                    pct = int(((idx + 1) / max(1, total)) * 100)
                    progress_cb(pct, f"تحليل الصفحة {idx + 1} من {total}...")

        text_pages = sum(1 for p in pages if p.page_type == "text")
        scanned_pages = sum(1 for p in pages if p.page_type == "scanned")
        mixed_pages = sum(1 for p in pages if p.page_type == "mixed")
        empty_pages = sum(1 for p in pages if p.page_type == "empty")

        if scanned_pages == 0 and mixed_pages == 0 and text_pages > 0:
            pdf_type = "text"
        elif text_pages == 0 and mixed_pages == 0 and scanned_pages > 0:
            pdf_type = "scanned"
        elif pages and empty_pages == len(pages):
            pdf_type = "empty"
        else:
            pdf_type = "mixed"

        if (scanned_pages > 0 or mixed_pages > 0) and not tesseract_ready:
            warnings.append(
                "يحتوي الملف على صفحات مصورة، لكن محرك Tesseract OCR أو بيانات اللغة العربية غير جاهز حالياً."
            )

        logger.info(
            f"تحليل {path.name}: {len(pages)} صفحة | النوع={pdf_type} | "
            f"نصية={text_pages} | مصورة={scanned_pages} | مختلطة={mixed_pages}"
        )
        return PDFAnalysisResult(
            file_path=str(path),
            file_name=path.name,
            total_pages=len(pages),
            pdf_type=pdf_type,
            text_pages=text_pages,
            scanned_pages=scanned_pages,
            mixed_pages=mixed_pages,
            empty_pages=empty_pages,
            detected_columns=detected_columns,
            pages=pages,
            tesseract_ready=tesseract_ready,
            warnings=warnings,
        )
