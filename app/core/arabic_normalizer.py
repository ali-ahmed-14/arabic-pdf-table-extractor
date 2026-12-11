"""Arabic text normalization for accurate entity and column matching.

The normalizer produces normalized comparison strings without ever mutating
the original cell text stored for display and export.
"""

from __future__ import annotations

import re
import unicodedata

from app.utils.arabic_text import decode_pdf_arabic_text, normalize_digits

_TASHKEEL_RE = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
_TATWEEL_RE = re.compile(r"\u0640+")
_ALEF_RE = re.compile(r"[أإآٱ]")
_YEH_RE = re.compile(r"[ى]")
_TEH_MARBUTA_RE = re.compile(r"ة")
_PUNCT_RE = re.compile(r"[()\[\]{}<>\"'`~!@#$%^&*_+=|\\/:;,.،؛؟\-–—]+")
_MULTI_SPACE_RE = re.compile(r"\s+")


class ArabicTextNormalizer:
    """Normalizes Arabic and mixed administrative strings for matching."""

    def __init__(self, normalize_teh_marbuta: bool = False) -> None:
        self.normalize_teh_marbuta = normalize_teh_marbuta

    def normalize(self, text: str) -> str:
        """Return a normalized comparison string, preserving digits and letters."""
        if not text:
            return ""

        decoded = decode_pdf_arabic_text(text)
        normalized = unicodedata.normalize("NFKC", decoded)
        normalized = normalize_digits(normalized)
        normalized = _TASHKEEL_RE.sub("", normalized)
        normalized = _TATWEEL_RE.sub("", normalized)
        normalized = _ALEF_RE.sub("ا", normalized)
        normalized = _YEH_RE.sub("ي", normalized)
        if self.normalize_teh_marbuta:
            normalized = _TEH_MARBUTA_RE.sub("ه", normalized)

        normalized = _PUNCT_RE.sub(" ", normalized)
        normalized = normalized.lower()
        normalized = _MULTI_SPACE_RE.sub(" ", normalized).strip()
        return normalized

    def normalize_compact(self, text: str) -> str:
        """Normalize and remove internal spaces to handle spacing differences."""
        return self.normalize(text).replace(" ", "")
