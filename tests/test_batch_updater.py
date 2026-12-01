"""
Self-test suite for the safe-batch-update demo.
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from audit import digest_record, snapshot, compare_snapshots
from mock_erp_ui import MockGridUI
from batch_updater import BatchUpdater


def make_catalog():
    return [
        {"sku": "A-100", "status": "active", "price_tier": "legacy"},
        {"sku": "A-101", "status": "active", "price_tier": "legacy"},
        {"sku": "A-102", "status": "active", "price_tier": "current"},
    ]


def test_digest_is_stable_for_same_fields():
    record = {"sku": "A-100", "status": "active", "price_tier": "legacy"}
    assert digest_record(record, ["status", "price_tier"]) == digest_record(record, ["status", "price_tier"])


def test_digest_changes_when_a_field_changes():
    before = {"sku": "A-100", "status": "active", "price_tier": "legacy"}
    after = {"sku": "A-100", "status": "active", "price_tier": "current"}
    assert digest_record(before, ["status", "price_tier"]) != digest_record(after, ["status", "price_tier"])


def test_compare_snapshots_reports_only_changed_keys():
    before = snapshot(make_catalog(), ["status", "price_tier"], key_field="sku")
    catalog = make_catalog()
    catalog[0]["price_tier"] = "current"
    after = snapshot(catalog, ["status", "price_tier"], key_field="sku")

    deltas = compare_snapshots(before, after)
    assert len(deltas) == 1
    assert deltas[0].key == "A-100"


def test_dry_run_makes_no_changes():
    ui = MockGridUI(make_catalog())
    updater = BatchUpdater(ui, key_field="sku", audited_fields=["status", "price_tier"], protected_fields=["status"])
    report = updater.run(lambda r: r["price_tier"] == "legacy", "current", "price_tier", dry_run=True)

    assert report.candidates == 2
    assert report.updated == 0
    assert all(r["price_tier"] == "legacy" or r["sku"] == "A-102" for r in ui.read_all())


def test_apply_updates_matching_rows():
    ui = MockGridUI(make_catalog())
    updater = BatchUpdater(ui, key_field="sku", audited_fields=["status", "price_tier"], protected_fields=["status"])
    report = updater.run(lambda r: r["price_tier"] == "legacy", "current", "price_tier", dry_run=False)

    assert report.updated == 2
    assert all(r["price_tier"] == "current" for r in ui.read_all())


def test_apply_skips_a_row_whose_protected_field_changed_after_targets_were_found():
    ui = MockGridUI(make_catalog())
    updater = BatchUpdater(ui, key_field="sku", audited_fields=["status", "price_tier"], protected_fields=["status"])

    targets = [dict(r) for r in ui.read_all() if r["price_tier"] == "legacy"]
    # Simulate an external edit landing between "find targets" and "write":
    # A-100 gets discontinued by someone else before our write reaches it.
    for record in ui.read_all():
        if record["sku"] == "A-100":
            record["status"] = "discontinued"

    updated, skipped = updater.apply_targets(targets, "current", "price_tier")

    assert skipped == 1
    assert updated == 1
    a100 = next(r for r in ui.read_all() if r["sku"] == "A-100")
    assert a100["price_tier"] == "legacy"  # untouched, because its status had moved


def test_apply_skips_a_row_whose_key_disappeared_from_the_grid():
    ui = MockGridUI(make_catalog())
    updater = BatchUpdater(ui, key_field="sku", audited_fields=["status", "price_tier"], protected_fields=["status"])

    targets = [dict(r) for r in ui.read_all() if r["price_tier"] == "legacy"]
    ui._rows = [r for r in ui.read_all() if r["sku"] != "A-101"]  # A-101 removed from the grid entirely

    updated, skipped = updater.apply_targets(targets, "current", "price_tier")

    assert skipped == 1
    assert updated == 1


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-v"]))
