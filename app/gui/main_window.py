"""Main application window for Dhamar PDF Records Extractor (Arabic RTL)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.gui.export_dialog import ExportDialog
from app.gui.file_selection import FileSelectionWidget
from app.gui.preview_window import PreviewWidget
from app.gui.report_window import ReportWidget
from app.gui.settings_dialog import SettingsDialog
from app.gui.styles import APP_STYLESHEET
from app.gui.workers import AnalyzeWorker, ExtractWorker
from app.models.extraction_result import (
    ExportResult,
    ExtractionResult,
    ExtractionSettings,
    PDFAnalysisResult,
)
from app.services.export_service import ExportService
from app.services.extraction_service import ExtractionService
from app.utils.file_manager import FileManager
from app.utils.logger import (
    get_logger,
    register_ui_log_callback,
    unregister_ui_log_callback,
)
from app.utils.resource_paths import get_resource_path

logger = get_logger("main_window")


class MainWindow(QMainWindow):
    """Primary desktop window integrating analysis, extraction, preview, export, and reports."""

    _log_signal = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Dhamar PDF Records Extractor — مستخرج سجلات ذمار")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1160, 780)
        self.setStyleSheet(APP_STYLESHEET)

        icon_path = get_resource_path("assets/icons/app_icon.png")
        if not icon_path.exists():
            icon_path = get_resource_path("assets/icons/app_icon.svg")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.service = ExtractionService()
        self.export_service = ExportService()
        self.file_manager = FileManager()
        self.settings: ExtractionSettings = self.service.load_settings()

        self._analysis: Optional[PDFAnalysisResult] = None
        self._extraction: Optional[ExtractionResult] = None
        self._last_export: Optional[ExportResult] = None
        self._active_worker: Optional[AnalyzeWorker | ExtractWorker] = None

        self._build_ui()
        self._log_signal.connect(self._append_log)
        register_ui_log_callback(self._append_log_safe)
        self._check_tesseract_startup()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        # Header Banner
        banner = QFrame()
        banner.setObjectName("HeaderBanner")
        banner_layout = QHBoxLayout(banner)
        banner_layout.setContentsMargins(16, 10, 16, 10)

        logo_lbl = QLabel()
        icon_path = get_resource_path("assets/icons/app_icon.png")
        if not icon_path.exists():
            icon_path = get_resource_path("assets/icons/app_icon.svg")
        if icon_path.exists():
            logo_lbl.setPixmap(QIcon(str(icon_path)).pixmap(44, 44))

        title_col = QVBoxLayout()
        title_lbl = QLabel("مستخرج سجلات ذمار من PDF — Dhamar PDF Records Extractor")
        title_lbl.setObjectName("AppTitle")
        sub_lbl = QLabel(
            "استخراج الجداول الإدارية العربية وتصفيتها حسب الجهة مع الحفاظ على الشكل الأصلي والترقيم التسلسلي"
        )
        sub_lbl.setObjectName("AppSubtitle")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)

        self.settings_btn = QPushButton("إعدادات الاستخراج و OCR")
        self.settings_btn.clicked.connect(self._open_settings)

        banner_layout.addWidget(logo_lbl)
        banner_layout.addLayout(title_col, stretch=1)
        banner_layout.addWidget(self.settings_btn)
        main_layout.addWidget(banner)

        # Tabs: Main Control / Preview / Reports
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, stretch=1)

        # --- Tab 1: Home / Main Control ---
        home_tab = QWidget()
        home_layout = QVBoxLayout(home_tab)

        self.file_widget = FileSelectionWidget()
        self.file_widget.file_selected.connect(self._on_file_selected)
        self.file_widget.validation_failed.connect(
            lambda err: QMessageBox.warning(self, "ملف غير صالح", err)
        )
        home_layout.addWidget(self.file_widget)

        # Entity & Controls group
        ctrl_grp = QGroupBox("خيارات الجهة والتنفيذ")
        ctrl_layout = QVBoxLayout(ctrl_grp)

        row_inputs = QHBoxLayout()
        self.entity_edit = QLineEdit(self.settings.target_entity)
        self.entity_edit.setPlaceholderText("مثال: ذمار")

        self.match_combo = QComboBox()
        self.match_combo.addItem("يحتوي على اسم الجهة (افتراضي)", "contains")
        self.match_combo.addItem("مطابقة دقيقة", "exact")
        self.match_combo.addItem("مطابقة تقريبية (Fuzzy - للمراجعة)", "fuzzy")
        idx_mode = self.match_combo.findData(self.settings.match_mode)
        if idx_mode >= 0:
            self.match_combo.setCurrentIndex(idx_mode)

        row_inputs.addWidget(QLabel("الجهة المطلوبة:"))
        row_inputs.addWidget(self.entity_edit, stretch=2)
        row_inputs.addWidget(QLabel("نمط المطابقة:"))
        row_inputs.addWidget(self.match_combo, stretch=1)
        ctrl_layout.addLayout(row_inputs)

        row_btns = QHBoxLayout()
        self.analyze_btn = QPushButton("تحليل الملف")
        self.analyze_btn.setEnabled(False)
        self.analyze_btn.clicked.connect(self._start_analysis)

        self.extract_btn = QPushButton("بدء الاستخراج")
        self.extract_btn.setObjectName("PrimaryBtn")
        self.extract_btn.setEnabled(False)
        self.extract_btn.clicked.connect(self._start_extraction)

        self.cancel_btn = QPushButton("إلغاء المعالجة")
        self.cancel_btn.setObjectName("DangerBtn")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_operation)

        self.export_btn = QPushButton("تصدير ملف PDF...")
        self.export_btn.setObjectName("AccentBtn")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._open_export_dialog)

        row_btns.addWidget(self.analyze_btn)
        row_btns.addWidget(self.extract_btn)
        row_btns.addWidget(self.cancel_btn)
        row_btns.addStretch()
        row_btns.addWidget(self.export_btn)
        ctrl_layout.addLayout(row_btns)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.status_label = QLabel("يرجى اختيار ملف PDF للبدء.")
        ctrl_layout.addWidget(self.progress_bar)
        ctrl_layout.addWidget(self.status_label)
        home_layout.addWidget(ctrl_grp)

        # Operations log
        log_grp = QGroupBox("سجل العمليات")
        log_layout = QVBoxLayout(log_grp)
        self.log_box = QTextEdit()
        self.log_box.setObjectName("LogBox")
        self.log_box.setReadOnly(True)
        log_layout.addWidget(self.log_box)
        home_layout.addWidget(log_grp, stretch=1)

        # --- Tab 2: Preview ---
        self.preview_widget = PreviewWidget(self.service)
        self.preview_widget.records_changed.connect(self._on_preview_records_changed)

        # --- Tab 3: Reports ---
        self.report_widget = ReportWidget()

        self.tabs.addTab(home_tab, "الشاشة الرئيسية")
        self.tabs.addTab(self.preview_widget, "معاينة النتائج والمراجعة")
        self.tabs.addTab(self.report_widget, "التقارير والتحقق")

    def _check_tesseract_startup(self) -> None:
        status = self.service.check_tesseract(self.settings.tesseract_path)
        if not status.available:
            self._append_log(
                "تنبيه OCR: برنامج Tesseract غير متاح حالياً. يمكنك معالجة ملفات PDF النصية أو ضبط مساره من الإعدادات."
            )
        elif not status.has_ara:
            self._append_log(
                "تنبيه OCR: Tesseract متاح ولكن بيانات اللغة العربية (ara.traineddata) غير موجودة."
            )
        else:
            self._append_log(
                f"جاهز: Tesseract ({status.version}) يدعم العربية والإنجليزية."
            )

    def _on_file_selected(self, path: str) -> None:
        self._analysis = None
        self._extraction = None
        self._last_export = None
        self.analyze_btn.setEnabled(True)
        self.extract_btn.setEnabled(True)
        self.export_btn.setEnabled(False)
        self.preview_widget.load_result(None, self.settings)
        self.report_widget.update_report(None, None)
        self.progress_bar.setValue(0)
        self.status_label.setText("تم اختيار الملف. يمكنك تحليله أو بدء الاستخراج مباشرة.")
        self._append_log(f"تم اختيار الملف: {path}")

    def _sync_quick_settings(self) -> None:
        entity = self.entity_edit.text().strip() or "ذمار"
        self.settings.target_entity = entity
        self.settings.match_mode = str(self.match_combo.currentData() or "contains")
        self.service.save_settings(self.settings)

    def _set_busy(self, busy: bool) -> None:
        self.analyze_btn.setEnabled(not busy and bool(self.file_widget.selected_path))
        self.extract_btn.setEnabled(not busy and bool(self.file_widget.selected_path))
        self.settings_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)
        self.export_btn.setEnabled(not busy and self._extraction is not None)

    def _start_analysis(self) -> None:
        pdf_path = self.file_widget.selected_path
        if not pdf_path:
            return
        self._sync_quick_settings()
        self._set_busy(True)
        self.progress_bar.setValue(0)
        worker = AnalyzeWorker(self.service, pdf_path, self.settings)
        worker.progress.connect(self._on_worker_progress)
        worker.log_message.connect(self._append_log)
        worker.finished_result.connect(self._on_analysis_finished)
        worker.failed.connect(self._on_worker_failed)
        self._active_worker = worker
        worker.start()

    def _on_analysis_finished(self, analysis: PDFAnalysisResult) -> None:
        self._analysis = analysis
        self._active_worker = None
        self._set_busy(False)
        self.file_widget.update_analysis(analysis)
        self.progress_bar.setValue(100)
        cols_txt = (
            " | ".join(c.name for c in analysis.detected_columns)
            if analysis.detected_columns
            else "سيتم اكتشافها أثناء الاستخراج"
        )
        self.status_label.setText(f"اكتمل التحليل. الأعمدة المكتشفة: {cols_txt}")
        self._append_log(
            f"نتيجة التحليل: {analysis.total_pages} صفحة ({analysis.pdf_type}) | الأعمدة: {cols_txt}"
        )
        for w in analysis.warnings:
            self._append_log(f"تحذير: {w}")

    def _start_extraction(self) -> None:
        pdf_path = self.file_widget.selected_path
        if not pdf_path:
            return
        self._sync_quick_settings()
        self._set_busy(True)
        self.progress_bar.setValue(0)
        worker = ExtractWorker(self.service, pdf_path, self.settings)
        worker.progress.connect(self._on_worker_progress)
        worker.log_message.connect(self._append_log)
        worker.finished_result.connect(self._on_extraction_finished)
        worker.failed.connect(self._on_worker_failed)
        self._active_worker = worker
        worker.start()

    def _on_extraction_finished(self, result: ExtractionResult) -> None:
        self._extraction = result
        self._active_worker = None
        if result.analysis:
            self.file_widget.update_analysis(result.analysis)
        self._set_busy(False)
        self.progress_bar.setValue(100 if not result.cancelled else 0)

        self.preview_widget.load_result(result, self.settings)
        self.report_widget.update_report(result, None)

        msg = (
            f"اكتمل الاستخراج: {len(result.records)} سجل مطابق "
            f"(تحتاج مراجعة: {result.stats.needs_review_count}) خلال {result.stats.processing_seconds}ث."
        )
        self.status_label.setText(msg)
        self._append_log(msg)

        if result.records:
            self.tabs.setCurrentIndex(1)  # Switch to Preview for mandatory review before export
        else:
            QMessageBox.information(
                self,
                "نتيجة الاستخراج",
                f"لم يتم العثور على سجلات مطابقة للجهة '{self.settings.target_entity}'.",
            )

    def _on_worker_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.status_label.setText(msg)

    def _on_worker_failed(self, err: str) -> None:
        self._active_worker = None
        self._set_busy(False)
        self.status_label.setText(err)
        self._append_log(f"خطأ: {err}")
        QMessageBox.critical(self, "خطأ في المعالجة", err)

    def _cancel_operation(self) -> None:
        if self._active_worker is not None:
            self._active_worker.cancel()
            self.status_label.setText("جاري إيقاف العملية بأمان...")
            self._append_log("طلب المستخدم إيقاف العملية...")

    def _open_settings(self) -> None:
        cols = (
            [c.name for c in self._analysis.detected_columns]
            if self._analysis and self._analysis.detected_columns
            else (self._extraction.column_names if self._extraction else [])
        )
        dlg = SettingsDialog(self.settings, self.service, available_columns=cols, parent=self)
        if dlg.exec():
            self.settings = dlg.settings
            self.service.save_settings(self.settings)
            self.entity_edit.setText(self.settings.target_entity)
            idx_mode = self.match_combo.findData(self.settings.match_mode)
            if idx_mode >= 0:
                self.match_combo.setCurrentIndex(idx_mode)
            if self._extraction is not None:
                self.service.recompute_numbering_and_stats(self._extraction, self.settings)
                self.preview_widget.load_result(self._extraction, self.settings)
                self.report_widget.update_report(self._extraction, self._last_export)
            self._append_log("تم تحديث وحفظ إعدادات الاستخراج.")

    def _on_preview_records_changed(self) -> None:
        if self._extraction is not None:
            self.report_widget.update_report(self._extraction, self._last_export)

    def _open_export_dialog(self) -> None:
        if self._extraction is None:
            return
        included = [r for r in self._extraction.records if r.included]
        if not included:
            QMessageBox.warning(self, "تنبيه", "لا توجد سجلات مشمولة للتصدير.")
            return

        dlg = ExportDialog(
            extraction_result=self._extraction,
            settings=self.settings,
            export_service=self.export_service,
            parent=self,
        )
        dlg.export_completed.connect(self._on_export_completed)
        dlg.exec()

    def _on_export_completed(self, export_res: ExportResult) -> None:
        self._last_export = export_res
        self.report_widget.update_report(self._extraction, export_res)
        self._append_log(
            f"تم تصدير {export_res.exported_count} سجل إلى: {export_res.output_pdf_path}"
        )

    def _append_log(self, message: str) -> None:
        self.log_box.append(message)

    def _append_log_safe(self, message: str) -> None:
        """Thread-safe log forwarding into the GUI operations log."""
        try:
            self._log_signal.emit(message)
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        unregister_ui_log_callback(self._append_log_safe)
        if self._active_worker is not None and self._active_worker.isRunning():
            self._active_worker.cancel()
            self._active_worker.wait(2000)
        self.file_manager.cleanup_all()
        super().closeEvent(event)
