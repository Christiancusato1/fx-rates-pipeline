"""Threshold alerts, rendered as the body of a GitHub Issue."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from fx_pipeline.metrics import CurrencyMetrics

# Changes are compared at this precision so float noise (e.g. 3.0000000000000004)
# cannot trip a threshold the move only touches.
COMPARE_DECIMALS = 6


@dataclass(frozen=True, slots=True)
class Alert:
    currency: str
    date: date
    rate: float
    pct_change: float


def find_alerts(metrics: Iterable[CurrencyMetrics], threshold_pct: float) -> list[Alert]:
    """Currencies whose latest absolute % change is strictly above ``threshold_pct``."""
    if threshold_pct < 0:
        raise ValueError("threshold_pct must be >= 0")
    alerts = [
        Alert(m.currency, m.latest_date, m.latest_rate, m.pct_change)
        for m in metrics
        if m.pct_change is not None and round(abs(m.pct_change), COMPARE_DECIMALS) > threshold_pct
    ]
    return sorted(alerts, key=lambda a: abs(a.pct_change), reverse=True)


def alert_title(alerts: Sequence[Alert], threshold_pct: float) -> str:
    """Stable per-day title, so the workflow can skip issues it already opened."""
    day = max(a.date for a in alerts).isoformat()
    codes = ", ".join(a.currency for a in alerts)
    return f"FX alert {day}: {codes} moved more than {threshold_pct:g}%"


def render_alert_markdown(alerts: Sequence[Alert], threshold_pct: float) -> str:
    """Issue body. The first line is a ``#`` heading holding :func:`alert_title`."""
    lines = [
        f"# {alert_title(alerts, threshold_pct)}",
        "",
        f"One or more currencies moved more than **{threshold_pct:g}%** against USD.",
        "",
        "| Currency | Date | Rate (per USD) | Daily change |",
        "|---|---|---:|---:|",
    ]
    lines += [
        f"| {a.currency} | {a.date.isoformat()} | {a.rate:,.4f} | {a.pct_change:+.2f}% |"
        for a in alerts
    ]
    lines += ["", "_Opened automatically by the fx-rates-pipeline daily workflow._", ""]
    return "\n".join(lines)
