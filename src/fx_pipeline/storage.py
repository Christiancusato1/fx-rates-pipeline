"""CSV history: idempotent appends and loading.

The file is long-format (one row per date/currency) so new currencies can be added
without rewriting old rows. Lines starting with ``#`` are treated as comments.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path

from fx_pipeline.models import RateRecord, Snapshot

FIELDNAMES = ("date", "base", "currency", "rate")


def snapshot_to_records(snapshot: Snapshot) -> list[RateRecord]:
    return [
        RateRecord(date=snapshot.date, base=snapshot.base, currency=code, rate=rate)
        for code, rate in sorted(snapshot.rates.items())
    ]


def load_history(path: Path) -> list[RateRecord]:
    """Read every record from ``path``; a missing file is an empty history."""
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(_without_comments(handle))
        return [
            RateRecord(
                date=date.fromisoformat(row["date"]),
                base=row["base"],
                currency=row["currency"],
                rate=float(row["rate"]),
            )
            for row in reader
        ]


def append_records(path: Path, records: Iterable[RateRecord]) -> list[RateRecord]:
    """Append records whose (date, base, currency) key is not stored yet.

    Returns the records actually written, so re-running for the same day is a no-op.
    """
    existing = {record.key for record in load_history(path)}
    new: list[RateRecord] = []
    for record in records:
        if record.key not in existing:
            existing.add(record.key)
            new.append(record)
    if not new:
        return []

    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if write_header:
            writer.writerow(FIELDNAMES)
        for record in new:
            writer.writerow(
                (record.date.isoformat(), record.base, record.currency, repr(record.rate))
            )
    return new


def _without_comments(lines: Iterable[str]) -> Iterator[str]:
    return (line for line in lines if not line.startswith("#"))
