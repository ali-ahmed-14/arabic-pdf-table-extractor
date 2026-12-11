"""Extraction, OCR, image enhancement, numbering, and layout settings dialog."""

from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from app.models.extraction_result import ExtractionSettings
from app.services.extraction_service import ExtractionService


class SettingsDialog(QDialog):
    """Full extraction, OCR, numbering, and PDF layout settings dialog."""

    def __init__(
        self,
        settings: ExtractionSettings,
        service: ExtractionService,
        available_columns: List[str] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("إعدادات الاستخراج والمعالجة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(620, 640)

        self.settings = ExtractionSettings.from_dict(settings.to_dict())
        self.service = service
        self.available_columns = available_columns or []
        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # 1. Entity & Matching group
        grp_entity = QGroupBox("إعدادات الجهة والمطابقة")
        form_ent = QFormLayout(grp_entity)

        self.entity_edit = QLineEdit()
        self.search_col_combo = QComboBox()
        self.search_col_combo.setEditable(True)
        self.search_col_combo.addItem("تلقائي (عمود الجهة)", "auto")
        for col_name in self.available_columns:
            self.search_col_combo.addItem(col_name, col_name)

        self.match_mode_combo = QComboBox()
        self.match_mode_combo.addItem("يحتوي على اسم الجهة (افتراضي)", "contains")
        self.match_mode_combo.addItem("مطابقة دقيقة", "exact")
        self.match_mode_combo.addItem("مطابقة تقريبية (Fuzzy - للمراجعة)", "fuzzy")

        self.fuzzy_spin = QDoubleSpinBox()
        self.fuzzy_spin.setRange(50.0, 100.0)
        self.fuzzy_spin.setSuffix(" %")

        form_ent.addRow("اسم الجهة المطلوبة:", self.entity_edit)
        form_ent.addRow("عمود البحث:", self.search_col_combo)
        form_ent.addRow("نوع المطابقة:", self.match_mode_combo)
        form_ent.addRow("عتبة المطابقة التقريبية:", self.fuzzy_spin)
        root.addWidget(grp_entity)

        # 2. OCR & Image Enhancement group
        grp_ocr = QGroupBox("إعدادات OCR وتحسين الصور (Tesseract محلي)")
        form_ocr = QFormLayout(grp_ocr)

        self.ocr_enabled_chk = QCheckBox("تفعيل OCR للصفحات المصورة والمختلطة")
        self.ocr_lang_combo = QComboBox()
        self.ocr_lang_combo.setEditable(True)
        self.ocr_lang_combo.addItems(["ara+eng", "ara", "eng"])

        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(150, 600)
        self.dpi_spin.setSingleStep(50)
        self.dpi_spin.setSuffix(" DPI")

        self.min_conf_spin = QDoubleSpinBox()
        self.min_conf_spin.setRange(0.0, 100.0)
        self.min_conf_spin.setSuffix(" %")

        tess_row = QHBoxLayout()
        self.tess_path_edit = QLineEdit()
        self.tess_path_edit.setPlaceholderText("اتركه فارغاً للاكتشاف التلقائي...")
        browse_tess_btn = QPushButton("استعراض...")
        browse_tess_btn.clicked.connect(self._browse_tesseract)
        test_tess_btn = QPushButton("فحص Tesseract")
        test_tess_btn.clicked.connect(self._test_tesseract)
        tess_row.addWidget(self.tess_path_edit, stretch=1)
        tess_row.addWidget(browse_tess_btn)
        tess_row.addWidget(test_tess_btn)

        self.tess_status_lbl = QLabel("")
        self.tess_status_lbl.setWordWrap(True)

        img_row = QHBoxLayout()
        self.denoise_chk = QCheckBox("إزالة الضوضاء")
        self.deskew_chk = QCheckBox("تصحيح الميلان")
        self.contrast_chk = QCheckBox("تحسين التباين")
        self.binarize_chk = QCheckBox("تحويل ثنائي للجدول")
        img_row.addWidget(self.denoise_chk)
        img_row.addWidget(self.deskew_chk)
        img_row.addWidget(self.contrast_chk)
        img_row.addWidget(self.binarize_chk)

        form_ocr.addRow(self.ocr_enabled_chk)
        form_ocr.addRow("لغة OCR:", self.ocr_lang_combo)
        form_ocr.addRow("دقة معالجة الصور:", self.dpi_spin)
        form_ocr.addRow("حد الثقة الأدنى للمراجعة:", self.min_conf_spin)
        form_ocr.addRow("مسار tesseract.exe:", tess_row)
        form_ocr.addRow("حالة المحرك:", self.tess_status_lbl)
        form_ocr.addRow("تحسينات الصورة:", img_row)
        root.addWidget(grp_ocr)

        # 3. Numbering & Layout group
        grp_num = QGroupBox("إعدادات عمود الترقيم والمظهر الأصلي")
        form_num = QFormLayout(grp_num)

        self.num_enabled_chk = QCheckBox("إضافة عمود الترقيم التسلسلي الجديد")
        self.num_header_edit = QLineEdit()
        self.num_width_spin = QDoubleSpinBox()
        self.num_width_spin.setRange(30.0, 140.0)
        self.num_width_spin.setSuffix(" pt")

        self.num_pos_combo = QComboBox()
        self.num_pos_combo.addItem("أقصى اليمين (موافق لاتجاه RTL)", "right")
        self.num_pos_combo.addItem("أقصى اليسار", "left")

        self.preserve_colors_chk = QCheckBox("المحافظة على ألوان الجدول الأصلية")
        self.preserve_page_size_chk = QCheckBox("المحافظة على أبعاد الصفحة الأصلية")

        form_num.addRow(self.num_enabled_chk)
        form_num.addRow("عنوان عمود الترقيم:", self.num_header_edit)
        form_num.addRow("عرض عمود الترقيم:", self.num_width_spin)
        form_num.addRow("موضع عمود الترقيم:", self.num_pos_combo)
        form_num.addRow(self.preserve_colors_chk)
        form_num.addRow(self.preserve_page_size_chk)
        root.addWidget(grp_num)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("حفظ الإعدادات")
        buttons.button(QDialogButtonBox.Cancel).setText("إلغاء")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _load_values(self) -> None:
        s = self.settings
        self.entity_edit.setText(s.target_entity)

        idx_col = self.search_col_combo.findData(s.search_column)
        if idx_col >= 0:
            self.search_col_combo.setCurrentIndex(idx_col)
        else:
            self.search_col_combo.setEditText(s.search_column)

        idx_mode = self.match_mode_combo.findData(s.match_mode)
        if idx_mode >= 0:
            self.match_mode_combo.setCurrentIndex(idx_mode)

        self.fuzzy_spin.setValue(s.fuzzy_threshold)
        self.ocr_enabled_chk.setChecked(s.ocr_enabled)
        self.ocr_lang_combo.setEditText(s.ocr_lang)
        self.dpi_spin.setValue(s.dpi)
        self.min_conf_spin.setValue(s.min_ocr_confidence)
        self.tess_path_edit.setText(s.tesseract_path)

        self.denoise_chk.setChecked(s.image_enhancement.denoise)
        self.deskew_chk.setChecked(s.image_enhancement.deskew)
        self.contrast_chk.setChecked(s.image_enhancement.enhance_contrast)
        self.binarize_chk.setChecked(s.image_enhancement.binarize)

        self.num_enabled_chk.setChecked(s.numbering.enabled)
        self.num_header_edit.setText(s.numbering.header_text)
        self.num_width_spin.setValue(s.numbering.column_width)
        idx_pos = self.num_pos_combo.findData(s.numbering.position)
        if idx_pos >= 0:
            self.num_pos_combo.setCurrentIndex(idx_pos)

        self.preserve_colors_chk.setChecked(s.export.preserve_colors)
        self.preserve_page_size_chk.setChecked(s.export.preserve_page_size)
        self._test_tesseract(show_popup=False)

    def _browse_tesseract(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "اختر tesseract.exe",
            r"C:\Program Files\Tesseract-OCR",
            "Executable (tesseract.exe);;All Files (*.*)",
        )
        if path:
            self.tess_path_edit.setText(path)
            self._test_tesseract(show_popup=False)

    def _test_tesseract(self, show_popup: bool = True) -> None:
        status = self.service.check_tesseract(self.tess_path_edit.text().strip())
        if not status.available:
            self.tess_status_lbl.setText(f"غير متاح: {status.error_message}")
            self.tess_status_lbl.setStyleSheet("color: #B91C1C;")
            if show_popup:
                QMessageBox.warning(
                    self,
                    "حالة Tesseract OCR",
                    f"{status.error_message}\n\n{status.install_instructions}",
                )
        else:
            langs_str = ", ".join(status.languages) if status.languages else "غير معروفة"
            ok_ara = "متوفرة" if status.has_ara else "غير متوفرة"
            msg = f"متاح ({status.version}) | العربية: {ok_ara} | اللغات: {langs_str}"
            self.tess_status_lbl.setText(msg)
            color = "#15803D" if status.has_ara else "#B45309"
            self.tess_status_lbl.setStyleSheet(f"color: {color};")
            if show_popup and not status.has_ara:
                QMessageBox.information(
                    self,
                    "تنبيه اللغة العربية في OCR",
                    f"{status.error_message}\n\n{status.install_instructions}",
                )

    def _on_accept(self) -> None:
        entity = self.entity_edit.text().strip()
        if not entity:
            QMessageBox.warning(self, "تنبيه", "يرجى إدخال اسم الجهة المطلوبة.")
            return

        self.settings.target_entity = entity
        col_data = self.search_col_combo.currentData()
        self.settings.search_column = (
            str(col_data) if col_data else self.search_col_combo.currentText().strip() or "auto"
        )
        self.settings.match_mode = str(self.match_mode_combo.currentData() or "contains")
        self.settings.fuzzy_threshold = float(self.fuzzy_spin.value())
        self.settings.ocr_enabled = self.ocr_enabled_chk.isChecked()
        self.settings.ocr_lang = self.ocr_lang_combo.currentText().strip() or "ara+eng"
        self.settings.dpi = int(self.dpi_spin.value())
        self.settings.min_ocr_confidence = float(self.min_conf_spin.value())
        self.settings.tesseract_path = self.tess_path_edit.text().strip()

        self.settings.image_enhancement.denoise = self.denoise_chk.isChecked()
        self.settings.image_enhancement.deskew = self.deskew_chk.isChecked()
        self.settings.image_enhancement.enhance_contrast = self.contrast_chk.isChecked()
        self.settings.image_enhancement.binarize = self.binarize_chk.isChecked()

        self.settings.numbering.enabled = self.num_enabled_chk.isChecked()
        self.settings.numbering.header_text = (
            self.num_header_edit.text().strip() or "التسلسل الجديد"
        )
        self.settings.numbering.column_width = float(self.num_width_spin.value())
        self.settings.numbering.position = str(self.num_pos_combo.currentData() or "right")

        self.settings.export.preserve_colors = self.preserve_colors_chk.isChecked()
        self.settings.export.preserve_page_size = self.preserve_page_size_chk.isChecked()
        self.accept()
