"""Reports & Validation screen showing extraction metrics and 10-point check results."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.extraction_result import ExportResult, ExtractionResult
from app.services.report_service import ReportService


class ReportWidget(QWidget):
    """Displays extraction statistics, OCR errors, timing, and Validation Engine checks."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._extraction: Optional[ExtractionResult] = None
        self._export: Optional[ExportResult] = None
        self._cards: dict[str, QLabel] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # Metric cards grid
        cards_grp = QGroupBox("ملخص إحصائيات الفحص والاستخراج")
        grid = QGridLayout(cards_grp)

        card_defs = [
            ("pages_scanned", "الصفحات المفحوصة"),
            ("text_pages", "الصفحات النصية"),
            ("scanned_pages", "الصفحات المصورة"),
            ("total_rows_discovered", "السجلات المكتشفة"),
            ("matched_records", "السجلات المطابقة"),
            ("excluded_records", "السجلات المستبعدة"),
            ("needs_review_count", "تحتاج مراجعة"),
            ("ocr_errors", "أخطاء OCR"),
            ("processing_seconds", "زمن المعالجة (ث)"),
        ]

        for idx, (key, title) in enumerate(card_defs):
            frame = QFrame()
            frame.setObjectName("StatCard")
            fl = QVBoxLayout(frame)
            t_lbl = QLabel(title)
            t_lbl.setStyleSheet("color: #64748B; font-size: 9pt;")
            v_lbl = QLabel("0")
            v_lbl.setStyleSheet("color: #0F4C5C; font-size: 14pt; font-weight: bold;")
            fl.addWidget(t_lbl)
            fl.addWidget(v_lbl)
            self._cards[key] = v_lbl
            grid.addWidget(frame, idx // 3, idx % 3)

        root.addWidget(cards_grp)

        # Validation table
        val_grp = QGroupBox("نتائج نظام التحقق الإلزامي (Validation Engine)")
        val_layout = QVBoxLayout(val_grp)
        self.val_table = QTableWidget()
        self.val_table.setColumnCount(3)
        self.val_table.setHorizontalHeaderLabels(["الفحص", "الحالة", "التفاصيل"])
        self.val_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.val_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.val_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        val_layout.addWidget(self.val_table)
        root.addWidget(val_grp, stretch=1)

        btn_row = QHBoxLayout()
        self.save_report_btn = QPushButton("حفظ التقرير النصي (.txt)")
        self.save_report_btn.clicked.connect(self._save_report)
        self.save_report_btn.setEnabled(False)
        btn_row.addStretch()
        btn_row.addWidget(self.save_report_btn)
        root.addLayout(btn_row)

    def update_report(
        self,
        extraction: Optional[ExtractionResult],
        export_res: Optional[ExportResult] = None,
    ) -> None:
        self._extraction = extraction
        self._export = export_res
        if extraction is None:
            for lbl in self._cards.values():
                lbl.setText("0")
            self.val_table.setRowCount(0)
            self.save_report_btn.setEnabled(False)
            return

        summary = ReportService.build_summary_dict(extraction, export_res)
        for k, lbl in self._cards.items():
            lbl.setText(str(summary.get(k, 0)))

        checks = extraction.validation.checks if extraction.validation else []
        self.val_table.setRowCount(len(checks))
        for i, chk in enumerate(checks):
            t_it = QTableWidgetItem(chk.title)
            t_it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)

            if chk.passed:
                s_txt = "ناجح"
                s_col = QColor("#DCFCE7")
            elif chk.severity == "warning":
                s_txt = "تحذير"
                s_col = QColor("#FEF3C7")
            else:
                s_txt = "فشل"
                s_col = QColor("#FEE2E2")

            s_it = QTableWidgetItem(s_txt)
            s_it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            s_it.setTextAlignment(Qt.AlignCenter)
            s_it.setBackground(s_col)

            d_it = QTableWidgetItem(chk.details)
            d_it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)

            self.val_table.setItem(i, 0, t_it)
            self.val_table.setItem(i, 1, s_it)
            self.val_table.setItem(i, 2, d_it)

        self.save_report_btn.setEnabled(True)

    def _save_report(self) -> None:
        if self._extraction is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "حفظ التقرير",
            "Dhamar_Extraction_Report.txt",
            "Text Files (*.txt)",
        )
        if path:
            ReportService.save_text_report(self._extraction, path, self._export)
            QMessageBox.information(self, "تم الحفظ", f"تم حفظ التقرير بنجاح:\n{path}")
