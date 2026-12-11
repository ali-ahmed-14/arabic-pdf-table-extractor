"""Tests for ArabicTextNormalizer and Arabic PDF decoding helpers."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.arabic_normalizer import ArabicTextNormalizer
from app.utils.arabic_text import decode_pdf_arabic_text, shape_arabic_for_pdf


def test_alef_forms_and_yeh_normalization():
    norm = ArabicTextNormalizer()
    assert norm.normalize("أحمد إبراهيم آدم ٱبن") == "احمد ابراهيم ادم ابن"
    assert norm.normalize("موسى على عيسى") == "موسي علي عيسي"


def test_tashkeel_tatweel_and_whitespace_normalization():
    norm = ArabicTextNormalizer()
    raw = "مَـكْـتَـبُ   الصِّــحَّةِ   (ذَمَـــار)"
    assert norm.normalize(raw) == "مكتب الصحة ذمار"


def test_mixed_arabic_english_and_digits():
    norm = ArabicTextNormalizer()
    raw = "ALLOW 4 - مَكْتَب المَالِيَّة ٢٠٢٥"
    result = norm.normalize(raw)
    assert "allow 4" in result
    assert "مكتب الماليه" in result or "مكتب المالية" in result
    assert "2025" in result


def test_presentation_form_roundtrip_decoding():
    logical = "مكتب الصحة العامة (ذمار)"
    shaped = shape_arabic_for_pdf(logical)
    decoded = decode_pdf_arabic_text(shaped)
    norm = ArabicTextNormalizer()
    assert norm.normalize(decoded) == norm.normalize(logical)
