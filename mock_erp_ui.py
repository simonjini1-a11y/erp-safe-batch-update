"""
Stands in for a real ERP's screen-automation API (the kind you drive because
the vendor doesn't expose a safe write API for this operation, only a UI
grid). A real grid's row order can shift between the moment you read it and
the moment you write to it -- rows get added, removed, or resorted by other
users. This mock reproduces that one sharp edge: a row map goes stale the
moment the grid changes underneath you, which is the thing production code
actually has to defend against.
"""
import random


class MockGridUI:
    """A grid of records, addressable by row index -- like a live ERP screen."""

    def __init__(self, records: list):
        self._rows = list(records)

    def read_all(self) -> list:
        return list(self._rows)

    def row_map(self, key_field: str) -> dict:
        """Business key -> current row index. Must be rebuilt if the grid changes.

        A key that appears on more than one row is ambiguous: there is no safe
        way to tell which physical row a caller meant, so such a key maps to
        None instead of silently resolving to whichever row was seen last.
        Callers (BatchUpdater.apply_targets) already treat a None/missing
        lookup as "row not found" and skip the write rather than guess.
        """
        counts: dict = {}
        mapping: dict = {}
        for i, r in enumerate(self._rows):
            key = r[key_field]
            if counts.get(key, 0) >= 1:
                mapping[key] = None
            else:
                mapping[key] = i
            counts[key] = counts.get(key, 0) + 1
        return mapping

    def write_cell(self, row_index: int, field: str, value) -> None:
        if row_index >= len(self._rows):
            raise IndexError(f"row {row_index} no longer exists in the grid")
        self._rows[row_index][field] = value

    def simulate_external_reorder(self) -> None:
        """Another user resorts or filters the grid mid-run -- row indices no longer match."""
        random.shuffle(self._rows)
