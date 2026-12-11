"""QThread background workers for non-blocking PDF analysis, extraction, and export."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from app.models.extraction_result import ExtractionResult, ExtractionSettings
from app.services.export_service import ExportService
from app.services.extraction_service import ExtractionService


class _BaseWorker(QThread):
    progress = Signal(int, str)
    log_message = Signal(str)
    finished_result = Signal(object)
    failed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._cancelled = False

    def cancel(self) -> None:
        """Request cooperative cancellation."""
        self._cancelled = True

    def is_cancelled(self) -> bool:
        return self._cancelled


class AnalyzeWorker(_BaseWorker):
    """Runs PDFAnalysis in a background thread."""

    def __init__(
        self,
        service: ExtractionService,
        pdf_path: str | Path,
        settings: ExtractionSettings,
    ) -> None:
        super().__init__()
        self.service = service
        self.pdf_path = pdf_path
        self.settings = settings

    def run(self) -> None:
        try:
            self.log_message.emit(f"بدء تحليل الملف: {self.pdf_path}")
            res = self.service.analyze_pdf(
                pdf_path=self.pdf_path,
                settings=self.settings,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_check=self.is_cancelled,
            )
            self.finished_result.emit(res)
        except Exception as exc:
            self.failed.emit(f"فشل تحليل الملف: {exc}")


class ExtractWorker(_BaseWorker):
    """Runs RecordExtractor in a background thread."""

    def __init__(
        self,
        service: ExtractionService,
        pdf_path: str | Path,
        settings: ExtractionSettings,
    ) -> None:
        super().__init__()
        self.service = service
        self.pdf_path = pdf_path
        self.settings = settings

    def run(self) -> None:
        try:
            self.log_message.emit(
                f"بدء استخراج سجلات الجهة '{self.settings.target_entity}'..."
            )
            res = self.service.extract_records(
                pdf_path=self.pdf_path,
                settings=self.settings,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_check=self.is_cancelled,
            )
            self.finished_result.emit(res)
        except Exception as exc:
            self.failed.emit(f"فشل استخراج السجلات: {exc}")


class ExportWorker(_BaseWorker):
    """Runs PDFExporter + optional CSV export + ValidationEngine in a background thread."""

    def __init__(
        self,
        export_service: ExportService,
        extraction_result: ExtractionResult,
        output_pdf_path: str | Path,
        settings: ExtractionSettings,
        export_csv: bool = False,
    ) -> None:
        super().__init__()
        self.export_service = export_service
        self.extraction_result = extraction_result
        self.output_pdf_path = output_pdf_path
        self.settings = settings
        self.export_csv = export_csv

    def run(self) -> None:
        try:
            self.log_message.emit(f"بدء تصدير ملف PDF إلى: {self.output_pdf_path}")
            res = self.export_service.export(
                extraction_result=self.extraction_result,
                output_pdf_path=self.output_pdf_path,
                settings=self.settings,
                export_csv=self.export_csv,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_check=self.is_cancelled,
            )
            self.finished_result.emit(res)
        except Exception as exc:
            self.failed.emit(f"فشل تصدير الملف: {exc}")
