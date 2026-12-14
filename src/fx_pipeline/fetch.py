"""Fetch and validate the latest rates from the provider, with retries."""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any, TypeGuard

import httpx

from fx_pipeline.models import Snapshot

log = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class FetchError(RuntimeError):
    """The provider could not be reached or kept failing after all retries."""


class SchemaError(FetchError):
    """The provider answered, but the payload does not match the expected schema."""


class _RetryableError(Exception):
    """A transient failure worth another attempt."""


def fetch_snapshot(
    client: httpx.Client,
    url: str,
    currencies: Iterable[str],
    *,
    retries: int = 3,
    backoff_s: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Snapshot:
    """GET ``url`` and return a validated :class:`Snapshot`.

    Transport errors, timeouts, invalid JSON and retryable HTTP statuses are retried
    with exponential backoff. Schema errors and other 4xx responses fail immediately,
    because retrying would not change the outcome.
    """
    if retries < 1:
        raise ValueError("retries must be >= 1")
    wanted = tuple(currencies)
    last_error: _RetryableError | None = None
    for attempt in range(1, retries + 1):
        try:
            payload = _get_json(client, url)
        except _RetryableError as exc:
            last_error = exc
            log.warning("Fetch attempt %d/%d failed: %s", attempt, retries, exc)
            if attempt < retries:
                sleep(backoff_s * 2 ** (attempt - 1))
            continue
        return parse_payload(payload, wanted)
    raise FetchError(f"Giving up after {retries} attempts: {last_error}") from last_error


def _get_json(client: httpx.Client, url: str) -> Any:
    try:
        response = client.get(url)
    except httpx.TransportError as exc:
        raise _RetryableError(f"{type(exc).__name__}: {exc}") from exc
    if response.status_code in RETRYABLE_STATUS:
        raise _RetryableError(f"HTTP {response.status_code}")
    if response.is_error:
        raise FetchError(f"Provider returned HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise _RetryableError("Response body is not valid JSON") from exc


def parse_payload(payload: Any, currencies: Iterable[str]) -> Snapshot:
    """Validate an open.er-api.com ``/v6/latest`` payload and keep only ``currencies``."""
    if not isinstance(payload, dict):
        raise SchemaError("Payload is not a JSON object")
    if payload.get("result") != "success":
        raise SchemaError(f"Provider reported failure: {payload.get('error-type', 'unknown')}")

    base = payload.get("base_code")
    if not isinstance(base, str) or len(base) != 3:
        raise SchemaError("Missing or invalid 'base_code'")

    updated = payload.get("time_last_update_unix")
    if not isinstance(updated, int) or isinstance(updated, bool) or updated <= 0:
        raise SchemaError("Missing or invalid 'time_last_update_unix'")

    raw_rates = payload.get("rates")
    if not isinstance(raw_rates, dict):
        raise SchemaError("Missing or invalid 'rates' object")

    rates: dict[str, float] = {}
    for code in currencies:
        value = raw_rates.get(code)
        if not _is_positive_number(value):
            raise SchemaError(f"Missing or invalid rate for {code}: {value!r}")
        rates[code] = float(value)

    updated_at = datetime.fromtimestamp(updated, tz=UTC)
    return Snapshot(date=updated_at.date(), base=base, rates=rates, provider_updated_at=updated_at)


def _is_positive_number(value: object) -> TypeGuard[float]:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )
