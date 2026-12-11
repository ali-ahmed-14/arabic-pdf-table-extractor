"""Input/output validation helpers with clear Arabic error messages."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Tuple


def validate_pdf_path(path_str: str) -> Tuple[bool, str]:
    """Verify that the selected file exists, is a readable PDF, and is non-empty."""
    if not path_str or not path_str.strip():
        return False, "يرجى اختيار ملف PDF أولاً."

    path = Path(path_str)
    if not path.exists():
        return False, f"الملف غير موجود: {path}"
    if not path.is_file():
        return False, "المسار المحدد ليس ملفاً صالحاً."
    if path.suffix.lower() != ".pdf":
        return False, "صيغة الملف غير مدعومة؛ يجب اختيار ملف بامتداد .pdf."
    if path.stat().st_size == 0:
        return False, "ملف PDF المحدد فارغ (0 بايت)."

    try:
        with path.open("rb") as f:
            header = f.read(8)
        if b"%PDF" not in header:
            return False, "الملف المحدد لا يبدأ بترويسة PDF صالحة."
    except OSError as exc:
        return False, f"تعذر قراءة الملف: {exc}"

    return True, ""


def sanitize_filename(name: str, default_name: str = "Dhamar_Records.pdf") -> str:
    """Remove invalid Windows filename characters and ensure .pdf suffix."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (name or "").strip())
    if not cleaned:
        cleaned = default_name
    if not cleaned.lower().endswith(".pdf"):
        cleaned += ".pdf"
    return cleaned


def validate_output_target(
    output_dir: str, filename: str, source_pdf: str = ""
) -> Tuple[bool, str, Path]:
    """Validate destination folder and filename before export."""
    if not output_dir or not output_dir.strip():
        return False, "يرجى تحديد مجلد الحفظ.", Path()

    folder = Path(output_dir)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return False, f"تعذر إنشاء مجلد الحفظ: {exc}", Path()

    safe_name = sanitize_filename(filename)
    out_path = folder / safe_name

    if source_pdf:
        try:
            if Path(source_pdf).resolve() == out_path.resolve():
                return (
                    False,
                    "لا يمكن حفظ ملف النتائج فوق الملف الأصلي؛ اختر اسماً أو مجلداً مختلفاً.",
                    out_path,
                )
        except OSError:
            pass

    return True, "", out_path
