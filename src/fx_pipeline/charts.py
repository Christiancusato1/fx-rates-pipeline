"""Dependency-free inline SVG line charts for the dashboard."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from html import escape

WIDTH = 320
HEIGHT = 120
PAD_X = 4
PAD_TOP = 10
PAD_BOTTOM = 18


def line_chart_svg(currency: str, history: Sequence[tuple[date, float]]) -> str:
    """Render a single-series line chart; the page script adds the hover layer.

    The raw points travel in ``data-points`` so the tooltip shows exact values.
    """
    if len(history) < 2:
        return (
            f'<p class="chart-empty">Collecting history: {len(history)} day(s) so far. '
            "The chart appears after the second daily run.</p>"
        )

    rates = [rate for _, rate in history]
    low, high = min(rates), max(rates)
    span = (high - low) or 1.0
    step = (WIDTH - 2 * PAD_X) / (len(history) - 1)
    plot_h = HEIGHT - PAD_TOP - PAD_BOTTOM

    coords = [
        (PAD_X + i * step, PAD_TOP + (high - rate) / span * plot_h)
        for i, (_, rate) in enumerate(history)
    ]
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    data = json.dumps(
        [
            [day.isoformat(), rate, round(x, 1), round(y, 1)]
            for (day, rate), (x, y) in zip(history, coords, strict=True)
        ]
    )
    first, last = history[0][0].isoformat(), history[-1][0].isoformat()
    label = f"{currency} per USD from {first} to {last}, range {low:g} to {high:g}"
    return (
        f'<svg class="chart" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="{escape(label)}" data-points="{escape(data)}">'
        f'<line class="baseline" x1="{PAD_X}" y1="{HEIGHT - PAD_BOTTOM}" '
        f'x2="{WIDTH - PAD_X}" y2="{HEIGHT - PAD_BOTTOM}"/>'
        f'<polyline class="series" points="{points}"/>'
        f'<text class="axis" x="{PAD_X}" y="{HEIGHT - 4}">{first}</text>'
        f'<text class="axis" x="{WIDTH - PAD_X}" y="{HEIGHT - 4}" text-anchor="end">{last}</text>'
        f'<line class="crosshair" y1="{PAD_TOP}" y2="{HEIGHT - PAD_BOTTOM}" visibility="hidden"/>'
        '<circle class="marker" r="4" visibility="hidden"/>'
        "</svg>"
    )
