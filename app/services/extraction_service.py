"""High-level extraction, settings persistence, and re-numbering service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Optional

from app.core.numbering_engine import NumberingEngine
from app.core.ocr_engine import OCREngine, TesseractStatus
from app.core.pdf_analyzer import PDFAnalyzer
from app.core.record_extractor import RecordExtractor
from app.core.validation_engine import ValidationEngine
from app.models.extraction_result import (
    ExtractionResult,
    ExtractionSettings,
    PDFAnalysisResult,
    ValidationReport,
)
from app.utils.logger import get_logger
from app.utils.resource_paths import get_config_path

logger = get_logger("extraction_service")


class ExtractionService:
    """Coordinates settings loading/saving, PDF analysis, extraction, and validation."""

    def __init__(self) -> None:
        self.analyzer = PDFAnalyzer()
        self.ocr_engine = OCREngine()
        self.extractor = RecordExtractor(ocr_engine=self.ocr_engine)
        self.numbering = NumberingEngine()
        self.validator = ValidationEngine()

    def load_settings(self) -> ExtractionSettings:
        """Load ExtractionSettings from config/settings.json or return defaults."""
        cfg_path = get_config_path("settings.json")
        if cfg_path.exists():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                return ExtractionSettings.from_dict(data)
            except Exception as exc:
                logger.warning(f"تعذر قراءة ملف الإعدادات، سيتم استخدام الافتراضيات: {exc}")
        return ExtractionSettings()

    def save_settings(self, settings: ExtractionSettings) -> Path:
        """Persist ExtractionSettings to config/settings.json."""
        cfg_path = get_config_path("settings.json")
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(
            json.dumps(settings.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return cfg_path

    def check_tesseract(self, configured_path: str = "") -> TesseractStatus:
        """Check local Tesseract status and Arabic/English language data."""
        return self.ocr_engine.check_status(configured_path)

    def analyze_pdf(
        self,
        pdf_path: str | Path,
        settings: ExtractionSettings,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> PDFAnalysisResult:
        """Analyze PDF pages and discover table headers."""
        status = self.check_tesseract(settings.tesseract_path)
        return self.analyzer.analyze(
            pdf_path=pdf_path,
            tesseract_ready=status.available and status.has_ara,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )

    def extract_records(
        self,
        pdf_path: str | Path,
        settings: ExtractionSettings,
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> ExtractionResult:
        """Run full extraction and initial pre-export validation."""
        result = self.extractor.extract(
            pdf_path=pdf_path,
            settings=settings,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )
        result.validation = self.validator.validate_records(
            result.records,
            settings=settings,
            expected_columns=result.column_names,
        )
        return result

    def recompute_numbering_and_stats(
        self, result: ExtractionResult, settings: ExtractionSettings
    ) -> ValidationReport:
        """Recalculate serial numbers, counts, and pre-export validation after user edits."""
        if settings.numbering.enabled:
            self.numbering.assign_serials(
                result.records, start_from=settings.numbering.start_from
            )
        else:
            for r in result.records:
                r.new_serial = None

        included = [r for r in result.records if r.included]
        result.stats.matched_records = len(included)
        result.stats.excluded_records = len(result.records) - len(included)
        result.stats.needs_review_count = sum(1 for r in included if r.needs_review)
        result.validation = self.validator.validate_records(
            result.records,
            settings=settings,
            expected_columns=result.column_names,
        )
        return result.validation
