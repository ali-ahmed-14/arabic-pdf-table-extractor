"""Interactive Preview Window for reviewing, searching, excluding, and inspecting rows."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.core.pdf_loader import PDFLoader
from app.models.extraction_result import ExtractionResult, ExtractionSettings
from app.models.record import ExtractedRecord
from app.services.extraction_service import ExtractionService


class PreviewWidget(QWidget):
    """Displays extracted records with search, pagination, exclusion, and row image preview."""

    records_changed = Signal()

    PAGE_SIZE = 50

    def __init__(self, service: ExtractionService, parent=None) -> None:
        super().__init__(parent)
        self.service = service
        self._result: Optional[ExtractionResult] = None
        self._settings: ExtractionSettings = ExtractionSettings()
        self._filtered_records: List[ExtractedRecord] = []
        self._current_page: int = 1
        self._updating_table = False
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # Top toolbar: search, filter, actions, counters
        top_bar = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("بحث بالاسم، الجهة، الرقم الأصلي...")
        self.search_edit.textChanged.connect(self._apply_filters)

        self.filter_combo = QComboBox()
        self.filter_combo.addItem("الكل", "all")
        self.filter_combo.addItem("المشمولة فقط", "included")
        self.filter_combo.addItem("المستبعدة فقط", "excluded")
        self.filter_combo.addItem("تحتاج مراجعة (غير مؤكدة)", "review")
        self.filter_combo.currentIndexChanged.connect(self._apply_filters)

        self.exclude_btn = QPushButton("استبعاد المحدد")
        self.exclude_btn.clicked.connect(lambda: self._set_selected_included(False))
        self.include_btn = QPushButton("إعادة تضمين المحدد")
        self.include_btn.clicked.connect(lambda: self._set_selected_included(True))

        top_bar.addWidget(QLabel("بحث:"))
        top_bar.addWidget(self.search_edit, stretch=2)
        top_bar.addWidget(QLabel("تصفية:"))
        top_bar.addWidget(self.filter_combo, stretch=1)
        top_bar.addWidget(self.exclude_btn)
        top_bar.addWidget(self.include_btn)
        root.addLayout(top_bar)

        # Summary bar
        self.summary_label = QLabel("لا توجد نتائج محملة بعد.")
        self.summary_label.setStyleSheet("font-weight: bold; color: #0F4C5C; padding: 4px;")
        root.addWidget(self.summary_label)

        # Splitter: table on top, cropped original row image below
        splitter = QSplitter(Qt.Vertical)

        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        splitter.addWidget(self.table)

        crop_box = QGroupBox("معاينة صورة الصف الأصلي من ملف PDF (تظهر عند تحديد سجل)")
        crop_layout = QVBoxLayout(crop_box)
        self.row_info_label = QLabel("اختر صفاً لعرض صورته الأصلية ودرجة ثقة OCR.")
        self.crop_image_label = QLabel("لم يتم تحديد سجل")
        self.crop_image_label.setAlignment(Qt.AlignCenter)
        self.crop_image_label.setMinimumHeight(110)
        self.crop_image_label.setStyleSheet(
            "background-color: #FFFFFF; border: 1px dashed #94A3B8; border-radius: 6px; padding: 6px;"
        )
        crop_layout.addWidget(self.row_info_label)
        crop_layout.addWidget(self.crop_image_label, stretch=1)
        splitter.addWidget(crop_box)
        splitter.setSizes([420, 160])

        root.addWidget(splitter, stretch=1)

        # Pagination bar
        pager = QHBoxLayout()
        self.prev_page_btn = QPushButton("السابق")
        self.next_page_btn = QPushButton("التالي")
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_total_label = QLabel("من 1")

        self.prev_page_btn.clicked.connect(self._prev_page)
        self.next_page_btn.clicked.connect(self._next_page)
        self.page_spin.valueChanged.connect(self._go_to_page)

        pager.addStretch()
        pager.addWidget(self.prev_page_btn)
        pager.addWidget(QLabel("صفحة:"))
        pager.addWidget(self.page_spin)
        pager.addWidget(self.page_total_label)
        pager.addWidget(self.next_page_btn)
        pager.addStretch()
        root.addLayout(pager)

    def load_result(
        self, result: Optional[ExtractionResult], settings: ExtractionSettings
    ) -> None:
        self._result = result
        self._settings = settings
        self._current_page = 1
        self._apply_filters()

    def _apply_filters(self) -> None:
        if self._result is None:
            self._filtered_records = []
            self.table.setRowCount(0)
            self.summary_label.setText("لا توجد نتائج محملة بعد.")
            return

        query = self.search_edit.text().strip().lower()
        mode = str(self.filter_combo.currentData() or "all")

        filtered: List[ExtractedRecord] = []
        for rec in self._result.records:
            if mode == "included" and not rec.included:
                continue
            if mode == "excluded" and rec.included:
                continue
            if mode == "review" and not rec.needs_review:
                continue

            if query:
                haystack = " ".join(
                    [rec.original_serial, rec.entity_value] + list(rec.cells.values())
                ).lower()
                if query not in haystack:
                    continue
            filtered.append(rec)

        self._filtered_records = filtered
        total_pages = max(1, (len(filtered) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self._current_page = min(max(1, self._current_page), total_pages)

        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(total_pages)
        self.page_spin.setValue(self._current_page)
        self.page_spin.blockSignals(False)
        self.page_total_label.setText(f"من {total_pages}")

        self._refresh_summary()
        self._populate_table()

    def _refresh_summary(self) -> None:
        if self._result is None:
            return
        total = len(self._result.records)
        included = sum(1 for r in self._result.records if r.included)
        excluded = total - included
        review = sum(1 for r in self._result.records if r.included and r.needs_review)
        self.summary_label.setText(
            f"إجمالي المطابق: {total} | المشمول (سيتم ترقيمه وتصديره): {included} | "
            f"المستبعد: {excluded} | يحتاج مراجعة: {review}"
        )

    def _populate_table(self) -> None:
        self._updating_table = True
        try:
            self.table.clear()
            if self._result is None:
                return

            dyn_cols = list(self._result.column_names)
            if not dyn_cols and self._result.records:
                dyn_cols = list(self._result.records[0].column_names)

            serial_hdr = self._settings.numbering.header_text or "التسلسل الجديد"
            headers = ["تضمين", serial_hdr] + dyn_cols + ["الصفحة", "ثقة OCR", "الحالة"]
            self.table.setColumnCount(len(headers))
            self.table.setHorizontalHeaderLabels(headers)

            start = (self._current_page - 1) * self.PAGE_SIZE
            end = start + self.PAGE_SIZE
            page_records = self._filtered_records[start:end]
            self.table.setRowCount(len(page_records))

            for row_i, rec in enumerate(page_records):
                # 0: Include checkbox
                chk_item = QTableWidgetItem()
                chk_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                chk_item.setCheckState(Qt.Checked if rec.included else Qt.Unchecked)
                chk_item.setData(Qt.UserRole, rec.record_id)
                self.table.setItem(row_i, 0, chk_item)

                # 1: New serial
                serial_txt = str(rec.new_serial) if rec.new_serial is not None else "—"
                serial_item = self._ro_item(serial_txt)
                serial_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row_i, 1, serial_item)

                # Dynamic original columns
                col_offset = 2
                for c_idx, col_name in enumerate(dyn_cols):
                    val = rec.cells.get(col_name, "")
                    self.table.setItem(row_i, col_offset + c_idx, self._ro_item(val))

                # Page, OCR confidence, status
                page_col = col_offset + len(dyn_cols)
                page_item = self._ro_item(str(rec.display_page))
                page_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row_i, page_col, page_item)

                conf_txt = (
                    f"{rec.ocr_confidence:.1f}%"
                    if rec.ocr_confidence is not None
                    else "نص أصلي"
                )
                conf_item = self._ro_item(conf_txt)
                conf_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row_i, page_col + 1, conf_item)

                if not rec.included:
                    status_txt = "مستبعد"
                elif rec.needs_review:
                    status_txt = "يحتاج مراجعة"
                else:
                    status_txt = "مؤكد"
                self.table.setItem(row_i, page_col + 2, self._ro_item(status_txt))

                # Row highlight styling
                bg_color: Optional[QColor] = None
                if not rec.included:
                    bg_color = QColor("#E2E8F0")
                elif rec.needs_review:
                    bg_color = QColor("#FEF3C7")

                if bg_color is not None:
                    for col_j in range(len(headers)):
                        it = self.table.item(row_i, col_j)
                        if it:
                            it.setBackground(bg_color)

            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            self.table.horizontalHeader().setStretchLastSection(True)
        finally:
            self._updating_table = False

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table or self._result is None or item.column() != 0:
            return
        rec_id = item.data(Qt.UserRole)
        included = item.checkState() == Qt.Checked
        for rec in self._result.records:
            if rec.record_id == rec_id:
                rec.included = included
                break

        self.service.recompute_numbering_and_stats(self._result, self._settings)
        self._refresh_summary()
        self._populate_table()
        self.records_changed.emit()

    def _set_selected_included(self, included: bool) -> None:
        if self._result is None:
            return
        selected_rows = {idx.row() for idx in self.table.selectedIndexes()}
        if not selected_rows:
            return
        target_ids = set()
        for r in selected_rows:
            it = self.table.item(r, 0)
            if it:
                target_ids.add(it.data(Qt.UserRole))

        for rec in self._result.records:
            if rec.record_id in target_ids:
                rec.included = included

        self.service.recompute_numbering_and_stats(self._result, self._settings)
        self._refresh_summary()
        self._populate_table()
        self.records_changed.emit()

    def _on_row_selected(self) -> None:
        if self._result is None:
            return
        sel = self.table.selectedIndexes()
        if not sel:
            return
        row_i = sel[0].row()
        it = self.table.item(row_i, 0)
        if not it:
            return
        rec_id = it.data(Qt.UserRole)
        rec = next((r for r in self._result.records if r.record_id == rec_id), None)
        if rec is None:
            return

        reasons = " | ".join(rec.review_reasons) if rec.review_reasons else "لا توجد ملاحظات"
        ocr_str = (
            f"{rec.ocr_confidence:.1f}%"
            if rec.ocr_confidence is not None
            else "نص أصلي"
        )
        self.row_info_label.setText(
            f"الصفحة المصدر: {rec.display_page} | الرقم الأصلي: {rec.original_serial or '—'} | "
            f"ثقة OCR: {ocr_str} | الملاحظات: {reasons}"
        )

        try:
            with PDFLoader(self._result.source_pdf) as loader:
                png_bytes = loader.render_clip_png_bytes(rec.source_page, rec.row_bbox, dpi=180)
            pix = QPixmap()
            pix.loadFromData(png_bytes)
            if not pix.isNull():
                scaled = pix.scaledToHeight(
                    min(110, max(48, pix.height())), Qt.SmoothTransformation
                )
                self.crop_image_label.setPixmap(scaled)
        except Exception as exc:
            self.crop_image_label.setText(f"تعذر عرض صورة الصف: {exc}")

    def _prev_page(self) -> None:
        if self._current_page > 1:
            self._current_page -= 1
            self.page_spin.setValue(self._current_page)

    def _next_page(self) -> None:
        if self._current_page < self.page_spin.maximum():
            self._current_page += 1
            self.page_spin.setValue(self._current_page)

    def _go_to_page(self, value: int) -> None:
        self._current_page = value
        self._populate_table()

    @staticmethod
    def _ro_item(text: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        return item
