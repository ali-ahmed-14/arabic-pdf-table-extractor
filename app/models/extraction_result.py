"""Settings, analysis, validation, export, and extraction result models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.models.record import ExtractedRecord
from app.models.table import BBox, ColumnInfo


@dataclass
class ImageEnhancementSettings:
    denoise: bool = True
    deskew: bool = True
    enhance_contrast: bool = True
    binarize: bool = True


@dataclass
class NumberingSettings:
    enabled: bool = True
    header_text: str = "التسلسل الجديد"
    column_width: float = 54.0
    position: str = "right"  # "right" for RTL
    start_from: int = 1


@dataclass
class ExportSettings:
    preserve_colors: bool = True
    preserve_page_size: bool = True
    export_csv: bool = False
    open_after_export: bool = True
    default_output_dir: str = "output"


@dataclass
class ExtractionSettings:
    target_entity: str = "ذمار"
    search_column: str = "auto"
    match_mode: str = "contains"  # "exact" | "contains" | "fuzzy"
    fuzzy_threshold: float = 80.0
    ocr_enabled: bool = True
    ocr_lang: str = "ara+eng"
    tesseract_path: str = ""
    dpi: int = 300
    min_ocr_confidence: float = 70.0
    image_enhancement: ImageEnhancementSettings = field(
        default_factory=ImageEnhancementSettings
    )
    numbering: NumberingSettings = field(default_factory=NumberingSettings)
    export: ExportSettings = field(default_factory=ExportSettings)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExtractionSettings":
        img_data = data.get("image_enhancement", {}) or {}
        num_data = data.get("numbering", {}) or {}
        exp_data = data.get("export", {}) or {}
        return cls(
            target_entity=str(data.get("target_entity", "ذمار")),
            search_column=str(data.get("search_column", "auto")),
            match_mode=str(data.get("match_mode", "contains")),
            fuzzy_threshold=float(data.get("fuzzy_threshold", 80.0)),
            ocr_enabled=bool(data.get("ocr_enabled", True)),
            ocr_lang=str(data.get("ocr_lang", "ara+eng")),
            tesseract_path=str(data.get("tesseract_path", "")),
            dpi=int(data.get("dpi", 300)),
            min_ocr_confidence=float(data.get("min_ocr_confidence", 70.0)),
            image_enhancement=ImageEnhancementSettings(
                denoise=bool(img_data.get("denoise", True)),
                deskew=bool(img_data.get("deskew", True)),
                enhance_contrast=bool(img_data.get("enhance_contrast", True)),
                binarize=bool(img_data.get("binarize", True)),
            ),
            numbering=NumberingSettings(
                enabled=bool(num_data.get("enabled", True)),
                header_text=str(num_data.get("header_text", "التسلسل الجديد")),
                column_width=float(num_data.get("column_width", 54.0)),
                position=str(num_data.get("position", "right")),
                start_from=int(num_data.get("start_from", 1)),
            ),
            export=ExportSettings(
                preserve_colors=bool(exp_data.get("preserve_colors", True)),
                preserve_page_size=bool(exp_data.get("preserve_page_size", True)),
                export_csv=bool(exp_data.get("export_csv", False)),
                open_after_export=bool(exp_data.get("open_after_export", True)),
                default_output_dir=str(exp_data.get("default_output_dir", "output")),
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "app_name": "Dhamar PDF Records Extractor",
            "app_name_ar": "مستخرج سجلات ذمار من PDF",
            "version": "1.0.0",
            "target_entity": self.target_entity,
            "search_column": self.search_column,
            "match_mode": self.match_mode,
            "fuzzy_threshold": self.fuzzy_threshold,
            "ocr_enabled": self.ocr_enabled,
            "ocr_lang": self.ocr_lang,
            "tesseract_path": self.tesseract_path,
            "dpi": self.dpi,
            "min_ocr_confidence": self.min_ocr_confidence,
            "image_enhancement": {
                "denoise": self.image_enhancement.denoise,
                "deskew": self.image_enhancement.deskew,
                "enhance_contrast": self.image_enhancement.enhance_contrast,
                "binarize": self.image_enhancement.binarize,
            },
            "numbering": {
                "enabled": self.numbering.enabled,
                "header_text": self.numbering.header_text,
                "column_width": self.numbering.column_width,
                "position": self.numbering.position,
                "start_from": self.numbering.start_from,
            },
            "export": {
                "preserve_colors": self.export.preserve_colors,
                "preserve_page_size": self.export.preserve_page_size,
                "export_csv": self.export.export_csv,
                "open_after_export": self.export.open_after_export,
                "default_output_dir": self.export.default_output_dir,
            },
        }


@dataclass
class PageAnalysis:
    page_num: int  # 0-based
    page_type: str  # "text" | "scanned" | "mixed" | "empty"
    text_char_count: int = 0
    word_count: int = 0
    image_count: int = 0
    image_coverage: float = 0.0
    width: float = 595.0
    height: float = 842.0


@dataclass
class PDFAnalysisResult:
    file_path: str
    file_name: str
    total_pages: int
    pdf_type: str  # "text" | "scanned" | "mixed" | "empty"
    text_pages: int = 0
    scanned_pages: int = 0
    mixed_pages: int = 0
    empty_pages: int = 0
    detected_columns: List[ColumnInfo] = field(default_factory=list)
    pages: List[PageAnalysis] = field(default_factory=list)
    tesseract_ready: bool = False
    warnings: List[str] = field(default_factory=list)


@dataclass
class ExtractionStats:
    pages_scanned: int = 0
    text_pages: int = 0
    scanned_pages: int = 0
    mixed_pages: int = 0
    total_rows_discovered: int = 0
    matched_records: int = 0
    excluded_records: int = 0
    needs_review_count: int = 0
    ocr_errors: int = 0
    processing_seconds: float = 0.0


@dataclass
class ValidationCheck:
    code: str
    title: str
    passed: bool
    severity: str = "error"  # "error" | "warning"
    details: str = ""


@dataclass
class ValidationReport:
    overall_passed: bool
    checks: List[ValidationCheck] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


@dataclass
class ExportLayoutItem:
    output_page: int  # 0-based
    record_id: str
    new_serial: Optional[int]
    row_rect: BBox
    serial_rect: Optional[BBox]
    header_rect: Optional[BBox]
    page_width: float
    page_height: float


@dataclass
class ExportResult:
    success: bool
    output_pdf_path: str = ""
    output_csv_path: str = ""
    exported_count: int = 0
    total_output_pages: int = 0
    layout_items: List[ExportLayoutItem] = field(default_factory=list)
    validation_report: Optional[ValidationReport] = None
    error_message: str = ""


@dataclass
class ExtractionResult:
    source_pdf: str
    target_entity: str
    analysis: Optional[PDFAnalysisResult]
    records: List[ExtractedRecord] = field(default_factory=list)
    column_names: List[str] = field(default_factory=list)
    stats: ExtractionStats = field(default_factory=ExtractionStats)
    validation: Optional[ValidationReport] = None
    errors: List[str] = field(default_factory=list)
    cancelled: bool = False
