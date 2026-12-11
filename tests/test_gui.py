"""pytest-qt GUI tests for MainWindow, PreviewWidget exclusion/renumbering, Settings, and Report."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.record_extractor import RecordExtractor
from app.gui.main_window import MainWindow
from app.gui.settings_dialog import SettingsDialog
from app.models.extraction_result import ExtractionSettings


def test_main_window_initializes_rtl_and_loads_preview(qtbot, text_pdf_path: Path):
    win = MainWindow()
    qtbot.addWidget(win)

    assert win.layoutDirection().name == "RightToLeft"
    win.file_widget.set_file(str(text_pdf_path))
    assert win.analyze_btn.isEnabled()
    assert win.extract_btn.isEnabled()

    # Run extraction synchronously via service and load into preview & report widgets
    ext_res = win.service.extract_records(text_pdf_path, win.settings)
    win._on_extraction_finished(ext_res)

    assert win.preview_widget.table.rowCount() == 5
    # Exclude row 0 and verify live re-numbering
    chk_item = win.preview_widget.table.item(0, 0)
    assert chk_item is not None
    chk_item.setCheckState(Qt.Unchecked)

    included = [r for r in ext_res.records if r.included]
    assert len(included) == 4
    assert [r.new_serial for r in included] == [1, 2, 3, 4]


def test_settings_dialog_updates_entity(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    dlg = SettingsDialog(ExtractionSettings(), win.service, available_columns=["م", "الاسم", "الجهة"])
    qtbot.addWidget(dlg)
    dlg.entity_edit.setText("مكتب المالية")
    dlg._on_accept()
    assert dlg.settings.target_entity == "مكتب المالية"
