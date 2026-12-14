from __future__ import annotations

from datetime import date
from pathlib import Path

from fx_pipeline.metrics import compute_metrics
from fx_pipeline.models import RateRecord
from fx_pipeline.report import format_pct, format_rate, render_html, render_markdown, write_reports
from fx_pipeline.storage import load_history


def test_formatting() -> None:
    assert format_rate(3520.447521) == "3,520.45"
    assert format_rate(0.926923) == "0.9269"
    assert format_pct(1.2345, signed=True) == "+1.23%"
    assert format_pct(None) == "n/a"


def test_markdown_summary_from_synthetic_history(synthetic_csv: Path) -> None:
    metrics = compute_metrics(load_history(synthetic_csv))
    md = render_markdown(metrics, 3.0)
    assert md.startswith("# FX rates summary")
    assert "Data as of **2026-02-14**" in md
    assert "## Biggest movers" in md
    assert "1. **" in md
    assert md.count("\n| ") == 1 + 8  # header + one row per currency
    assert "Exchange Rate API" in md


def test_html_dashboard_from_synthetic_history(synthetic_csv: Path) -> None:
    metrics = compute_metrics(load_history(synthetic_csv))
    html = render_html(metrics, 3.0)
    assert html.startswith("<!DOCTYPE html>")
    assert html.count('<svg class="chart"') == 8
    assert html.count("<tr><td>") == 8
    assert "$" not in html.split("<script>")[0]  # every template placeholder substituted
    assert "Rates By Exchange Rate API" in html


def test_single_day_history_renders_placeholders() -> None:
    metrics = compute_metrics([RateRecord(date(2026, 12, 14), "USD", "VES", 939.5581)])
    html = render_html(metrics, 3.0)
    assert "Collecting history: 1 day(s)" in html
    assert "Not enough history yet" in html
    assert "Not enough history yet" in render_markdown(metrics, 3.0)


def test_empty_history() -> None:
    assert "No data yet" in render_markdown([], 3.0)
    assert "No data yet" in render_html([], 3.0)


def test_write_reports_is_deterministic(tmp_path: Path, synthetic_csv: Path) -> None:
    metrics = compute_metrics(load_history(synthetic_csv))
    paths = write_reports(metrics, tmp_path / "docs", 3.0)
    first = [p.read_bytes() for p in paths]
    write_reports(metrics, tmp_path / "docs", 3.0)
    assert [p.name for p in paths] == ["index.html", "SUMMARY.md"]
    assert [p.read_bytes() for p in paths] == first
