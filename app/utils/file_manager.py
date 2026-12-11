"""Temporary file management and source-file safety helpers."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Optional

from app.utils.resource_paths import get_writable_dir


class FileManager:
    """Manages scoped temporary directories and safe output path handling."""

    def __init__(self, temp_root: Optional[Path] = None) -> None:
        self.temp_root = Path(temp_root) if temp_root else get_writable_dir("temp")
        self.temp_root.mkdir(parents=True, exist_ok=True)
        self._active_sessions: list[Path] = []

    def create_session_dir(self, prefix: str = "job") -> Path:
        """Create a unique temporary directory for an extraction/export session."""
        session_dir = self.temp_root / f"{prefix}_{uuid.uuid4().hex[:10]}"
        session_dir.mkdir(parents=True, exist_ok=True)
        self._active_sessions.append(session_dir)
        return session_dir

    def cleanup_session(self, session_dir: Optional[Path]) -> None:
        """Remove a specific session temporary directory safely."""
        if session_dir is None:
            return
        target = Path(session_dir)
        if target.exists() and target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        if target in self._active_sessions:
            self._active_sessions.remove(target)

    def cleanup_all(self) -> None:
        """Remove all temporary session directories created by this manager."""
        for session_dir in list(self._active_sessions):
            self.cleanup_session(session_dir)
        if self.temp_root.exists():
            for child in self.temp_root.iterdir():
                if child.name == ".gitkeep":
                    continue
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    try:
                        child.unlink()
                    except OSError:
                        pass

    @staticmethod
    def ensure_distinct_output_path(source_pdf: Path, output_pdf: Path) -> Path:
        """Ensure the output path never overwrites the original source PDF."""
        src_resolved = Path(source_pdf).resolve()
        out_resolved = Path(output_pdf).resolve()
        if src_resolved == out_resolved:
            stem = out_resolved.stem + "_extracted"
            return out_resolved.with_name(stem + out_resolved.suffix)
        return Path(output_pdf)
