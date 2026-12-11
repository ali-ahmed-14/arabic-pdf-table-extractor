"""Path resolution for both development runs and PyInstaller bundles."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    """Return the read-only bundled resource root (_MEIPASS or repo root)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent.parent


def get_app_dir() -> Path:
    """Return the writable application base directory (EXE folder or repo root)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def get_resource_path(relative_path: str) -> Path:
    """Resolve a read-only resource, preferring writable app dir override if present."""
    app_candidate = get_app_dir() / relative_path
    if app_candidate.exists():
        return app_candidate
    return get_bundle_dir() / relative_path


def get_config_path(filename: str = "settings.json") -> Path:
    """Return the path to a configuration file, ensuring parent dir exists."""
    app_cfg = get_app_dir() / "config" / filename
    if app_cfg.exists():
        return app_cfg
    bundle_cfg = get_bundle_dir() / "config" / filename
    if is_frozen() and bundle_cfg.exists() and not app_cfg.exists():
        app_cfg.parent.mkdir(parents=True, exist_ok=True)
        app_cfg.write_bytes(bundle_cfg.read_bytes())
        return app_cfg
    app_cfg.parent.mkdir(parents=True, exist_ok=True)
    return app_cfg


def get_writable_dir(name: str) -> Path:
    """Return and create a writable directory (output, logs, temp)."""
    target = get_app_dir() / name
    target.mkdir(parents=True, exist_ok=True)
    return target
