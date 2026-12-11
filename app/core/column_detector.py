"""Column boundary detection and Arabic/English administrative column recognition."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from app.core.arabic_normalizer import ArabicTextNormalizer
from app.models.table import ColumnInfo

_ROLE_SYNONYMS: Dict[str, List[str]] = {
    "serial": ["م", "ت", "الرقم", "رقم", "تسلسل", "الترقيم", "مسلسل", "no", "sn"],
    "entity": [
        "الجهة",
        "اسم الجهة",
        "جهة العمل",
        "الجهة الإدارية",
        "الوحدة الإدارية",
        "الإدارة",
        "الوزارة",
        "المرفق",
        "المؤسسة",
        "entity",
        "department",
        "organization",
    ],
    "name": [
        "الاسم",
        "االسم",
        "الاسم الكامل",
        "اسم الموظف",
        "الاسم الرباعي",
        "اسم العامل",
        "name",
        "employee name",
    ],
    "insurance_no": ["الرقم التأميني", "الرقم التاميني", "الرقم التاميت", "التاميت", "رقم التأمين", "التأميني"],
    "employee_no": ["الرقم الوظيفي", "الرقم الوظيف", "رقم الوظيفة", "الرقم المالي", "الرقم العام"],
    "branch": ["اسم الفرع", "الفرع", "فرع"],
    "hire_date": ["تاريخ التعيين", "التعيين", "التعيي", "تاري خ التعيي", "تاريخ المباشرة"],
    "birth_date": ["تاريخ الميلاد", "الميلاد", "الميالد", "تاري خ الميالد"],
    "referral_date": ["تاريخ الإحالة", "الإحالة", "تاريخ الاحالة", "االحالة", "تاري خ االحالة"],
    "reason": ["السبب", "سبب الإحالة", "سبب"],
    "level": ["المستوى", "المستوي"],
    "grade": ["الدرجة", "الدرجه"],
    "basic_salary": ["الأساسي", "الاساسي", "االساسي", "الراتب الأساسي"],
    "appearance": ["مظهر", "المظهر"],
    "total": ["الإجمالي", "الاجمالي", "االجمالي", "المجموع", "الصافي"],
}


class ColumnDetector:
    """Identifies column boundaries, RTL ordering, and semantic column roles."""

    def __init__(self, normalizer: Optional[ArabicTextNormalizer] = None) -> None:
        self.normalizer = normalizer or ArabicTextNormalizer(normalize_teh_marbuta=True)
        self._normalized_synonyms: Dict[str, List[str]] = {
            role: [self.normalizer.normalize(s) for s in syns]
            for role, syns in _ROLE_SYNONYMS.items()
        }

    def infer_role(self, header_text: str) -> str:
        """Map a header label to a semantic role, defaulting to 'other'."""
        norm = self.normalizer.normalize(header_text)
        if not norm:
            return "other"

        # Exact synonym match first
        for role, syns in self._normalized_synonyms.items():
            if norm in syns:
                return role

        # Partial containment match (skip very short 'serial' tokens to avoid false hits)
        for role, syns in self._normalized_synonyms.items():
            if role == "serial":
                continue
            for syn in syns:
                if syn and (syn in norm or norm in syn):
                    return role

        return "other"

    def build_columns_from_headers(
        self,
        header_cells: List[Tuple[str, float, float]],
    ) -> List[ColumnInfo]:
        """Build ColumnInfo list from (text, x0, x1) pairs ordered RTL (rightmost = 0)."""
        # Order RTL: highest center_x / x1 on the right becomes column 0
        ordered = sorted(header_cells, key=lambda item: (item[1] + item[2]) / 2.0, reverse=True)
        columns: List[ColumnInfo] = []
        used_names: Dict[str, int] = {}

        for idx, (text, x0, x1) in enumerate(ordered):
            clean = (text or "").strip() or f"عمود {idx + 1}"
            if clean in used_names:
                used_names[clean] += 1
                unique_name = f"{clean} ({used_names[clean]})"
            else:
                used_names[clean] = 1
                unique_name = clean

            norm = self.normalizer.normalize(unique_name)
            role = self.infer_role(unique_name)
            columns.append(
                ColumnInfo(
                    index=idx,
                    name=unique_name,
                    normalized_name=norm,
                    role=role,
                    x0=float(x0),
                    x1=float(x1),
                )
            )
        return columns

    def detect_column_bounds_from_words(
        self,
        words: List[Tuple[float, float, float, float, str]],
        page_width: float,
        min_gap: float = 8.0,
    ) -> List[Tuple[float, float]]:
        """Detect vertical column spans from horizontal whitespace projection when borderless."""
        if not words:
            return [(0.0, page_width)]

        x_intervals = sorted((w[0], w[2]) for w in words)
        merged: List[List[float]] = []
        for x0, x1 in x_intervals:
            if not merged or x0 > merged[-1][1] + min_gap:
                merged.append([x0, x1])
            else:
                merged[-1][1] = max(merged[-1][1], x1)

        # Convert intervals into contiguous column boundaries ordered RTL (right to left)
        bounds_ltr: List[Tuple[float, float]] = []
        for idx, (cx0, cx1) in enumerate(merged):
            left = 0.0 if idx == 0 else (merged[idx - 1][1] + cx0) / 2.0
            right = page_width if idx == len(merged) - 1 else (cx1 + merged[idx + 1][0]) / 2.0
            bounds_ltr.append((left, right))

        return list(reversed(bounds_ltr))

    def find_entity_column_index(
        self, columns: List[ColumnInfo], preferred_column: str = "auto"
    ) -> Optional[int]:
        """Locate the entity column by explicit user selection or semantic role."""
        if not columns:
            return None

        if preferred_column and preferred_column.lower() != "auto":
            pref_norm = self.normalizer.normalize(preferred_column)
            for col in columns:
                if col.name == preferred_column or col.normalized_name == pref_norm:
                    return col.index
            for col in columns:
                if pref_norm and pref_norm in col.normalized_name:
                    return col.index

        for col in columns:
            if col.role == "entity":
                return col.index

        # Fallback: look for keywords like جهة / إدارة / مرفق / وزارة in column names
        for col in columns:
            if any(kw in col.normalized_name for kw in ("جهه", "اداره", "مكتب", "مرفق")):
                return col.index

        return None

    def find_serial_column_index(self, columns: List[ColumnInfo]) -> Optional[int]:
        """Locate the original serial column ('م')."""
        for col in columns:
            if col.role == "serial":
                return col.index
        return None
