# Options databases

This project collects intraday option-chain data for four US banks (**BAC, JPM, C, WFC**) from Yahoo Finance into SQLite databases. A local web app then checks the collected data for profitable option strategies, using the methods in Euan Sinclair's *Positional Option Trading*.

| Part | What it does |
|---|---|
| `options_collector.py` | Every weekday while the NYSE is open, saves a snapshot of every option for each bank, about every 4 minutes. |
| `strategy_app.py` | A local web page that prices every strategy in the Sinclair digest on the latest data and lists those with positive expected value. |
| `test_strategy_app.py` | Self-checks for the web app. |

## Files

| File / folder | Purpose |
|---|---|
| `options_collector.py` | The data collector (started by cron, see below). |
| `strategy_app.py` | The strategy-checker web app. |
| `test_strategy_app.py` | Tests for the web app (plain asserts). |
| `BAC/`, `JPM/`, `C/`, `WFC/` | The collected data: one SQLite file per expiration and strike. |
| `collector.log` | The collector's log (progress and errors). |
| `.collector.lock` | Lock file that stops two collectors running at once. Don't delete it while the collector runs. |
| `finviz_cache.json` | Cached Finviz data for the web app (refreshed at most once a day). |
| `requirements.txt` | Python dependencies. |
| `sinclair-positional-option-trading-digest.md` | Summary of Sinclair's book; the source of the strategies the app checks. |
| `AGENTS.md` | Coding rules for anyone (human or AI agent) changing the code. |
| `.claude/agents/` | Claude Code agents for changing the project: `planner`, `executioner`, `tester`. |
| `prueba.ipynb` | Example notebook that reads one database. Set `path_db` to an existing file first. |
| `.gitignore` | Keeps the data, logs, caches and `.venv/` out of git. The databases are **not** versioned, so back them up separately. |

Folders starting with a dot are hidden: press **Ctrl+H** in the Files app or use `ls -a`.

## Setup

Python 3.12 with a virtual environment in `.venv/`:

