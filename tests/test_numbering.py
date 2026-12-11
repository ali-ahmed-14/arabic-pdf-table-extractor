"""Tests for sequential re-numbering without altering original serials."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.numbering_engine import NumberingEngine
from app.models.record import ExtractedRecord
from app.models.table import BBox


def _make_rec(idx: int, orig: str, included: bool = True) -> ExtractedRecord:
    return ExtractedRecord(
        record_id=f"r{idx}",
        new_serial=None,
        original_serial=orig,
        source_page=0,
        source_row_index=idx,
        row_bbox=BBox(10, 10 + idx * 20, 400, 28 + idx * 20),
        header_bbox=BBox(10, 0, 400, 10),
        header_page=0,
        page_width=595,
        page_height=842,
        cells={"م": orig, "الجهة": "مكتب المالية (ذمار)"},
        raw_cells=[orig, "مكتب المالية (ذمار)"],
        column_names=["م", "الجهة"],
        entity_value="مكتب المالية (ذمار)",
        included=included,
    )


def test_numbering_starts_at_one_with_no_gaps_or_duplicates():
    eng = NumberingEngine()
    records = [_make_rec(0, "4874"), _make_rec(1, "4875"), _make_rec(2, "4876")]
    count = eng.assign_serials(records)
    assert count == 3
    assert [r.new_serial for r in records] == [1, 2, 3]
    assert [r.original_serial for r in records] == ["4874", "4875", "4876"]


def test_numbering_recomputes_when_record_excluded():
    eng = NumberingEngine()
    records = [_make_rec(0, "4874"), _make_rec(1, "4875"), _make_rec(2, "4876")]
    eng.assign_serials(records)
    records[1].included = False
    count = eng.assign_serials(records)
    assert count == 2
    assert records[0].new_serial == 1
    assert records[1].new_serial is None
    assert records[2].new_serial == 2
    assert records[2].original_serial == "4876"
