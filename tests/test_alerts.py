from __future__ import annotations

from datetime import date, timedelta

import pytest

from fx_pipeline.alerts import alert_title, find_alerts, render_alert_markdown
from fx_pipeline.metrics import compute_metrics
from fx_pipeline.models import RateRecord


def metrics_for(moves: dict[str, float]):
    day = date(2026, 12, 14)
    records = []
    for currency, pct in moves.items():
        records.append(RateRecord(day - timedelta(days=1), "USD", currency, 100.0))
        records.append(RateRecord(day, "USD", currency, 100.0 * (1 + pct / 100)))
    return compute_metrics(records)


def test_only_moves_strictly_above_threshold_alert() -> None:
    alerts = find_alerts(metrics_for({"VES": 3.5, "ARS": -4.0, "EUR": 1.0, "COP": 3.0}), 3.0)
    assert [a.currency for a in alerts] == ["ARS", "VES"]
    assert alerts[0].pct_change == pytest.approx(-4.0)


def test_currencies_without_change_never_alert() -> None:
    single_day = compute_metrics([RateRecord(date(2026, 12, 14), "USD", "VES", 939.0)])
    assert find_alerts(single_day, 0.0) == []


def test_negative_threshold_is_rejected() -> None:
    with pytest.raises(ValueError):
        find_alerts([], -1)


def test_alert_markdown_starts_with_stable_title() -> None:
    alerts = find_alerts(metrics_for({"VES": 5.0}), 3.0)
    body = render_alert_markdown(alerts, 3.0)
    assert alert_title(alerts, 3.0) == "FX alert 2026-12-14: VES moved more than 3%"
    assert body.splitlines()[0] == "# FX alert 2026-12-14: VES moved more than 3%"
    assert "| VES | 2026-12-14 | 105.0000 | +5.00% |" in body
