"""Entity Filtering Engine: searches strictly within the identified Entity column."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from rapidfuzz import fuzz

from app.core.arabic_normalizer import ArabicTextNormalizer


@dataclass
class MatchDecision:
    """Result of matching a single cell value against the target entity."""

    matched: bool
    match_mode: str
    score: float
    needs_review: bool = False
    review_reason: str = ""


class EntityFilter:
    """Evaluates entity column values with exact, contains, and fuzzy matching."""

    def __init__(self, normalizer: Optional[ArabicTextNormalizer] = None) -> None:
        self.normalizer = normalizer or ArabicTextNormalizer(normalize_teh_marbuta=True)

    def match(
        self,
        entity_cell_text: str,
        target_entity: str,
        mode: str = "contains",
        fuzzy_threshold: float = 80.0,
    ) -> MatchDecision:
        """Match an entity column value against target_entity.

        - exact: normalized cell equals normalized target.
        - contains: normalized target appears inside normalized cell (or compact form).
        - fuzzy: checks exact/contains first (100% confident); otherwise runs RapidFuzz
          and flags `needs_review=True` so fuzzy matches are never auto-trusted blindly.
        """
        norm_target = self.normalizer.normalize(target_entity)
        if not norm_target:
            return MatchDecision(matched=False, match_mode=mode, score=0.0)

        norm_cell = self.normalizer.normalize(entity_cell_text)
        if not norm_cell:
            return MatchDecision(matched=False, match_mode=mode, score=0.0)

        compact_target = norm_target.replace(" ", "")
        compact_cell = norm_cell.replace(" ", "")

        if mode == "exact":
            if norm_cell == norm_target or compact_cell == compact_target:
                return MatchDecision(matched=True, match_mode="exact", score=100.0)
            return MatchDecision(matched=False, match_mode="exact", score=0.0)

        if mode == "contains":
            if norm_target in norm_cell or (compact_target and compact_target in compact_cell):
                return MatchDecision(matched=True, match_mode="contains", score=100.0)
            return MatchDecision(matched=False, match_mode="contains", score=0.0)

        if mode == "fuzzy":
            if norm_target in norm_cell or (compact_target and compact_target in compact_cell):
                return MatchDecision(matched=True, match_mode="contains", score=100.0)

            score_partial = float(fuzz.partial_ratio(norm_target, norm_cell))
            score_token = float(fuzz.token_set_ratio(norm_target, norm_cell))
            best_score = round(max(score_partial, score_token), 1)
            if best_score >= float(fuzzy_threshold):
                return MatchDecision(
                    matched=True,
                    match_mode="fuzzy",
                    score=best_score,
                    needs_review=True,
                    review_reason=f"مطابقة تقريبية ({best_score:.0f}%) تحتاج مراجعة",
                )
            return MatchDecision(matched=False, match_mode="fuzzy", score=best_score)

        # Default fallback to contains
        if norm_target in norm_cell:
            return MatchDecision(matched=True, match_mode="contains", score=100.0)
        return MatchDecision(matched=False, match_mode=mode, score=0.0)
