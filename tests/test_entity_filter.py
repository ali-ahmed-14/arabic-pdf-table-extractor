"""Tests for EntityFilter ensuring strict Entity-column matching."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.entity_filter import EntityFilter


def test_contains_matches_dhamar_entities():
    ef = EntityFilter()
    assert ef.match("مكتب الصحة العامة والسكان (ذمار)", "ذمار", mode="contains").matched
    assert ef.match("مكتب المالية (ذمار)", "ذمار", mode="contains").matched
    assert ef.match("مستشفى ذمار العام", "ذمار", mode="contains").matched


def test_rejects_other_governorates():
    ef = EntityFilter()
    assert not ef.match("مكتب الصحة (صنعاء)", "ذمار", mode="contains").matched
    assert not ef.match("مكتب المالية (إب)", "ذمار", mode="contains").matched
    assert not ef.match("جامعة تعز", "ذمار", mode="contains").matched


def test_exact_mode():
    ef = EntityFilter()
    assert ef.match("ذمار", "ذمار", mode="exact").matched
    assert ef.match("ذَمَار", "ذمار", mode="exact").matched
    assert not ef.match("مكتب المالية (ذمار)", "ذمار", mode="exact").matched


def test_fuzzy_mode_flags_needs_review():
    ef = EntityFilter()
    # Slight typo in entity name: "ذماار" vs "ذمار"
    dec = ef.match("مكتب الصحة ذماار", "ذمار", mode="fuzzy", fuzzy_threshold=75.0)
    assert dec.matched
    assert dec.match_mode == "fuzzy"
    assert dec.needs_review is True
    assert dec.review_reason != ""