```bash
cd /home/david/Documents/options_databases
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Always run the scripts with `.venv/bin/python`.

## Rules that protect the data

1. **At most one Yahoo Finance request per bank per minute.** Yahoo may block you if you exceed this. The collector already uses this budget during market hours, so don't run other scripts that call Yahoo while it's running.
2. **Only one collector at a time.** Always start it through `flock` (see below) so a second copy refuses to start.
3. **Read the databases, don't write to them,** while the collector is running. The web app opens them read-only.

## The data collector

### What it collects and when

- **Snapshot window:** the NYSE regular session, shifted by Yahoo's 15-minute quote delay. Normally that's **09:45–16:15 New York time**, or 09:45–13:15 on early-close days.
  - Weekends and NYSE holidays are skipped automatically.
  - If it starts before 09:45 New York time, it waits.
- **Rate limit:** banks are fetched **at least 60 seconds apart**, so each bank gets a new snapshot about every 4 minutes.
- **Discarded rows:**
  - quotes with a **zero or missing bid, ask or implied volatility**;
  - **deep in-the-money** contracts: calls with a strike more than 20% below the stock price, and puts with a strike more than 20% above it.
- **End-of-day backfill:** after the close it fills `underlying_price_at_quote` with the stock price at the moment the option quotes were current (15 minutes before collection). This costs one extra request per bank, still 60 seconds apart.

### Automatic start (cron)

The collector starts by itself **Monday to Friday at 10:00 local time** (Buenos Aires). This is the crontab entry (`crontab -l`):

```
0 10 * * 1-5 cd /home/david/Documents/options_databases && /usr/bin/flock -n .collector.lock .venv/bin/python options_collector.py >> collector.log 2>&1
```

- 10:00 local time is before 09:45 New York time all year round (10:45 local during US daylight saving time, 11:45 otherwise), so the script just waits for the window.
- **The computer must be on and awake at 10:00.** Cron doesn't catch up on missed starts. If it was off, start the collector by hand (below).

### Manual start

Use the same `flock` command as cron, so it can't run alongside another copy:

```bash
cd /home/david/Documents/options_databases
nohup /usr/bin/flock -n .collector.lock .venv/bin/python options_collector.py >> collector.log 2>&1 &
```

If it's a weekend, a holiday, or after 16:15 New York time, it logs why and exits.

Options:

| Option | Meaning |
|---|---|
| `--run-once` | One pass over all banks, then exit (only if the market is open). |
| `--tickers BAC JPM` | Collect other tickers (default: `BAC JPM C WFC`). |
| `--output-dir DIR` | Where the bank folders go (default: the current folder). |
| `-v` | Debug logging. |

### Is it running?

```bash
pgrep -af "options_collector.py"      # running processes
tail -f collector.log                 # live progress (Ctrl+C stops watching, not the collector)
```

A healthy log looks like this:
```
[INFO] [BAC] Done. 584 observation(s) stored, 308 discarded (missing/zero bid/ask/IV or deep in-the-money).
[INFO] Waiting 53.1s before the next ticker (rate-limit protection).
```

### Stopping it safely

Send Ctrl+C (SIGINT) to the **Python process itself**, not to the `flock` wrapper. It finishes saving the current bank and exits:

```bash
kill -INT $(pgrep -f "^.venv/bin/python options_collector.py")
```

Wait **at least 60 seconds** before starting it again, to respect the Yahoo limit.

## The data

### Layout

```
BAC/2026-11-20_50.00.db     # bank / <expiration date>_<strike>.db
JPM/2026-12-18_345.00.db
...
```

Each file holds both the call and the put for that expiration and strike, with one row per contract per snapshot. Rows are only ever added, never changed.

### Tables

`meta`: one row identifying the file (`ticker`, `expiration_date`, `strike`, `created_at`).

`option_observations`:

| Column | Meaning |
|---|---|
| `collected_at` | Collection time, UTC ISO. Every row of one bank snapshot shares it. |
| `option_type` | `CALL` or `PUT`. |
| `contract_symbol`, `last_trade_date`, `last_price`, `change`, `percent_change` | As reported by Yahoo. |
| `bid`, `ask` | Quotes (always > 0). |
| `implied_volatility` | Yahoo's IV, as a decimal (0.25 = 25%). |
| `volume`, `open_interest` | Contracts traded today and contracts open. |
| `in_the_money`, `contract_size`, `currency` | As reported by Yahoo. |
| `underlying_price` | Stock price **at collection time** (real time). |
| `underlying_price_at_quote` | Stock price **15 minutes earlier**, matching the option quotes. Filled after the close; empty for today's rows until then. |

Yahoo's option quotes are **about 15 minutes delayed**: a row's bid/ask/IV describe the market around `collected_at − 15 min`. When comparing an option with the stock price, use `underlying_price_at_quote`.

### Reading the data

```python
import sqlite3, pandas as pd
with sqlite3.connect("file:BAC/2026-11-20_50.00.db?mode=ro", uri=True) as conn:   # read-only
    df = pd.read_sql_query("SELECT * FROM option_observations ORDER BY collected_at", conn)
