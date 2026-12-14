from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

from fx_pipeline.models import RateRecord, Snapshot
from fx_pipeline.storage import append_records, load_history, snapshot_to_records


def snapshot(day: date, ves: float = 939.5581) -> Snapshot:
    return Snapshot(
        date=day,
        base="USD",
        rates={"VES": ves, "EUR": 0.926923},
        provider_updated_at=datetime(day.year, day.month, day.day, tzinfo=UTC),
    )


def test_missing_file_is_empty_history(tmp_path: Path) -> None:
    assert load_history(tmp_path / "nope.csv") == []


def test_first_append_writes_header_and_rows(tmp_path: Path) -> None:
    path = tmp_path / "data" / "rates.csv"
    written = append_records(path, snapshot_to_records(snapshot(date(2026, 12, 14))))
    assert len(written) == 2
    lines = path.read_text().splitlines()
    assert lines[0] == "date,base,currency,rate"
    assert lines[1:] == ["2026-12-14,USD,EUR,0.926923", "2026-12-14,USD,VES,939.5581"]


def test_same_date_twice_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "rates.csv"
    records = snapshot_to_records(snapshot(date(2026, 12, 14)))
    append_records(path, records)
    before = path.read_text()

    # Even with a different rate, the first stored value for the day wins.
    assert append_records(path, snapshot_to_records(snapshot(date(2026, 12, 14), 999.0))) == []
    assert path.read_text() == before


def test_new_date_is_appended(tmp_path: Path) -> None:
    path = tmp_path / "rates.csv"
    append_records(path, snapshot_to_records(snapshot(date(2026, 12, 14))))
    written = append_records(path, snapshot_to_records(snapshot(date(2026, 12, 15), 950.0)))
    assert [r.date for r in written] == [date(2026, 12, 15)] * 2
    assert len(load_history(path)) == 4
    assert path.read_text().count("date,base,currency,rate") == 1


def test_duplicates_within_one_batch_are_dropped(tmp_path: Path) -> None:
    record = RateRecord(date(2026, 12, 14), "USD", "VES", 939.5581)
    assert append_records(tmp_path / "rates.csv", [record, record]) == [record]


def test_load_round_trips_and_skips_comments(synthetic_csv: Path) -> None:
    history = load_history(synthetic_csv)
    assert len(history) == 45 * 8
    assert history[0] == RateRecord(date(2026, 1, 1), "USD", "ARS", 1600.0)
