# fx-rates-pipeline

[![CI](https://github.com/Christiancusato1/fx-rates-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/Christiancusato1/fx-rates-pipeline/actions/workflows/ci.yml)
[![Daily FX pipeline](https://github.com/Christiancusato1/fx-rates-pipeline/actions/workflows/daily.yml/badge.svg)](https://github.com/Christiancusato1/fx-rates-pipeline/actions/workflows/daily.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A small, production-style data pipeline that tracks **USD exchange rates for Latin American
currencies** (VES, COP, ARS, BRL, MXN, CLP, PEN) plus EUR. Every day a scheduled GitHub Actions
workflow fetches the latest rates, appends them to a git-versioned CSV, computes volatility
metrics, publishes a static dashboard to GitHub Pages and opens a GitHub Issue when a currency
moves more than a configurable threshold.


## Why

LATAM currencies can move several percent in a day. Freelancers, importers and small finance
teams often track them by hand in spreadsheets. This project shows how to automate that job end to
end with a small footprint: no servers, no database, no API keys, one runtime dependency
(`httpx`), and everything auditable in git history.

It is also a compact reference for patterns I use in client work: retries with backoff, schema
validation at the boundary, idempotent writes, deterministic outputs, a test suite with no
network access, CI on every push, and a scheduled job that commits its own results.

## Architecture

```mermaid
flowchart LR
    A[open.er-api.com<br/>/v6/latest/USD] -->|httpx, timeout,<br/>retries + backoff| B[fetch.py<br/>schema validation]
    B --> C[storage.py<br/>idempotent append]
    C --> D[(data/rates.csv<br/>git-versioned)]
    D --> E[metrics.py<br/>% change, volatility,<br/>movers]
    E --> F[report.py + charts.py]
    F --> G[docs/index.html<br/>docs/SUMMARY.md]
    E --> H[alerts.py]
    H -->|move > threshold| I[build/alert.md]
    I -->|gh issue create| J[GitHub Issue]
    G -->|deploy-pages| K[GitHub Pages]
```

```
src/fx_pipeline/
  config.py     Settings from FX_* env vars
  models.py     Snapshot and RateRecord value objects
  fetch.py      HTTP fetch with retries + payload schema validation
  storage.py    CSV load and idempotent append
  metrics.py    daily % change, 7d/30d rolling volatility, biggest movers
  alerts.py     threshold check and GitHub Issue body
  charts.py     dependency-free inline SVG line charts
  report.py     HTML dashboard + Markdown summary
  pipeline.py   orchestration (run / report)
  cli.py        `fx-pipeline` entrypoint
  templates/dashboard.html
```

## Data source

[ExchangeRate-API open access endpoint](https://www.exchangerate-api.com/docs/free):
`https://open.er-api.com/v6/latest/USD`

- Free, no API key, updated once per day (around 00:00 UTC).
- Covers 160+ currencies, **including VES**, which many free FX APIs do not.
- Terms require attribution, which the dashboard and summary include ("Rates By Exchange Rate API").
- The provider's `time_last_update_unix` (not the wall clock) decides the row date, so running
  the pipeline twice on the same provider day is a no-op.

Verified working on 2026-12-14. The rates in `data/rates.csv` come from that live fetch:

| Currency | Per 1 USD |
|---|---:|
| ARS | 1,629.1393 |
| BRL | 5.743835 |
| CLP | 1,035.031029 |
| COP | 3,520.447521 |
| EUR | 0.926923 |
| MXN | 19.84738 |
| PEN | 3.476069 |
| VES | 939.5581 |

> The provider aggregates rates from its own sources. For currencies with several market rates
> (notably VES and ARS), this is not necessarily the official central-bank rate or the parallel
> market rate. Treat it as a reference rate, not a trading quote.

## Quick start

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

fx-pipeline run       # fetch today's rates, append to data/rates.csv, rebuild docs/, check alerts
fx-pipeline report    # rebuild docs/ from the stored history only (no network)
open docs/index.html
```

Preview the dashboard with more history using the **synthetic** test fixture (a seeded random
walk, clearly labelled as not real data, kept out of `data/`):

```bash
fx-pipeline report --data tests/fixtures/synthetic_rates.csv --docs-dir /tmp/fx-demo
open /tmp/fx-demo/index.html
```

Run the checks:

```bash
pytest            # 52 tests, no network access (HTTP is mocked with httpx.MockTransport)
ruff check . && ruff format --check .
mypy              # strict mode
```

### Docker

```bash
docker build -t fx-rates-pipeline .
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/docs:/app/docs" fx-rates-pipeline run
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/docs:/app/docs" fx-rates-pipeline report
```

The image is multi-stage and runs as a non-root user (UID 10001). On Linux, if the mounted
folders are owned by your user, add `--user "$(id -u):$(id -g)"`.

## How the scheduled workflow works

`.github/workflows/daily.yml` runs at 01:30 UTC every day (and on demand via *Run workflow*):

1. Installs the package and runs `fx-pipeline run`.
2. Commits `data/rates.csv` and `docs/` back to `main` as `github-actions[bot]`, only if something
   changed. Because reports contain no timestamps, unchanged data produces no commit.
3. If any currency moved more than the threshold, `fx-pipeline run` writes `build/alert.md`.
   The workflow opens an Issue labelled `fx-alert` with that body, unless an issue with the same
   title (which includes the date) already exists. Re-runs never create duplicates.
4. Uploads `docs/` and deploys it to GitHub Pages.

`.github/workflows/ci.yml` runs on every push and pull request: Ruff, mypy (strict) and pytest on
Python 3.11, 3.12 and 3.13, plus a Docker build and smoke test.

One-time repository setup after pushing:

- **Settings > Pages > Source: GitHub Actions.**
- **Settings > Actions > General > Workflow permissions: Read and write.**
- Optional: **Settings > Secrets and variables > Actions > Variables**, add
  `FX_ALERT_THRESHOLD_PCT` to change the alert threshold.

## Configuration

All settings have defaults and can be overridden with environment variables. `--data`,
`--docs-dir` and `--threshold` on the CLI override the environment.

| Variable | Default | Meaning |
|---|---|---|
| `FX_SOURCE_URL` | `https://open.er-api.com/v6/latest/USD` | Provider endpoint |
| `FX_CURRENCIES` | `VES,COP,ARS,BRL,MXN,CLP,PEN,EUR` | Comma-separated ISO 4217 codes |
| `FX_ALERT_THRESHOLD_PCT` | `3.0` | Alert when the absolute daily move is above this % |
| `FX_DATA_PATH` | `data/rates.csv` | CSV history |
| `FX_DOCS_DIR` | `docs` | Dashboard and summary output |
| `FX_ALERT_PATH` | `build/alert.md` | Alert body for the workflow |
| `FX_TIMEOUT_S` | `10` | HTTP timeout in seconds |
| `FX_RETRIES` | `3` | Attempts before giving up |

## Metrics

Rates are quoted as units of currency per 1 USD, so a **positive change means the currency
weakened** against the dollar.

- **Daily % change**: `(rate_t / rate_{t-1} - 1) * 100`, between consecutive observations.
- **Rolling volatility (7d / 30d)**: sample standard deviation of the last 7 or 30 daily % changes,
  not annualised. Shown as `n/a` until enough history exists.
- **Biggest movers**: top 3 currencies by absolute latest daily change.

## Design decisions

- **CSV in git instead of a database.** A few hundred rows a year per currency. Git gives
  versioning, diffs and an audit trail for free, and GitHub renders the file as a table.
- **Long format** (`date,base,currency,rate`). Adding a currency never rewrites old rows.
- **Idempotency by natural key** `(date, base, currency)`, with the date taken from the provider.
  The first value stored for a day wins, so re-runs and manual dispatches are safe.
- **Validate at the boundary.** The payload is checked (status, base, timestamp, every requested
  rate is a finite positive number) before anything is written. A bad response fails the job
  instead of polluting history.
- **Retry only what can succeed.** Timeouts, connection errors, 429/5xx and invalid JSON are
  retried with exponential backoff; other 4xx responses and schema errors fail fast.
- **No pandas.** The math is a few lines of `statistics`; one runtime dependency keeps installs
  and the Docker image small.
- **Deterministic reports.** No wall-clock timestamps in the outputs, so the daily commit only
  happens when data actually changed.
- **Inline SVG charts, no CDN.** The dashboard is one self-contained HTML file with a small
  vanilla JS hover layer, a table view for accessibility, and light/dark themes.
- **Alerts are decoupled from GitHub.** Python writes a Markdown file; the workflow decides how to
  deliver it. Swapping Issues for Slack or email is a workflow change, not a code change.
- **Honest data.** `data/` holds only real fetched rates (starting 2026-12-14). Demo history lives
  in `tests/fixtures/` and is labelled synthetic.

## Use it as an agent skill

A lightweight version of this pipeline is packaged as an agent skill in [`agent-skill/`](agent-skill/). It needs no database or scheduler: one standard-library Python script (3.9+) keeps the history in a CSV file and prints a Markdown report, and the `SKILL.md` tells the agent how to run it and how to read the numbers.

- `fetch` appends the day's USD reference rates for the currencies you choose; running it twice on the same day adds nothing.
- `report` shows the rate, daily % change, 7- and 30-day volatility, the biggest movers and a threshold alert.
- A synthetic demo file is included, clearly labelled, so the report can be tried before real data exists.

To install it, copy the folder into your agent's skills directory, for example `~/.claude/skills/latam-fx-tracker/` for Claude Code. It is also listed on [Agensi](https://www.agensi.io/creators/christian-cusato).

## Roadmap

- Backfill real history from a provider with a historical endpoint (e.g. a paid tier or a
  central-bank feed), behind the same `Snapshot` interface.
- Track official vs parallel rates for VES and ARS as separate series.
- Weekly digest issue or Slack/Telegram notifications.
- Configurable base currency and cross rates (e.g. COP per EUR).
- Data quality checks: flag single-day jumps that look like provider errors before alerting.

## License

[MIT](LICENSE) © 2026 Christian Cusato. Exchange rates are provided by
[Exchange Rate API](https://www.exchangerate-api.com) under its own terms.
