"""
Demo: bulk-update a field across matching records in a fictional catalog,
safely, through a UI-automation surface that can change underneath you
mid-run -- with a cryptographic audit trail of exactly what changed.
"""
from audit import snapshot, compare_snapshots
from mock_erp_ui import MockGridUI
from batch_updater import BatchUpdater

AUDITED_FIELDS = ["status", "price_tier"]


def make_catalog():
    return [
        {"sku": "A-100", "status": "active", "price_tier": "legacy"},
        {"sku": "A-101", "status": "active", "price_tier": "legacy"},
        {"sku": "A-102", "status": "active", "price_tier": "current"},
        {"sku": "A-103", "status": "discontinued", "price_tier": "legacy"},
        {"sku": "A-104", "status": "active", "price_tier": "legacy"},
    ]


if __name__ == "__main__":
    ui = MockGridUI(make_catalog())
    updater = BatchUpdater(
        ui,
        key_field="sku",
        audited_fields=AUDITED_FIELDS,
        protected_fields=["status"],  # a row whose status changed underneath us is skipped, not overwritten
    )
    condition = lambda r: r["price_tier"] == "legacy" and r["status"] == "active"

    preflight = snapshot(ui.read_all(), AUDITED_FIELDS, key_field="sku")

    print("-- Dry run (preview only) --")
    preview = updater.run(condition, "current", "price_tier", dry_run=True)
    print(f"Candidates: {preview.candidates}")

    # Simulate another user resorting the grid, AND discontinuing one of the
    # already-gathered targets, in the gap between "find targets" and "write" --
    # exactly the race condition the row-identity revalidation and the
    # protected-field check exist to survive.
    targets = [dict(r) for r in ui.read_all() if condition(r)]
    ui.simulate_external_reorder()
    for record in ui.read_all():
        if record["sku"] == "A-104":
            record["status"] = "discontinued"

    print("\n-- Applying update (an external edit landed between find and write) --")
    updated, skipped = updater.apply_targets(targets, "current", "price_tier", batch_size=2)
    print(f"Candidates: {len(targets)}, updated: {updated}, skipped (stale/changed row): {skipped}")

    postflight = snapshot(ui.read_all(), AUDITED_FIELDS, key_field="sku")
    deltas = compare_snapshots(preflight, postflight)
    print(f"\nAudit deltas vs. preflight ({len(deltas)}):")
    for d in deltas:
        print(f"  {d.key}: {d.before[:12]}... -> {d.after[:12]}...")

    print("\nFinal catalog:")
    for r in sorted(ui.read_all(), key=lambda r: r["sku"]):
        print(f"  {r}")
