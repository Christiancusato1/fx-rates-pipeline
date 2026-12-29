#!/usr/bin/env python3
"""Track USD exchange rates for Latin American currencies in a local CSV.

Commands:
  fetch   Get today's rates from open.er-api.com and append them to the CSV (idempotent).
  report  Print a Markdown report from the CSV: latest rates, daily % change,
          7d/30d volatility, biggest movers and threshold alerts. No network access.

Standard library only (Python 3.9+). The only network call is an HTTPS GET to
https://open.er-api.com/v6/latest/USD (free, no API key). Rates by Exchange Rate API.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import ssl
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

SOURCE_URL = "https://open.er-api.com/v6/latest/USD"
DEFAULT_CURRENCIES = ("VES", "COP", "ARS", "BRL", "MXN", "CLP", "PEN", "EUR")
FIELDNAMES = ("date", "base", "currency", "rate")
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
ATTRIBUTION = "Rates By Exchange Rate API (https://www.exchangerate-api.com)"


class FetchError(RuntimeError):
    pass


# ----------------------------------------------------------------------------- fetch
def _ssl_context() -> ssl.SSLContext | None:
    """Use certifi's CA bundle when it is installed (fixes python.org builds on macOS)."""
    try:
        import certifi  # type: ignore[import-not-found]
    except ImportError:
        return None
    return ssl.create_default_context(cafile=certifi.where())


def _curl_get(url: str, timeout: float) -> dict:
    """Fallback when Python has no CA certificates: the system curl uses the OS store."""
    curl = shutil.which("curl")
    if not curl:
        raise FetchError(
            "Python cannot verify HTTPS certificates and curl is not available. "
            "On macOS run 'Install Certificates.command' from your Python folder, "
            "or 'pip install certifi'."
        )
    out = subprocess.run(
        [curl, "-fsS", "--max-time", str(int(timeout)), "-A", "latam-fx-tracker-skill", url],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        raise FetchError(f"curl failed: {out.stderr.strip()}")
    return json.loads(out.stdout)


def http_get_json(url: str, timeout: float, retries: int) -> dict:
    last = None
    ctx = _ssl_context()
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "latam-fx-tracker-skill"})
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            if isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
                return _curl_get(url, timeout)
            if not isinstance(exc, urllib.error.HTTPError):
                last = f"URLError: {exc.reason}"
                if attempt < retries:
                    time.sleep(2 ** (attempt - 1))
                continue
            if exc.code not in RETRYABLE_STATUS:
                raise FetchError(f"Provider returned HTTP {exc.code}") from exc
            last = f"HTTP {exc.code}"
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRYABLE_STATUS:
                raise FetchError(f"Provider returned HTTP {exc.code}") from exc
            last = f"HTTP {exc.code}"
        except (TimeoutError, json.JSONDecodeError) as exc:
            last = f"{type(exc).__name__}: {exc}"
        if attempt < retries:
            time.sleep(2 ** (attempt - 1))
    raise FetchError(f"Giving up after {retries} attempts: {last}")


def parse_payload(
    payload: object, currencies: tuple[str, ...]
) -> tuple[date, str, dict[str, float]]:
    """Validate an open.er-api.com /v6/latest payload before anything is written."""
    if not isinstance(payload, dict) or payload.get("result") != "success":
        raise FetchError("Provider did not report success")
    base = payload.get("base_code")
    updated = payload.get("time_last_update_unix")
    rates = payload.get("rates")
    if not isinstance(base, str) or len(base) != 3:
        raise FetchError("Missing or invalid base_code")
    if not isinstance(updated, int) or isinstance(updated, bool) or updated <= 0:
        raise FetchError("Missing or invalid time_last_update_unix")
    if not isinstance(rates, dict):
        raise FetchError("Missing rates object")
    out: dict[str, float] = {}
    for code in currencies:
        value = rates.get(code)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise FetchError(f"Missing or invalid rate for {code}: {value!r}")
        out[code] = float(value)
    # The provider's update time (not the wall clock) decides the row date.
    day = datetime.fromtimestamp(updated, tz=timezone.utc).date()
    return day, base, out


