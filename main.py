"""Application entry point for Dhamar PDF Records Extractor."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

# Ensure package root is importable when launched directly
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.gui.main_window import MainWindow
from app.utils.logger import get_logger


def main() -> int:
    logger = get_logger("main")
    app = QApplication(sys.argv)
    app.setApplicationName("Dhamar PDF Records Extractor")
    app.setOrganizationName("DhamarTools")
    app.setLayoutDirection(Qt.RightToLeft)

    # Support automated startup smoke verification without blocking event loop
    if "--smoke-test" in sys.argv:
        window = MainWindow()
        window.close()
        logger.info("Smoke test passed.")
        return 0

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
