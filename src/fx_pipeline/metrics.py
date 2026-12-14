"""Per-currency metrics: daily % change, rolling volatility and biggest movers.

Rates are quoted as units of currency per 1 USD, so a positive change means the
currency lost value against the dollar. Volatility is the sample standard deviation
of the last N daily % changes (not annualised). Changes are computed between
consecutive observations, so a missed day simply spans a longer interval.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise

from fx_pipeline.models import RateRecord

SHORT_WINDOW = 7
LONG_WINDOW = 30


@dataclass(frozen=True, slots=True)
class CurrencyMetrics:
    currency: str
    history: tuple[tuple[date, float], ...]
    pct_change: float | None
    volatility_7d: float | None
    volatility_30d: float | None

    @property
    def latest_date(self) -> date:
        return self.history[-1][0]

    @property
    def latest_rate(self) -> float:
        return self.history[-1][1]


def pct_changes(rates: Sequence[float]) -> list[float]:
    """Percentage change between each consecutive pair of rates."""
    return [(curr / prev - 1.0) * 100.0 for prev, curr in pairwise(rates)]


def rolling_volatility(changes: Sequence[float], window: int) -> float | None:
    """Sample stdev of the last ``window`` changes, or ``None`` if there are too few."""
    if window < 2:
        raise ValueError("window must be >= 2")
    if len(changes) < window:
        return None
    return statistics.stdev(changes[-window:])


def compute_metrics(records: Iterable[RateRecord]) -> list[CurrencyMetrics]:
    """Group records by currency (date-sorted) and compute metrics for each."""
    by_currency: dict[str, dict[date, float]] = defaultdict(dict)
    for record in records:
        by_currency[record.currency][record.date] = record.rate

    result = []
    for currency in sorted(by_currency):
        history = tuple(sorted(by_currency[currency].items()))
        changes = pct_changes([rate for _, rate in history])
        result.append(
            CurrencyMetrics(
                currency=currency,
                history=history,
                pct_change=changes[-1] if changes else None,
                volatility_7d=rolling_volatility(changes, SHORT_WINDOW),
                volatility_30d=rolling_volatility(changes, LONG_WINDOW),
            )
        )
    return result


def biggest_movers(metrics: Iterable[CurrencyMetrics], limit: int = 3) -> list[CurrencyMetrics]:
    """Currencies with the largest absolute latest change, largest first."""
    with_change = [m for m in metrics if m.pct_change is not None]
    with_change.sort(key=lambda m: abs(m.pct_change or 0.0), reverse=True)
    return with_change[:limit]
