"""Rotating UTF-8 logging with optional UI callback forwarding."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from typing import Callable, List

from app.utils.resource_paths import get_writable_dir

_UI_CALLBACKS: List[Callable[[str], None]] = []
_LOGGER_INITIALIZED = False


class _UICallbackHandler(logging.Handler):
    """Forwards formatted log records to registered GUI listeners."""

    def emit(self, record: logging.LogRecord) -> None:
        if not _UI_CALLBACKS:
            return
        msg = self.format(record)
        for cb in list(_UI_CALLBACKS):
            try:
                cb(msg)
            except Exception:
                pass


def register_ui_log_callback(callback: Callable[[str], None]) -> None:
    """Register a callback invoked for every logged message."""
    if callback not in _UI_CALLBACKS:
        _UI_CALLBACKS.append(callback)


def unregister_ui_log_callback(callback: Callable[[str], None]) -> None:
    """Remove a previously registered UI log callback."""
    if callback in _UI_CALLBACKS:
        _UI_CALLBACKS.remove(callback)


def get_logger(name: str = "dhamar_extractor") -> logging.Logger:
    """Return a configured application logger."""
    global _LOGGER_INITIALIZED
    root_logger = logging.getLogger("dhamar_extractor")
    if not _LOGGER_INITIALIZED:
        root_logger.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        log_dir = get_writable_dir("logs")
        file_handler = RotatingFileHandler(
            log_dir / "app.log",
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

        ui_handler = _UICallbackHandler()
        ui_handler.setFormatter(
            logging.Formatter("%(asctime)s - %(message)s", datefmt="%H:%M:%S")
        )
        root_logger.addHandler(ui_handler)
        _LOGGER_INITIALIZED = True

    if name == "dhamar_extractor":
        return root_logger
    return logging.getLogger(f"dhamar_extractor.{name}")
