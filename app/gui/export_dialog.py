"""Export dialog with output folder, filename, progress, validation, and open file."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)
from PySide6.QtCore import QUrl

from app.gui.workers import ExportWorker
from app.models.extraction_result import (
    ExportResult,
    ExtractionResult,
    ExtractionSettings,
)
from app.services.export_service import ExportService
from app.utils.validators import validate_output_target


class ExportDialog(QDialog):
    """Handles PDF (+ optional CSV) export, validation display, and opening result."""

    export_completed = Signal(object)

    def __init__(
        self,
        extraction_result: ExtractionResult,
        settings: ExtractionSettings,
        export_service: ExportService,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("تصدير ملف PDF الناتج")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(560, 420)

        self.extraction_result = extraction_result
        self.settings = settings
        self.export_service = export_service
        self._worker: Optional[ExportWorker] = None
        self._last_export: Optional[ExportResult] = None

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        grp_target = QGroupBox("إعدادات الحفظ")
        form = QFormLayout(grp_target)

        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit(str(self.export_service.default_output_dir(self.settings)))
        browse_dir_btn = QPushButton("اختيار مجلد...")
        browse_dir_btn.clicked.connect(self._browse_dir)
        dir_row.addWidget(self.dir_edit, stretch=1)
        dir_row.addWidget(browse_dir_btn)

        self.filename_edit = QLineEdit(self.export_service.default_filename())

        included_cnt = sum(1 for r in self.extraction_result.records if r.included)
        est_pages = self.export_service.estimate_output_pages(self.extraction_result)

        self.count_label = QLabel(f"{included_cnt} سجل")
        self.pages_label = QLabel(f"حوالي {est_pages} صفحة")
        self.csv_chk = QCheckBox("إنشاء تقرير CSV مرافق بترميز UTF-8 BOM (اختياري)")
        self.csv_chk.setChecked(self.settings.export.export_csv)
        self.open_after_chk = QCheckBox("فتح ملف PDF الناتج تلقائياً بعد الانتهاء")
        self.open_after_chk.setChecked(self.settings.export.open_after_export)

        form.addRow("مجلد الحفظ:", dir_row)
        form.addRow("اسم ملف PDF:", self.filename_edit)
        form.addRow("عدد السجلات المشمولة:", self.count_label)
        form.addRow("عدد الصفحات المتوقع:", self.pages_label)
        form.addRow(self.csv_chk)
        form.addRow(self.open_after_chk)
        root.addWidget(grp_target)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.status_label = QLabel("جاهز للتصدير.")
        root.addWidget(self.progress_bar)
        root.addWidget(self.status_label)

        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("بدء التصدير")
        self.start_btn.setObjectName("PrimaryBtn")
        self.start_btn.clicked.connect(self._start_export)

        self.cancel_btn = QPushButton("إلغاء")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_export)

        self.open_pdf_btn = QPushButton("فتح ملف النتيجة")
        self.open_pdf_btn.setObjectName("AccentBtn")
        self.open_pdf_btn.setEnabled(False)
        self.open_pdf_btn.clicked.connect(self._open_output_pdf)

        self.close_btn = QPushButton("إغلاق")
        self.close_btn.clicked.connect(self.accept)

        btn_row.addWidget(self.start_btn)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.open_pdf_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.close_btn)
        root.addLayout(btn_row)

    def _browse_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "اختر مجلد الحفظ", self.dir_edit.text())
        if folder:
            self.dir_edit.setText(folder)

    def _start_export(self) -> None:
        ok, err, out_path = validate_output_target(
            self.dir_edit.text().strip(),
            self.filename_edit.text().strip(),
            self.extraction_result.source_pdf,
        )
        if not ok:
            QMessageBox.warning(self, "خطأ في مسار الحفظ", err)
            return

        if out_path.exists():
            ans = QMessageBox.question(
                self,
                "تأكيد الاستبدال",
                f"الملف '{out_path.name}' موجود بالفعل. هل تريد استبداله؟",
            )
            if ans != QMessageBox.Yes:
                return

        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.open_pdf_btn.setEnabled(False)
        self.progress_bar.setValue(0)

        self._worker = ExportWorker(
            export_service=self.export_service,
            extraction_result=self.extraction_result,
            output_pdf_path=out_path,
            settings=self.settings,
            export_csv=self.csv_chk.isChecked(),
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_result.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _cancel_export(self) -> None:
        if self._worker:
            self._worker.cancel()
            self.status_label.setText("جاري إلغاء التصدير...")

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.status_label.setText(msg)

    def _on_finished(self, result: ExportResult) -> None:
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self._last_export = result

        if not result.success:
            self.status_label.setText(result.error_message or "فشل التصدير.")
            QMessageBox.warning(self, "تنبيه التصدير", result.error_message or "فشل التصدير.")
            return

        val_ok = bool(result.validation_report and result.validation_report.overall_passed)
        self.progress_bar.setValue(100)
        self.open_pdf_btn.setEnabled(True)
        self.status_label.setText(
            f"تم التصدير بنجاح ({result.exported_count} سجل في {result.total_output_pages} صفحة) | "
            + ("التحقق: ناجح" if val_ok else "التحقق: توجد تنبيهات في التقرير")
        )
        self.export_completed.emit(result)

        if self.open_after_chk.isChecked():
            self._open_output_pdf()

    def _on_failed(self, err: str) -> None:
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.status_label.setText(err)
        QMessageBox.critical(self, "خطأ", err)

    def _open_output_pdf(self) -> None:
        if self._last_export and self._last_export.output_pdf_path:
            p = Path(self._last_export.output_pdf_path)
            if p.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