# --------------------------------------------------------------------------- storage
def load_history(path: Path) -> list[tuple[date, str, str, float]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        rows = csv.DictReader(line for line in fh if not line.startswith("#"))
        return [
            (date.fromisoformat(r["date"]), r["base"], r["currency"], float(r["rate"]))
            for r in rows
        ]


def append_rates(path: Path, day: date, base: str, rates: dict[str, float]) -> int:
    """Append rows whose (date, base, currency) is not stored yet. Returns rows written."""
    existing = {(d, b, c) for d, b, c, _ in load_history(path)}
    new = [(day, base, c, r) for c, r in sorted(rates.items()) if (day, base, c) not in existing]
    if not new:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        if header:
            w.writerow(FIELDNAMES)
        for d, b, c, r in new:
            w.writerow((d.isoformat(), b, c, repr(r)))
    return len(new)


# --------------------------------------------------------------------------- metrics
def pct_changes(rates: list[float]) -> list[float]:
    return [(cur / prev - 1.0) * 100.0 for prev, cur in zip(rates, rates[1:])]


def volatility(changes: list[float], window: int) -> float | None:
    return statistics.stdev(changes[-window:]) if len(changes) >= window else None


def compute(history: list[tuple[date, str, str, float]], currencies: tuple[str, ...] | None):
    by_cur: dict[str, dict[date, float]] = defaultdict(dict)
    for d, _b, c, r in history:
        if currencies is None or c in currencies:
            by_cur[c][d] = r
    result = []
    for c in sorted(by_cur):
        series = sorted(by_cur[c].items())
        ch = pct_changes([r for _, r in series])
        result.append(
            {
                "currency": c,
                "date": series[-1][0],
                "rate": series[-1][1],
                "observations": len(series),
                "pct_change": ch[-1] if ch else None,
                "vol_7d": volatility(ch, 7),
                "vol_30d": volatility(ch, 30),
            }
        )
    return result


def fmt(v: float | None, spec: str, suffix: str = "") -> str:
    return "n/a" if v is None else f"{v:{spec}}{suffix}"


def render_report(metrics: list[dict], threshold: float) -> str:
    if not metrics:
        return "No data yet. Run `python3 scripts/fx.py fetch` first."
    latest = max(m["date"] for m in metrics)
    lines = [
        f"# LATAM FX report ({latest.isoformat()})",
        "",
        "Units of currency per 1 USD. "
        "A positive change means the currency **weakened** against the dollar.",
        "",
        "| Currency | Rate | Daily change | Volatility 7d | Volatility 30d | Days of data |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for m in metrics:
        lines.append(
            f"| {m['currency']} | {m['rate']:,.4f} | {fmt(m['pct_change'], '+.2f', '%')} | "
            f"{fmt(m['vol_7d'], '.2f', '%')} | {fmt(m['vol_30d'], '.2f', '%')} | "
            f"{m['observations']} |"
        )
    movers = sorted(
        (m for m in metrics if m["pct_change"] is not None),
        key=lambda m: abs(m["pct_change"]),
        reverse=True,
    )[:3]
    if movers:
        lines += [
            "",
            "**Biggest movers:** "
            + ", ".join(f"{m['currency']} {m['pct_change']:+.2f}%" for m in movers),
        ]
    alerts = [m for m in movers if round(abs(m["pct_change"]), 6) > threshold]
    alerts += [
        m
        for m in metrics
        if m not in movers
        and m["pct_change"] is not None
        and round(abs(m["pct_change"]), 6) > threshold
    ]
    lines += [""]
    if alerts:
        lines.append(
            f"**Alert:** moved more than {threshold:g}% in a day: "
            + ", ".join(m["currency"] for m in alerts)
        )
    else:
        lines.append(f"No currency moved more than {threshold:g}% in the latest day.")
    lines += [
        "",
        f"_{ATTRIBUTION}. Reference rates, not trading quotes; "
        "for VES and ARS this is not necessarily the official or parallel rate._",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------------------- cli
def parse_currencies(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return DEFAULT_CURRENCIES
    codes = tuple(c.strip().upper() for c in raw.split(",") if c.strip())
    bad = [c for c in codes if len(c) != 3 or not c.isalpha()]
    if bad:
        raise SystemExit(f"Invalid currency codes: {', '.join(bad)}")
    return codes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["fetch", "report"])
    p.add_argument(
        "--data", default="fx-rates.csv", help="CSV history file (default: fx-rates.csv)"
    )
    p.add_argument(
        "--currencies", help="Comma-separated ISO codes (default: VES,COP,ARS,BRL,MXN,CLP,PEN,EUR)"
    )
    p.add_argument(
        "--threshold", type=float, default=3.0, help="Alert threshold in %% (default: 3)"
    )
    p.add_argument("--timeout", type=float, default=10.0)
    p.add_argument("--retries", type=int, default=3)
    args = p.parse_args(argv)
    path = Path(args.data)
    currencies = parse_currencies(args.currencies)

    if args.command == "fetch":
        try:
            day, base, rates = parse_payload(
                http_get_json(SOURCE_URL, args.timeout, max(1, args.retries)), currencies
            )
        except FetchError as exc:
            print(f"Fetch failed: {exc}", file=sys.stderr)
            return 1
        written = append_rates(path, day, base, rates)
        print(
            f"Provider date {day.isoformat()}: wrote {written} new rows to {path}"
            + (" (already up to date)" if not written else "")
        )
        print(ATTRIBUTION)
        return 0

    print(
        render_report(
            compute(load_history(path), currencies if args.currencies else None), args.threshold
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
