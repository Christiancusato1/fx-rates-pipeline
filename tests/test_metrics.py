from __future__ import annotations

import statistics
from datetime import date, timedelta

import pytest

from fx_pipeline.metrics import (
    biggest_movers,
    compute_metrics,
    pct_changes,
    rolling_volatility,
)
from fx_pipeline.models import RateRecord


def series(currency: str, rates: list[float]) -> list[RateRecord]:
    start = date(2026, 12, 1)
    return [
        RateRecord(start + timedelta(days=i), "USD", currency, rate) for i, rate in enumerate(rates)
    ]


def test_pct_changes() -> None:
    assert pct_changes([100.0, 110.0, 99.0]) == pytest.approx([10.0, -10.0])
    assert pct_changes([100.0]) == []


def test_rolling_volatility_uses_last_window_sample_stdev() -> None:
    changes = [5.0, 1.0, 2.0, 3.0, 4.0]
    assert rolling_volatility(changes, 3) == pytest.approx(statistics.stdev([2.0, 3.0, 4.0]))
    assert rolling_volatility(changes, 3) == pytest.approx(1.0)


def test_rolling_volatility_needs_a_full_window() -> None:
    assert rolling_volatility([1.0, 2.0], 7) is None
    with pytest.raises(ValueError):
        rolling_volatility([1.0, 2.0], 1)


def test_compute_metrics_sorts_by_date_and_groups_by_currency() -> None:
    records = series("VES", [100.0, 102.0, 99.96])[::-1] + series("EUR", [0.9])
    eur, ves = compute_metrics(records)

    assert ves.currency == "VES"
    assert [rate for _, rate in ves.history] == [100.0, 102.0, 99.96]
    assert ves.latest_rate == 99.96
    assert ves.latest_date == date(2026, 12, 3)
    assert ves.pct_change == pytest.approx(-2.0)
    assert ves.volatility_7d is None

    assert eur.pct_change is None


def test_volatility_windows() -> None:
    rates = [100.0 * (1.01 if i % 2 else 0.99) ** 1 for i in range(31)]
    (m,) = compute_metrics(series("ARS", rates))
    changes = pct_changes(rates)
    assert m.volatility_7d == pytest.approx(statistics.stdev(changes[-7:]))
    assert m.volatility_30d == pytest.approx(statistics.stdev(changes))


def test_biggest_movers_by_absolute_change() -> None:
    records = (
        series("VES", [100.0, 105.0])
        + series("EUR", [1.0, 0.98])
        + series("COP", [100.0, 101.0])
        + series("BRL", [5.0])
    )
    movers = biggest_movers(compute_metrics(records), limit=2)
    assert [m.currency for m in movers] == ["VES", "EUR"]
