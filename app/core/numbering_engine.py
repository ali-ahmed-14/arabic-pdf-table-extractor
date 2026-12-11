"""Sequential re-numbering engine for extracted records."""

from __future__ import annotations

from typing import Sequence

from app.models.record import ExtractedRecord


class NumberingEngine:
    """Assigns sequential new serial numbers to included records in original order."""

    def assign_serials(
        self, records: Sequence[ExtractedRecord], start_from: int = 1
    ) -> int:
        """Assign contiguous 1..N serials to included records without altering original_serial.

        Returns the count of numbered (included) records.
        """
        counter = int(start_from)
        included_count = 0
        for rec in records:
            if rec.included:
                rec.new_serial = counter
                counter += 1
                included_count += 1
            else:
                rec.new_serial = None
        return included_count
