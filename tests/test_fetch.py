from __future__ import annotations

import math
from datetime import date

import httpx
import pytest

from fx_pipeline.fetch import FetchError, SchemaError, fetch_snapshot, parse_payload

from helpers import CURRENCIES, URL, make_payload, mock_client


class TestParsePayload:
    def test_valid_payload_keeps_only_requested_currencies(self) -> None:
        snapshot = parse_payload(make_payload(), CURRENCIES)
        assert snapshot.date == date(2026, 12, 14)
        assert snapshot.base == "USD"
        assert set(snapshot.rates) == set(CURRENCIES)
        assert snapshot.rates["VES"] == pytest.approx(939.5581)

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda p: p.update(result="error", **{"error-type": "unsupported-code"}),
            lambda p: p.pop("base_code"),
            lambda p: p.update(base_code=123),
            lambda p: p.update(time_last_update_unix="yesterday"),
            lambda p: p.update(time_last_update_unix=True),
            lambda p: p.update(rates=[1, 2, 3]),
            lambda p: p["rates"].pop("VES"),
            lambda p: p["rates"].update(VES=-1.0),
            lambda p: p["rates"].update(VES=0),
            lambda p: p["rates"].update(VES="939.5"),
            lambda p: p["rates"].update(VES=True),
            lambda p: p["rates"].update(VES=math.nan),
        ],
    )
    def test_invalid_payloads_raise_schema_error(self, mutate) -> None:
        payload = make_payload()
        mutate(payload)
        with pytest.raises(SchemaError):
            parse_payload(payload, CURRENCIES)

    def test_non_object_payload(self) -> None:
        with pytest.raises(SchemaError, match="not a JSON object"):
            parse_payload(["not", "a", "dict"], CURRENCIES)


class TestFetchSnapshot:
    def test_success_on_first_attempt(self) -> None:
        sleeps: list[float] = []
        client = mock_client(lambda request: httpx.Response(200, json=make_payload()))
        snapshot = fetch_snapshot(client, URL, CURRENCIES, sleep=sleeps.append)
        assert snapshot.rates["ARS"] == pytest.approx(1629.1393)
        assert sleeps == []

    def test_retries_transient_errors_with_exponential_backoff(self) -> None:
        responses = iter(
            [httpx.Response(503), httpx.Response(429), httpx.Response(200, json=make_payload())]
        )
        sleeps: list[float] = []
        client = mock_client(lambda request: next(responses))
        snapshot = fetch_snapshot(
            client, URL, CURRENCIES, retries=3, backoff_s=0.5, sleep=sleeps.append
        )
        assert snapshot.base == "USD"
        assert sleeps == [0.5, 1.0]

    def test_timeouts_exhaust_retries(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            raise httpx.ReadTimeout("timed out", request=request)

        sleeps: list[float] = []
        with pytest.raises(FetchError, match="Giving up after 3 attempts"):
            fetch_snapshot(mock_client(handler), URL, CURRENCIES, retries=3, sleep=sleeps.append)
        assert calls == 3
        assert len(sleeps) == 2

    def test_invalid_json_is_retried(self) -> None:
        responses = iter(
            [httpx.Response(200, text="<html>"), httpx.Response(200, json=make_payload())]
        )
        client = mock_client(lambda request: next(responses))
        assert fetch_snapshot(client, URL, CURRENCIES, retries=2, sleep=lambda _: None)

    def test_client_errors_are_not_retried(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(404)

        with pytest.raises(FetchError, match="HTTP 404"):
            fetch_snapshot(mock_client(handler), URL, CURRENCIES, retries=3, sleep=lambda _: None)
        assert calls == 1

    def test_schema_errors_are_not_retried(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"result": "error", "error-type": "quota"})

        with pytest.raises(SchemaError):
            fetch_snapshot(mock_client(handler), URL, CURRENCIES, retries=3, sleep=lambda _: None)
        assert calls == 1

    def test_rejects_non_positive_retries(self) -> None:
        with pytest.raises(ValueError):
            fetch_snapshot(mock_client(lambda r: httpx.Response(200)), URL, CURRENCIES, retries=0)
