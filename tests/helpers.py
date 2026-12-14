"""Test helpers shared across modules. HTTP goes through httpx.MockTransport only."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

CURRENCIES = ("VES", "COP", "ARS", "BRL", "MXN", "CLP", "PEN", "EUR")
URL = "https://fx.example.test/v6/latest/USD"
# 2026-12-14T00:02:31Z, the provider timestamp seen when this project was seeded.
PROVIDER_TS = 1797206551


def make_payload(ts: int = PROVIDER_TS) -> dict[str, Any]:
    """A valid provider payload with the real rates fetched on 2026-12-14."""
    rates = {
        "USD": 1,
        "VES": 939.5581,
        "COP": 3520.447521,
        "ARS": 1629.1393,
        "BRL": 5.743835,
        "MXN": 19.84738,
        "CLP": 1035.031029,
        "PEN": 3.476069,
        "EUR": 0.926923,
    }
    return {
        "result": "success",
        "base_code": "USD",
        "time_last_update_unix": ts,
        "rates": rates,
    }


def mock_client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))
