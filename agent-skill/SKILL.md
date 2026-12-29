---
name: latam-fx-tracker
description: Tracks USD exchange rates for Latin American currencies (VES, COP, ARS, BRL, MXN, CLP, PEN, plus EUR or any ISO code). It keeps a local CSV history and reports daily % change, 7 and 30 day volatility, the biggest movers and threshold alerts. Use when the user asks about dollar rates in Latin America, wants to track or compare currencies over time, or needs a daily FX summary for invoicing, pricing or treasury work.
---

# LATAM FX tracker

Fetch today's USD rates for Latin American currencies, store them in a CSV the user keeps, and turn the history into a short, honest report. No API key and no account needed.

## Commands

Run from the skill folder (Python 3.9+, standard library only):

```bash
python3 scripts/fx.py fetch  --data fx-rates.csv                 # append today's rates (safe to re-run)
python3 scripts/fx.py report --data fx-rates.csv --threshold 3   # Markdown report, no network
```

Options:

- `--currencies VES,COP,ARS` picks the currencies. Any 3-letter ISO code works (default: VES, COP, ARS, BRL, MXN, CLP, PEN, EUR).
- `--threshold 3` sets the daily move (in %) that counts as an alert.
- `--data path.csv` points to the history file. Use the same file every time so the history grows.

To try the report before there is real history, use the labelled demo file:

```bash
python3 scripts/fx.py report --data assets/synthetic-demo-rates.csv
```

It is **synthetic data**. Say so whenever you show numbers from it.

## Workflow

1. Ask which currencies matter to the user if they did not say, and where to keep the history file. Default to `fx-rates.csv` in their working folder.
2. Run `fetch`. It is idempotent: the row date comes from the provider's update time, so running it twice a day adds nothing the second time.
3. Run `report` and show the table. Then explain in 2 to 4 plain sentences what moved and why it matters for what the user asked (pricing, an invoice, savings, a comparison).
4. If the user wants a value in another base (for example COP per EUR), compute it from the two USD rates (`COP per EUR = COP per USD / EUR per USD`) and say it is a cross rate.
5. For daily tracking, suggest scheduling `fetch` once a day (cron, Task Scheduler or a CI job). The provider updates once per day around 00:00 UTC, so more often adds nothing.

## Reading the numbers

- Rates are units of currency **per 1 USD**. A positive daily change means the currency **weakened** against the dollar.
- Daily change compares the last two stored observations. A missed day just makes the interval longer.
- Volatility is the sample standard deviation of the last 7 or 30 daily changes (not annualised). It shows `n/a` until there is enough history.

## Honesty rules

- These are **reference rates** from Exchange Rate API, not trading quotes. For currencies with several market rates (VES, ARS) they are not necessarily the official central-bank rate or the parallel rate. Say this when the user is making a money decision.
- Never invent historical rates. If the CSV has one day of data, say there is no trend yet.
- Never present the synthetic demo file as real data.
- Keep the attribution line "Rates By Exchange Rate API" in any report you share. The provider's free terms require it.
- Do not give investment or trading advice. Describe what the data shows.

## Network and files

- The only network call is an HTTPS GET to `https://open.er-api.com/v6/latest/USD` during `fetch`. `report` never touches the network.
- If Python cannot verify HTTPS certificates (common with python.org builds on macOS), the script uses `certifi` when it is installed, and otherwise the system `curl` for that same URL.
- The script only reads and writes the CSV file you pass with `--data`.
