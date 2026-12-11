"""Arabic text shaping, BiDi, PDF presentation-form decoding, and digit helpers."""

from __future__ import annotations

import re
import unicodedata

import arabic_reshaper
from bidi.algorithm import get_display

_ARABIC_PRESENTATION_RE = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_PRES_TOKEN_RE = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]+")
_LTR_RUN_RE = re.compile(r"([A-Za-z0-9._/:-]+)")

_DIGIT_MAP = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

# Presentation Forms-B codepoints: Final-only forms and Initial-only forms
_FINAL_PRES_FORMS = frozenset(
    "\uFE82\uFE84\uFE86\uFE88\uFE8A\uFE8E\uFE90\uFE94\uFE96\uFE9A\uFE9E\uFEA2"
    "\uFEA6\uFEAA\uFEAC\uFEAE\uFEB0\uFEB2\uFEB6\uFEBA\uFEBE\uFEC2\uFEC6\uFECA"
    "\uFECE\uFED2\uFED6\uFEDA\uFEDE\uFEE2\uFEE6\uFEEA\uFEEE\uFEF0\uFEF2\uFEF4"
    "\uFEFC\uFEF8\uFEFA\uFEF6"
)
_INITIAL_PRES_FORMS = frozenset(
    "\uFE8B\uFE91\uFE97\uFE9B\uFE9F\uFEA3\uFEA7\uFEB3\uFEB7\uFEBB\uFEBF\uFEC3"
    "\uFEC7\uFECB\uFECF\uFED3\uFED7\uFEDB\uFEDF\uFEE3\uFEE7\uFEEB\uFEF3"
)


def contains_arabic(text: str) -> bool:
    """Return True if text contains any Arabic script character."""
    return bool(text and _ARABIC_CHAR_RE.search(text))


def contains_presentation_forms(text: str) -> bool:
    """Return True if text uses Arabic Presentation Forms (visual PDF glyph encoding)."""
    return bool(text and _ARABIC_PRESENTATION_RE.search(text))


def normalize_digits(text: str) -> str:
    """Convert Arabic-Indic and Persian digits into ASCII digits for comparison."""
    if not text:
        return ""
    return text.translate(_DIGIT_MAP)


def shape_arabic_for_pdf(text: str) -> str:
    """Reshape and reorder logical Arabic text for ReportLab/PyMuPDF drawing."""
    if not text:
        return ""
    if not contains_arabic(text):
        return text
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def _is_visual_presentation_order(text: str) -> bool:
    """Detect whether Presentation Forms in a line are in visual LTR order vs logical order.

    In visual LTR order (e.g. ReportLab / pdfplumber raw extraction), words begin
    with Final forms and end with Initial forms. In logical order (e.g. PyMuPDF
    get_text), words begin with Initial forms and end with Final forms.
    """
    visual_votes = 0
    logical_votes = 0
    for tok in _PRES_TOKEN_RE.findall(text):
        if len(tok) < 2:
            continue
        first_ch, last_ch = tok[0], tok[-1]
        if first_ch in _FINAL_PRES_FORMS:
            visual_votes += 1
        if last_ch in _INITIAL_PRES_FORMS:
            visual_votes += 1
        if first_ch in _INITIAL_PRES_FORMS:
            logical_votes += 1
        if last_ch in _FINAL_PRES_FORMS:
            logical_votes += 1
    if visual_votes == 0 and logical_votes == 0:
        return False
    return visual_votes > logical_votes


def _reverse_visual_line_to_logical(line: str) -> str:
    """Convert a visual-LTR line with Presentation Forms back to logical Unicode Arabic."""
    rev = line[::-1]
    parts = _LTR_RUN_RE.split(rev)
    fixed_parts: list[str] = []
    for part in parts:
        if not part:
            continue
        if _LTR_RUN_RE.fullmatch(part):
            fixed_parts.append(part[::-1])
        else:
            fixed_parts.append(part.translate(str.maketrans("()[]{}", ")(][}{")))
    return unicodedata.normalize("NFKC", "".join(fixed_parts))


def decode_pdf_arabic_text(raw_text: str) -> str:
    """Convert raw PDF-extracted text into clean logical Unicode Arabic.

    - Visual-order Presentation Forms (e.g. pdfplumber / ReportLab) are flipped
      back to logical reading order and normalized with NFKC.
    - Logical-order Presentation Forms (e.g. PyMuPDF get_text) are normalized
      with NFKC without reversing.
    - Standard logical Unicode Arabic (e.g. Tesseract OCR) is preserved as-is.
    """
    if not raw_text:
        return ""

    text = raw_text.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
    out_lines: list[str] = []
    for line in text.split("\n"):
        if contains_presentation_forms(line):
            if _is_visual_presentation_order(line):
                converted = _reverse_visual_line_to_logical(line)
            else:
                converted = unicodedata.normalize("NFKC", line)
            out_lines.append(re.sub(r"[ \t]+", " ", converted).strip())
        else:
            out_lines.append(re.sub(r"[ \t]+", " ", line).strip())
    return "\n".join(ln for ln in out_lines if ln)
