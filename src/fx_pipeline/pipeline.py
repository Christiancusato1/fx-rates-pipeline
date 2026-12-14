"""Orchestration: fetch -> store -> metrics -> reports -> alerts."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from fx_pipeline.alerts import Alert, find_alerts, render_alert_markdown
from fx_pipeline.config import Settings
from fx_pipeline.fetch import fetch_snapshot
from fx_pipeline.metrics import CurrencyMetrics, compute_metrics
from fx_pipeline.models import RateRecord, Snapshot
from fx_pipeline.report import write_reports
from fx_pipeline.storage import append_records, load_history, snapshot_to_records


@dataclass(frozen=True, slots=True)
class RunResult:
    snapshot: Snapshot
    written: list[RateRecord]
    alerts: list[Alert]


def run(settings: Settings, client: httpx.Client) -> RunResult:
    """Fetch today's rates, append them, rebuild reports and evaluate alerts.

    Alerts are only raised when new rows were written, so re-running the pipeline
    on the same provider day never produces a second alert.
    """
    snapshot = fetch_snapshot(
        client, settings.source_url, settings.currencies, retries=settings.retries
    )
    written = append_records(settings.data_path, snapshot_to_records(snapshot))
    metrics = report(settings)
    alerts = find_alerts(metrics, settings.alert_threshold_pct) if written else []

    settings.alert_path.unlink(missing_ok=True)
    if alerts:
        settings.alert_path.parent.mkdir(parents=True, exist_ok=True)
        settings.alert_path.write_text(
            render_alert_markdown(alerts, settings.alert_threshold_pct), encoding="utf-8"
        )
    return RunResult(snapshot=snapshot, written=written, alerts=alerts)


def report(settings: Settings) -> list[CurrencyMetrics]:
    """Rebuild the dashboard and summary from the stored history."""
    wanted = set(settings.currencies)
    history = [r for r in load_history(settings.data_path) if r.currency in wanted]
    metrics = compute_metrics(history)
    write_reports(metrics, settings.docs_dir, settings.alert_threshold_pct)
    return metrics
