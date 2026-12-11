"""Per-page classification into text, scanned, mixed, or empty."""

from __future__ import annotations

import fitz

from app.models.extraction_result import PageAnalysis


class PageClassifier:
    """Classifies each PDF page independently using text density and image coverage."""

    def __init__(
        self,
        min_text_chars: int = 25,
        min_words: int = 4,
        scanned_image_coverage_threshold: float = 0.45,
    ) -> None:
        self.min_text_chars = min_text_chars
        self.min_words = min_words
        self.scanned_image_coverage_threshold = scanned_image_coverage_threshold

    def classify_page(self, page: fitz.Page, page_num: int) -> PageAnalysis:
        """Inspect text blocks and images on a single page and return PageAnalysis."""
        rect = page.rect
        page_area = max(1.0, float(rect.width * rect.height))

        text = (page.get_text("text") or "").strip()
        non_space_chars = len("".join(text.split()))
        words = page.get_text("words") or []
        word_count = len(words)

        images = page.get_images(full=True) or []
        image_area = 0.0
        for img_info in images:
            xref = img_info[0]
            try:
                for img_rect in page.get_image_rects(xref):
                    clipped = img_rect & rect
                    if not clipped.is_empty:
                        image_area += float(clipped.width * clipped.height)
            except Exception:
                continue

        # Cap coverage at 1.0 in case of overlapping image layers
        image_coverage = min(1.0, image_area / page_area)

        has_reliable_text = (
            non_space_chars >= self.min_text_chars and word_count >= self.min_words
        )
        has_large_image = (
            len(images) > 0 and image_coverage >= self.scanned_image_coverage_threshold
        )

        if has_reliable_text and not has_large_image:
            page_type = "text"
        elif not has_reliable_text and (len(images) > 0 or image_coverage > 0.05):
            page_type = "scanned"
        elif has_reliable_text and has_large_image:
            page_type = "mixed"
        elif non_space_chars > 0:
            page_type = "text"
        else:
            page_type = "empty"

        return PageAnalysis(
            page_num=page_num,
            page_type=page_type,
            text_char_count=non_space_chars,
            word_count=word_count,
            image_count=len(images),
            image_coverage=round(image_coverage, 3),
            width=float(rect.width),
            height=float(rect.height),
        )
