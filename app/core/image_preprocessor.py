"""OpenCV image preprocessing and table grid detection for scanned PDF pages."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import cv2
import numpy as np

from app.models.extraction_result import ImageEnhancementSettings


@dataclass
class DetectedGrid:
    """Pixel-space table bounding box and row/column intervals on a scanned image."""

    table_box: Tuple[int, int, int, int]  # x0, y0, x1, y1 in pixels
    row_bands: List[Tuple[int, int]]  # (y0, y1) in pixels
    col_bands_rtl: List[Tuple[int, int]]  # (x0, x1) in pixels ordered RTL


class ImagePreprocessor:
    """Enhances scanned images and extracts table line grids via OpenCV."""

    def preprocess(
        self,
        rgb_image: np.ndarray,
        settings: ImageEnhancementSettings | None = None,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Return (enhanced_gray, binary_for_grid) images from an RGB page array."""
        cfg = settings or ImageEnhancementSettings()
        if rgb_image.ndim == 3:
            gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
        else:
            gray = rgb_image.copy()

        if cfg.denoise:
            gray = cv2.medianBlur(gray, 3)

        if cfg.enhance_contrast:
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            gray = clahe.apply(gray)

        if cfg.deskew:
            gray = self._deskew_gray(gray)

        if cfg.binarize:
            binary = cv2.adaptiveThreshold(
                gray,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                25,
                11,
            )
        else:
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        return gray, binary

    def detect_table_grid(self, binary_image: np.ndarray) -> DetectedGrid | None:
        """Detect horizontal and vertical table grid lines in a binarized image."""
        h, w = binary_image.shape[:2]
        if h < 50 or w < 50:
            return None

        inv = cv2.bitwise_not(binary_image)

        horiz_kernel_len = max(25, w // 20)
        vert_kernel_len = max(25, h // 25)

        horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (horiz_kernel_len, 1))
        vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, vert_kernel_len))

        horiz_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, horiz_kernel, iterations=1)
        vert_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, vert_kernel, iterations=1)

        # Restrict projections to table region
        grid_mask = cv2.bitwise_or(horiz_lines, vert_lines)
        contours, _ = cv2.findContours(
            grid_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        if not contours:
            return None

        largest = max(contours, key=cv2.contourArea)
        gx, gy, gw, gh = cv2.boundingRect(largest)
        if gw < w * 0.25 or gh < 40:
            return None

        h_crop = horiz_lines[gy : gy + gh, gx : gx + gw]
        v_crop = vert_lines[gy : gy + gh, gx : gx + gw]

        y_proj = np.sum(h_crop > 0, axis=1)
        x_proj = np.sum(v_crop > 0, axis=0)

        y_peaks = self._cluster_peaks(
            np.where(y_proj >= gw * 0.35)[0] + gy, min_dist=10
        )
        x_peaks = self._cluster_peaks(
            np.where(x_proj >= gh * 0.25)[0] + gx, min_dist=12
        )

        # Ensure outer bounds are included if close
        if len(y_peaks) < 2 or len(x_peaks) < 2:
            return None

        row_bands = [
            (y_peaks[i], y_peaks[i + 1])
            for i in range(len(y_peaks) - 1)
            if y_peaks[i + 1] - y_peaks[i] >= 12
        ]
        col_bands_ltr = [
            (x_peaks[i], x_peaks[i + 1])
            for i in range(len(x_peaks) - 1)
            if x_peaks[i + 1] - x_peaks[i] >= 12
        ]
        if not row_bands or len(col_bands_ltr) < 2:
            return None

        col_bands_rtl = list(reversed(col_bands_ltr))
        return DetectedGrid(
            table_box=(gx, gy, gx + gw, gy + gh),
            row_bands=row_bands,
            col_bands_rtl=col_bands_rtl,
        )

    @staticmethod
    def _cluster_peaks(indices: np.ndarray, min_dist: int = 8) -> List[int]:
        if len(indices) == 0:
            return []
        clusters: List[List[int]] = [[int(indices[0])]]
        for idx in indices[1:]:
            val = int(idx)
            if val - clusters[-1][-1] <= min_dist:
                clusters[-1].append(val)
            else:
                clusters.append([val])
        return [int(round(sum(c) / len(c))) for c in clusters]

    @staticmethod
    def _deskew_gray(gray: np.ndarray) -> np.ndarray:
        """Estimate slight page skew using minAreaRect and rotate back if needed."""
        try:
            _, inv = cv2.threshold(
                gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
            )
            coords = np.column_stack(np.where(inv > 0))
            if len(coords) < 200:
                return gray
            # Subsample for speed on huge pages
            if len(coords) > 40000:
                step = len(coords) // 40000
                coords = coords[::step]
            rect = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))
            angle = rect[-1]
            if angle < -45:
                angle = 90 + angle
            elif angle > 45:
                angle = angle - 90
            if abs(angle) < 0.3 or abs(angle) > 15.0:
                return gray

            h, w = gray.shape[:2]
            center = (w / 2.0, h / 2.0)
            matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
            return cv2.warpAffine(
                gray,
                matrix,
                (w, h),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_REPLICATE,
            )
        except Exception:
            return gray
