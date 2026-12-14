"""Render the static HTML dashboard and the Markdown summary.

Output depends only on the data (no wall-clock timestamps), so re-running the
report on unchanged data produces byte-identical files and no git diff.
"""

from __future__ import annotations

from collections.abc import Sequence
from html import escape
from importlib.resources import files
from pathlib import Path
from string import Template

from fx_pipeline.charts import line_chart_svg
from fx_pipeline.metrics import CurrencyMetrics, biggest_movers

ATTRIBUTION_URL = "https://www.exchangerate-api.com"
NOT_AVAILABLE = "n/a"


def format_rate(rate: float) -> str:
    return f"{rate:,.2f}" if rate >= 100 else f"{rate:,.4f}"


def format_pct(value: float | None, *, signed: bool = False) -> str:
    if value is None:
        return NOT_AVAILABLE
    return f"{value:+.2f}%" if signed else f"{value:.2f}%"


def render_markdown(metrics: Sequence[CurrencyMetrics], threshold_pct: float) -> str:
    if not metrics:
        return "# FX rates summary\n\nNo data yet. Run `fx-pipeline run` first.\n"

    as_of = max(m.latest_date for m in metrics).isoformat()
    lines = [
        "# FX rates summary",
        "",
        f"Data as of **{as_of}** (units of currency per 1 USD). "
        f"Alert threshold: {threshold_pct:g}% daily move.",
        "",
        "| Currency | Rate | Daily change | Volatility 7d | Volatility 30d | Days |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    lines += [
        f"| {m.currency} | {format_rate(m.latest_rate)} | {format_pct(m.pct_change, signed=True)}"
        f" | {format_pct(m.volatility_7d)} | {format_pct(m.volatility_30d)} | {len(m.history)} |"
        for m in metrics
    ]
    movers = biggest_movers(metrics)
    lines += ["", "## Biggest movers", ""]
    if movers:
        lines += [
            f"{rank}. **{m.currency}** {format_pct(m.pct_change, signed=True)}"
            for rank, m in enumerate(movers, start=1)
        ]
    else:
        lines.append("Not enough history yet: at least two daily observations are needed.")
    lines += [
        "",
        "Positive change = the currency weakened against USD. Volatility is the sample "
        "standard deviation of daily % changes over the window.",
        "",
        f"Rates by [Exchange Rate API]({ATTRIBUTION_URL}).",
        "",
    ]
    return "\n".join(lines)


def render_html(metrics: Sequence[CurrencyMetrics], threshold_pct: float) -> str:
    template = Template(
        files("fx_pipeline").joinpath("templates/dashboard.html").read_text(encoding="utf-8")
    )
    as_of = max(m.latest_date for m in metrics).isoformat() if metrics else NOT_AVAILABLE
    movers = biggest_movers(metrics)
    return template.substitute(
        as_of=escape(as_of),
        threshold=escape(f"{threshold_pct:g}"),
        movers=_movers_html(movers),
        cards="\n".join(_card_html(m) for m in metrics) or "<p>No data yet.</p>",
        table_rows="\n".join(_row_html(m) for m in metrics),
        attribution_url=ATTRIBUTION_URL,
    )


def write_reports(
    metrics: Sequence[CurrencyMetrics], docs_dir: Path, threshold_pct: float
) -> list[Path]:
    docs_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        docs_dir / "index.html": render_html(metrics, threshold_pct),
        docs_dir / "SUMMARY.md": render_markdown(metrics, threshold_pct),
    }
    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")
    return list(outputs)


def _change_html(value: float | None) -> str:
    if value is None:
        return f'<span class="change">{NOT_AVAILABLE}</span>'
    arrow = "▲" if value > 0 else "▼" if value < 0 else "■"
    return f'<span class="change">{arrow} {escape(format_pct(value, signed=True))}</span>'


def _card_html(m: CurrencyMetrics) -> str:
    return f"""<article class="card">
  <header><h3>{escape(m.currency)}</h3>{_change_html(m.pct_change)}</header>
  <p class="rate">{escape(format_rate(m.latest_rate))} <small>per USD</small></p>
  {line_chart_svg(m.currency, m.history)}
  <dl>
    <div><dt>Vol 7d</dt><dd>{escape(format_pct(m.volatility_7d))}</dd></div>
    <div><dt>Vol 30d</dt><dd>{escape(format_pct(m.volatility_30d))}</dd></div>
    <div><dt>Days</dt><dd>{len(m.history)}</dd></div>
  </dl>
</article>"""


def _row_html(m: CurrencyMetrics) -> str:
    cells = (
        m.currency,
        m.latest_date.isoformat(),
        format_rate(m.latest_rate),
        format_pct(m.pct_change, signed=True),
        format_pct(m.volatility_7d),
        format_pct(m.volatility_30d),
    )
    return "<tr>" + "".join(f"<td>{escape(c)}</td>" for c in cells) + "</tr>"


def _movers_html(movers: Sequence[CurrencyMetrics]) -> str:
    if not movers:
        return (
            '<p class="muted">Not enough history yet: at least two daily observations '
            "are needed to rank movers.</p>"
        )
    items = "".join(
        f"<li><strong>{escape(m.currency)}</strong> {_change_html(m.pct_change)}</li>"
        for m in movers
    )
    return f'<ol class="movers">{items}</ol>'
