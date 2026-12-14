from __future__ import annotations

import dataclasses

import httpx

from fx_pipeline import pipeline
from fx_pipeline.config import Settings

from helpers import PROVIDER_TS, make_payload, mock_client


def client_for(payload: dict) -> httpx.Client:
    return mock_client(lambda request: httpx.Response(200, json=payload))


def test_run_end_to_end_is_idempotent(settings: Settings) -> None:
    first = pipeline.run(settings, client_for(make_payload()))
    assert len(first.written) == 8
    assert (settings.docs_dir / "index.html").exists()
    assert (settings.docs_dir / "SUMMARY.md").exists()
    assert not settings.alert_path.exists()

    csv_before = settings.data_path.read_text()
    second = pipeline.run(settings, client_for(make_payload()))
    assert second.written == []
    assert settings.data_path.read_text() == csv_before


def test_run_writes_alert_only_for_new_data(settings: Settings) -> None:
    pipeline.run(settings, client_for(make_payload()))

    jumped = make_payload(ts=PROVIDER_TS + 86_400)
    jumped["rates"]["VES"] *= 1.10
    result = pipeline.run(settings, client_for(jumped))
    assert [a.currency for a in result.alerts] == ["VES"]
    assert settings.alert_path.read_text().startswith("# FX alert 2026-12-15: VES")

    # Re-running on the same provider day must not re-alert.
    rerun = pipeline.run(settings, client_for(jumped))
    assert rerun.alerts == []
    assert not settings.alert_path.exists()


def test_report_ignores_unconfigured_currencies(settings: Settings) -> None:
    pipeline.run(settings, client_for(make_payload()))
    metrics = pipeline.report(dataclasses.replace(settings, currencies=("VES", "EUR")))
    assert [m.currency for m in metrics] == ["EUR", "VES"]
