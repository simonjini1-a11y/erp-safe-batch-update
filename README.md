# ERP Safe Batch Update (sample)

A safety-first pattern for batch-updating records in an ERP through UI automation, with dry-run, audit trail, and race-condition defense.

## Overview

A small, self-contained example of a pattern I use in production: updating a field across many records in an ERP through its **UI-automation surface** (not a safe bulk write API, because the vendor doesn't expose one for this operation) — with a dry-run mode, a cryptographic audit trail of every change, and defenses against the grid changing underneath you mid-run.

This repo is a clean-room, language-agnostic recreation of the pattern behind a Windows/PowerShell tool I built and run against SAP Business One's UI and DI APIs. No company, customer, employee or real ERP schema data of any kind — the "grid" here is a fictional in-memory catalog, and the automation target is a mock, not a live SAP client.

## Architecture

![Architecture diagram](architecture.png)

preflight SHA-256 snapshot (`audit.py`) -> find targets (frozen copies) -> per batch: rebuild row map, re-check each row, write or skip (`batch_updater.py` against `mock_erp_ui.py`) -> post-flight snapshot and audit delta -> report

A `BatchUpdater` finds records matching a condition, then updates one field on each, in batches — but only after re-confirming, right before each write, that the record hasn't changed since it was selected:

1. **`audit.py`** — SHA-256 digest of a record's relevant fields, before and after, so every run has a tamper-evident before/after trail, not just a log line.
2. **`mock_erp_ui.py`** — stands in for a real UI-automation surface: a grid addressed by row index, where another user can resort or filter it mid-run, so a row index you read a moment ago may now point at the wrong record (or none).
3. **`batch_updater.py`** — orchestrates the update: finds targets, re-validates the row map every batch, and skips (never overwrites) a row whose protected fields no longer match what was true when it was selected.
4. **`demo.py`** — runs a dry run, then an apply where an external edit lands in the gap between "find targets" and "write," and shows the audit trail and the one row that got correctly skipped.

## Key features (what's production-grade here)

- Tamper-evident before/after audit trail: SHA-256 per record, compared after every run (`audit.py`)
- Dry-run mode that reports the candidates without writing anything (`batch_updater.py`)
- Row identity re-validated every batch by business key, so a resorted grid never causes a write to the wrong row
- Protected-field check: a row that changed underneath the run is skipped and counted, never overwritten
- Duplicate business keys fail closed: `audit.snapshot()` refuses to build a before/after trail when two records share a key (it can't be trusted), and `MockGridUI.row_map()` marks a duplicated key as ambiguous so the matching rows are skipped rather than one of them being silently written twice while the report claims full success
- Tests cover the race condition directly, not only the happy path (`tests/test_batch_updater.py`)

## Tech stack

Python 3, standard library only (no external runtime dependencies). `pytest` for tests. Mock UI-automation target in place of the real Windows/SAP Business One UI surface used in production.

## Run it

```bash
pip install -r requirements.txt
python -m pytest -q
python demo.py
```

## What this is not

This is not the production code, and it does not connect to any real system. It contains no real business logic specific to any employer, no customer or company data, and no credentials. It exists to show the safety pattern — audit trail, dry run, race-condition defense — for anyone evaluating how I think about automation that writes to a live production system with no human watching each step.

## License

All rights reserved — see [LICENSE](LICENSE). This is a public portfolio demo; viewing is welcome, but reuse requires permission.
