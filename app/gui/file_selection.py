"""PDF file selection widget with drag-and-drop and metadata badges."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app.models.extraction_result import PDFAnalysisResult
from app.utils.validators import validate_pdf_path


class FileSelectionWidget(QGroupBox):
    """Widget for picking a PDF file and displaying its path, page count, and type."""

    file_selected = Signal(str)
    validation_failed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__("اختيار ملف PDF المصدر", parent)
        self.setAcceptDrops(True)
        self._current_path: str = ""
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        row1 = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.path_edit.setPlaceholderText("اسحب ملف PDF هنا أو اضغط على زر اختيار ملف...")
        self.browse_btn = QPushButton("اختيار ملف PDF")
        self.browse_btn.setObjectName("PrimaryBtn")
        self.browse_btn.clicked.connect(self._on_browse)

        row1.addWidget(self.path_edit, stretch=1)
        row1.addWidget(self.browse_btn)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.file_name_label = QLabel("اسم الملف: —")
        self.pages_label = QLabel("عدد الصفحات: —")
        self.type_badge = QLabel("نوع الملف: غير محلل بعد")
        self.type_badge.setAlignment(Qt.AlignCenter)

        row2.addWidget(self.file_name_label, stretch=2)
        row2.addWidget(self.pages_label, stretch=1)
        row2.addWidget(self.type_badge, stretch=1)
        layout.addLayout(row2)

    @property
    def selected_path(self) -> str:
        return self._current_path

    def _on_browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "اختر ملف PDF",
            "",
            "ملفات PDF (*.pdf)",
        )
        if path:
            self.set_file(path)

    def set_file(self, path: str) -> None:
        ok, err = validate_pdf_path(path)
        if not ok:
            self.validation_failed.emit(err)
            return

        self._current_path = str(Path(path))
        self.path_edit.setText(self._current_path)
        self.file_name_label.setText(f"اسم الملف: {Path(path).name}")
        self.pages_label.setText("عدد الصفحات: جاري الانتظار...")
        self.type_badge.setObjectName("")
        self.type_badge.setText("نوع الملف: جاهز للتحليل")
        self.type_badge.style().polish(self.type_badge)
        self.file_selected.emit(self._current_path)

    def update_analysis(self, analysis: PDFAnalysisResult) -> None:
        self.file_name_label.setText(f"اسم الملف: {analysis.file_name}")
        self.pages_label.setText(
            f"عدد الصفحات: {analysis.total_pages} (نصية: {analysis.text_pages} | مصورة: {analysis.scanned_pages})"
        )
        type_map = {
            "text": ("نصي (Text PDF)", "BadgeText"),
            "scanned": ("مصور (Scanned PDF)", "BadgeScanned"),
            "mixed": ("مختلط (Mixed PDF)", "BadgeMixed"),
            "empty": ("فارغ", ""),
        }
        label_txt, obj_name = type_map.get(analysis.pdf_type, (analysis.pdf_type, ""))
        self.type_badge.setText(f"النوع المكتشف: {label_txt}")
        self.type_badge.setObjectName(obj_name)
        self.type_badge.style().unpolish(self.type_badge)
        self.type_badge.style().polish(self.type_badge)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        if urls:
            local = urls[0].toLocalFile()
            if local:
                self.set_file(local)
