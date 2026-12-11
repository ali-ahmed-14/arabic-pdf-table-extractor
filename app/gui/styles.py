"""Professional Arabic RTL stylesheet for Dhamar PDF Records Extractor."""

APP_STYLESHEET = """
QMainWindow, QDialog, QWidget {
    background-color: #F4F7FA;
    color: #1E293B;
    font-family: "Segoe UI", "Tahoma", "Arial";
    font-size: 10pt;
}

QLabel {
    background-color: transparent;
}

QFrame#HeaderBanner {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0F4C5C, stop:1 #1A759F);
    border-radius: 10px;
}

QLabel#AppTitle {
    color: #FFFFFF;
    font-size: 16pt;
    font-weight: bold;
}

QLabel#AppSubtitle {
    color: #E2E8F0;
    font-size: 9.5pt;
}

QGroupBox {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: bold;
    color: #0F4C5C;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top right;
    padding: 0 8px;
    background-color: #F4F7FA;
    border-radius: 4px;
}

QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #94A3B8;
    border-radius: 6px;
    padding: 6px 14px;
    color: #1E293B;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #E2E8F0;
    border-color: #64748B;
}

QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QPushButton#PrimaryBtn {
    background-color: #0F4C5C;
    border: 1px solid #0F4C5C;
    color: #FFFFFF;
}

QPushButton#PrimaryBtn:hover {
    background-color: #1A759F;
    border-color: #1A759F;
}

QPushButton#AccentBtn {
    background-color: #E76F51;
    border: 1px solid #E76F51;
    color: #FFFFFF;
}

QPushButton#AccentBtn:hover {
    background-color: #D65A3B;
}

QPushButton#DangerBtn {
    background-color: #DC2626;
    border: 1px solid #DC2626;
    color: #FFFFFF;
}

QPushButton#DangerBtn:hover {
    background-color: #B91C1C;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 24px;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1.5px solid #1A759F;
}

QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    gridline-color: #E2E8F0;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}

QHeaderView::section {
    background-color: #0F4C5C;
    color: #FFFFFF;
    padding: 6px;
    border: none;
    border-left: 1px solid #1A759F;
    font-weight: bold;
}

QProgressBar {
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    background-color: #E2E8F0;
    text-align: center;
    min-height: 22px;
    font-weight: bold;
    color: #0F172A;
}

QProgressBar::chunk {
    background-color: #1A759F;
    border-radius: 5px;
}

QTextEdit#LogBox {
    background-color: #0F172A;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 6px;
    font-family: "Consolas", "Segoe UI", monospace;
    font-size: 9pt;
    padding: 6px;
}

QTabWidget::pane {
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    background-color: #FFFFFF;
    padding: 6px;
}

QTabBar::tab {
    background-color: #E2E8F0;
    color: #334155;
    padding: 8px 16px;
    margin-left: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #0F4C5C;
    color: #FFFFFF;
}

QFrame#StatCard {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px;
}

QLabel#BadgeText {
    background-color: #DCFCE7;
    color: #166534;
    border-radius: 4px;
    padding: 3px 8px;
    font-weight: bold;
}

QLabel#BadgeScanned {
    background-color: #FEF3C7;
    color: #92400E;
    border-radius: 4px;
    padding: 3px 8px;
    font-weight: bold;
}

QLabel#BadgeMixed {
    background-color: #DBEAFE;
    color: #1E40AF;
    border-radius: 4px;
    padding: 3px 8px;
    font-weight: bold;
}
"""
