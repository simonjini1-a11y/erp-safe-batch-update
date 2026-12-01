"""
Orchestrates a safe bulk field update through a UI-automation surface:
preflight audit -> find targets -> update in batches, revalidating the
row map whenever it looks stale -> post-flight audit -> report the delta.

This is the pattern behind a real Windows/PowerShell tool I built that
updates SAP Business One records through its UI API (SAP's DI API doesn't
expose a safe bulk path for this particular field). The ERP specifics here
are fictional; the safety mechanism is the real part.
"""
from dataclasses import dataclass, field

from audit import snapshot, compare_snapshots
from mock_erp_ui import MockGridUI


@dataclass
class UpdateReport:
    dry_run: bool
    candidates: int
    updated: int
    skipped_stale_rows: int
    audit_deltas: list = field(default_factory=list)


class BatchUpdater:
    """
    key_field: the business key used to re-find a row if the grid reorders.
    audited_fields: fields hashed before/after for the audit trail.
    protected_fields: fields that must NOT change (a safety check, not just a log).
    """

    def __init__(self, ui: MockGridUI, key_field: str, audited_fields: list, protected_fields: list):
        self.ui = ui
        self.key_field = key_field
        self.audited_fields = audited_fields
        self.protected_fields = protected_fields

    def _find_targets(self, condition) -> list:
        # Copy each matching record: it must freeze what we saw at discovery
        # time, independent of the live grid. Without this, a mutation to the
        # grid after targets are gathered silently changes our own "before"
        # picture too (both point at the same dict) and the protected-field
        # check in apply_targets can never catch a real race.
        return [dict(r) for r in self.ui.read_all() if condition(r)]

    def apply_targets(self, targets: list, new_value, field_to_update: str, batch_size: int = 250) -> tuple:
        """
        Writes new_value to field_to_update for each target, in batches,
        re-validating the row map every batch and refusing to write a row
        whose protected fields no longer match what was true when the
        target list was built. Returns (updated_count, skipped_stale_count).
        Split out from run() so the race-condition defense can be tested
        directly, without depending on timing inside a single call.
        """
        updated = 0
        skipped_stale = 0
        for batch_start in range(0, len(targets), batch_size):
            batch = targets[batch_start: batch_start + batch_size]
            # Re-validate the row map once per batch: cheap, and it's exactly
            # where a long-running update meets a grid someone else touched.
            row_map = self.ui.row_map(self.key_field)
            for record in batch:
                key = record[self.key_field]
                row_index = row_map.get(key)
                if row_index is None:
                    skipped_stale += 1
                    continue
                current = self.ui.read_all()[row_index]
                if any(current.get(p) != record.get(p) for p in self.protected_fields):
                    skipped_stale += 1
                    continue
                self.ui.write_cell(row_index, field_to_update, new_value)
                updated += 1
        return updated, skipped_stale

    def run(self, condition, new_value, field_to_update: str, batch_size: int = 250, dry_run: bool = True) -> UpdateReport:
        before = snapshot(self.ui.read_all(), self.audited_fields, key_field=self.key_field)

        targets = self._find_targets(condition)
        updated, skipped_stale = (0, 0) if dry_run else self.apply_targets(targets, new_value, field_to_update, batch_size)

        after = snapshot(self.ui.read_all(), self.audited_fields, key_field=self.key_field)
        deltas = compare_snapshots(before, after)

        return UpdateReport(
            dry_run=dry_run,
            candidates=len(targets),
            updated=updated,
            skipped_stale_rows=skipped_stale,
            audit_deltas=deltas,
        )
