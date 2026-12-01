"""
Cryptographic audit trail for a bulk field update: hash a set of records'
relevant fields before and after an operation, and report exactly what
changed. The hash makes the audit tamper-evident -- you can prove what the
data looked like before and after, not just trust a log message.
"""
import hashlib
from dataclasses import dataclass


def digest_record(record: dict, fields: list) -> str:
    """SHA-256 over a record's audited fields, in a fixed field order."""
    basis = "|".join(f"{f}={record.get(f, '')}" for f in fields)
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def snapshot(records: list, fields: list, key_field: str = "key") -> dict:
    """Maps each record's business key -> digest, for later comparison."""
    return {r[key_field]: digest_record(r, fields) for r in records}


@dataclass
class AuditDelta:
    key: str
    before: str
    after: str


def compare_snapshots(before: dict, after: dict) -> list:
    """Every key whose digest changed (or appeared/disappeared) between two snapshots."""
    deltas = []
    keys = set(before) | set(after)
    for key in sorted(keys):
        b, a = before.get(key), after.get(key)
        if b != a:
            deltas.append(AuditDelta(key=key, before=b or "<absent>", after=a or "<absent>"))
    return deltas