```

## The strategy checker app

### Start it

```bash
cd /home/david/Documents/options_databases
.venv/bin/python strategy_app.py
```

Open **http://127.0.0.1:8000/** in your browser, and press Ctrl+C in the terminal to stop it. It only accepts connections from your own computer.

### How it decides what's profitable

It uses Sinclair's method (Ch. 7):

1. **Volatility forecast** for each bank. By default it's the average of:
   - the realized volatility of the collected stock prices;
   - two Finviz estimates (ATR(14) and the monthly average daily range).
2. **Pricing:** every leg of every strategy is priced with that forecast.
3. **Comparison with what you could trade at:** selling at the bid, buying at the ask.
4. **Expected value (EV):** the difference, in dollars per contract (1 lot = 100 shares). Positive EV means a candidate.
5. **Robust EV:** the worst EV across all the forecasts. If it's still positive (✓), the trade doesn't depend on which forecast you trust.

EV assumes you hold to expiry without hedging, and ignores fees and early exercise.

### The page

| Section | What it shows |
|---|---|
| **Forecast** | Per bank: the snapshot time, realized volatility (intraday and overnight parts), the Finviz volatilities, the forecast used, earnings and ex-dividend dates. Includes a box to **override the forecast** and the **Fetch Finviz** button. |
| **Candidates** | Strategies with positive EV that don't span an earnings date, sorted by EV. Each row has the legs, net premium, EV, robust EV, max loss and breakeven drift. `THIN` marks legs with open interest under 10 (stale quotes may make the EV look better than it is). |
| **Variance premium** | Per bank and expiry: forward price, at-the-money implied volatility (bid/mid/ask) against the forecast, and skew. A positive premium favours selling options. |
| **Coverage of the digest** | Every edge and strategy in the digest, and whether it can be evaluated with the data we have (e.g. VIX, FOMC and weekend trades can't). |
| **All evaluated rows** | Every strategy priced, including those with negative EV. |

### Forecast override

Type a volatility in % in a bank's box and submit, or put it in the URL, e.g. `http://127.0.0.1:8000/?vol_BAC=24&vol_C=30`. Valid values are 1–300; anything else shows a message and uses the default.

### Finviz data

Click **Fetch Finviz** once a day. It fetches the earnings date and surprise, fundamentals, the ATR and monthly volatility, and dividends, and saves them in `finviz_cache.json`. It makes **at most one request per bank per New York day**, so later clicks the same day do nothing. Without Finviz data the page still works and shows "Finviz data unavailable".

### Caveats

- **Short history:** realized volatility is noisy until there are about 20 days of data. Use the override when you have a better view.
- **Small edges:** a robust EV of a few dollars per contract is less than commissions and slippage.
- **Estimated earnings dates:** if Finviz shows no upcoming report, the next one is estimated as last report + 91 days. Expiries after it are kept out of Candidates.

## Tests

```bash
.venv/bin/python test_strategy_app.py     # prints "ok"
```

The tests run offline (no Yahoo or Finviz requests) but read the `BAC/` databases read-only.

## Changing the code with Claude Code agents

`.claude/agents/` defines three agents that follow `AGENTS.md` and the rules above:

| Agent | Role |
|---|---|
| `planner` | Read-only. Designs the change and a test plan. |
| `executioner` | Implements the plan and fixes the bugs the tester reports. |
| `tester` | Writes and runs tests, recomputes numbers independently, and reports bugs. |

In Claude Code, ask for example: *"Use the planner, executioner and tester agents to add …"*. `/agents` lists them.

## Troubleshooting

| Symptom (in `collector.log` or the app) | Meaning / fix |
|---|---|
| `The NYSE is closed today ... nothing to do` | Weekend or NYSE holiday. Normal. |
| `already past today's collection window` | It started after 16:15 New York time (13:15 on early-close days). It runs the next trading day. |
| `Failed to fetch expiration dates` with `curl: (16)` | A short connection reset by Yahoo (about every 77 minutes). One snapshot of one bank is skipped; nothing to do. |
| `unable to open database file` | Too many open files. This was fixed by closing each expiration's files after writing. If it comes back, check `ulimit -n` (cron uses 1024). |
| Nothing collected today | Was the computer on at 10:00? Check `pgrep -af options_collector.py` and the end of `collector.log`. Start it by hand if needed. |
| Some `underlying_price_at_quote` values empty | Today's rows are filled after the close. Older gaps happen when Yahoo's minute prices are missing; the next run's backfill retries the last 5 trading days. |
| App: `Finviz data unavailable` | Click **Fetch Finviz**. If Finviz blocks the request or changes its page layout, the app still works without it. |
| App: `Address already in use` | Another copy of the app is running on port 8000; stop it first. |
