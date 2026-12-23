# Options databases

This project collects intraday option-chain data for ten profitable US companies from Yahoo Finance into SQLite databases: four banks (**BAC, JPM, C, WFC**), three oil companies (**XOM, OXY, SLB**), two miners (**FCX, NEM**) and a chip maker (**TXN**). A trading system then forecasts each stock's volatility, compares it with the option prices, and paper-trades the difference, using the methods in Euan Sinclair's *Positional Option Trading*. A local web app shows everything.

| Part | What it does |
|---|---|
| `options_collector.py` | Every weekday while the NYSE is open, saves a snapshot of every option for each company, about every 10 minutes. |
| `strategy_app.py` | A local web page that prices every strategy in the Sinclair digest on the latest data and lists those with positive expected value. |
| `trading_system.py` | Decides, sizes and records paper trades. No broker is connected. |
| `vol_forecast.py` | The volatility forecast that the system and the web app use. |
| `news.py` | Claude Sonnet 5.5 reads the day's headlines and rates the news risk of each bank. |
| `update_history.py` | Adds the missing days to the stock-price history. |

## Files

| File / folder | Purpose |
|---|---|
| `options_collector.py` | The data collector (started by cron, see below). |
| `strategy_app.py` | The strategy-checker web app. |
| `trading_system.py`, `vol_forecast.py`, `news.py`, `update_history.py` | The trading system (see below). |
| `test_strategy_app.py`, `test_trading_system.py` | Tests (plain asserts). |
| `banks_us_tickers.db`, `banks_us_tickers_hourly.db` | Stock-price history of 97 bank tickers, daily and hourly, one table per ticker. The oil companies are in `petroleo_us_tickers.db`, the miners in `mining_us_tickers.db` and TXN in `tech_us_tickers.db`, each with its hourly file. |
| `paper_account.json`, `news_cache.json` | The paper account and today's news ratings. |
| `PLAN.md`, `docs/EXPERIMENTS.md` | Open work, and what was tried and measured. |
| `BAC/`, `JPM/`, … one folder per ticker | The collected data: one SQLite file per expiration and strike. |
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

1. **At most one Yahoo Finance request per bank per minute.** Yahoo may block you if you exceed this. The collector already uses this budget during market hours, so other scripts that call Yahoo must wait for its lock, as `update_history.py` does.
2. **Only one collector at a time.** Always start it through `flock` (see below) so a second copy refuses to start.
3. **Read the databases, don't write to them,** while the collector is running. The web app opens them read-only.

## The data collector

### What it collects and when

- **Snapshot window:** the NYSE regular session, shifted by Yahoo's 15-minute quote delay. Normally that's **09:45–16:15 New York time**, or 09:45–13:15 on early-close days.
  - Weekends and NYSE holidays are skipped automatically.
  - If it starts before 09:45 New York time, it waits.
- **Rate limit:** banks are fetched **at least 60 seconds apart**, so with ten tickers each one gets a new snapshot about every 10 minutes. To add or remove a ticker, change `DEFAULT_TICKERS` in `options_collector.py`, `FILES` in `vol_forecast.py`, `NAMES` in `news.py` and `.gitignore`.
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
| `--tickers BAC JPM` | Collect other tickers (default: the ten above). |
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

## The trading system

```bash
cd /home/david/Documents/options_databases
.venv/bin/python trading_system.py            # one step, during market hours: once a day is enough
.venv/bin/python trading_system.py replay     # the same step on every collected session, with each forecaster (about 30 s)
flock .collector.lock .venv/bin/python update_history.py    # about once a week, after the market closes
```

It trades **on paper only**, with 1,000 imaginary dollars and PPI Global's fee for foreign options (US$2.625 + VAT per contract, each way). The amount, the fee and the limits are constants at the top of `trading_system.py`.

It only opens what PPI Global allows: bought calls, puts, straddles and strangles, and puts sold with the cash to buy the stock. A covered call is allowed too, but it pays the same as the put sold at its strike and costs more, so it is not tried.

**With $1,000 it can only buy options, and nothing shows yet that this pays.** A sold put on these stocks needs $4,700 or more in cash. On the 36 collected sessions, without news, it bought four times and lost all four, ending at $867 (`docs/EXPERIMENTS.md`, sections 5 and 9).

| Step | What it does |
|---|---|
| 1. Settle | Expired trades are settled at the stock's last price of that day. Options in the money count as closed that day, with their costs, because exercise would mean trading 100 shares. **In a real account you would have to close them yourself before the close.** |
| 2. Manage | Closes a trade when closing now is worth more than holding it at today's forecast, or when it has come to span an earnings report. There are no price stops and no "repairs". |
| 3. Edge | Prices every allowed trade that expires in 5–45 sessions, before the next earnings report. It uses the volatility forecast and the real distribution of past moves, sells at the bid, buys at the ask and pays commission. The edge must survive a forecast that is 10% wrong. |
| 4. News | High risk blocks new short-volatility trades and medium risk halves them. Buying volatility needs a catalyst in the news. If the news can't be read, there is no new trade. |
| 5. Size | A tenth of the Kelly size but at least one contract, at most 20% of the account at risk per trade ($200 of $1,000) and 30% in all, one trade per company, and never more cash than the account has. One new trade per week, two from $2,000. The risk is the worst past move or a 30% move, whichever loses more. No new trades when the account is 30% below its highest value. |

### The volatility forecast

`vol_forecast.py` averages three models of daily variance: a fixed-parameter GARCH, a regression on recent variance (HAR), and the Kalman AR(8) filter from the HRV project. Holiday sessions count as quieter. It needs an up-to-date price history: if more than 8 of the last 30 sessions are missing, it gives no forecast and the system doesn't trade. Collected sessions fill gaps, so a weekly update is plenty.

It doesn't forecast direction, because nothing tested could (`docs/EXPERIMENTS.md`).

### News

`news.py` reads up to 40 headlines per bank from Google News, once a day, and asks **Claude Sonnet 5.5 at medium effort** through the `claude` command, so it uses your subscription. To change the model or the effort, edit `MODEL` and `EFFORT` at the top of the file.

### Price history

`update_history.py` waits until the collector has finished, then downloads the missing days of the ten traded tickers, one request per minute (about 20 minutes; `--all` adds the other banks in the file and takes about 3.5 hours). Start `--all` after the close, so that it ends before the collector's 10:00 start: while it runs, the collector can't start. New rows are not adjusted for dividends; the rows up to April 2, 2026 are.

## The strategy checker app

### Start it

```bash
cd /home/david/Documents/options_databases
.venv/bin/python strategy_app.py
```

Open **http://127.0.0.1:8000/** in your browser, and press Ctrl+C in the terminal to stop it. It only accepts connections from your own computer.

### How it decides what's profitable

It uses Sinclair's method (Ch. 7):

1. **Volatility forecast** for each bank and time to expiry, from `vol_forecast.py`. Without an up-to-date price history it falls back to the average of the realized volatility of the collected prices and two Finviz estimates (ATR(14) and the monthly average daily range).
2. **Pricing:** every leg of every strategy is priced with that forecast.
3. **Comparison with what you could trade at:** selling at the bid, buying at the ask.
4. **Expected value (EV):** the difference, in dollars per contract (1 lot = 100 shares). Positive EV means a candidate.
5. **Robust EV:** the worst EV across all the forecasts. If it's still positive (✓), the trade doesn't depend on which forecast you trust.

EV assumes you hold to expiry without hedging, and ignores fees and early exercise.

### The page

| Section | What it shows |
|---|---|
| **Paper account** | The trading system's last decisions, open and closed trades, and the news ratings. |
| **Forecast** | Per bank: the snapshot time, realized volatility (intraday and overnight parts), the Finviz volatilities, the forecast used, earnings and ex-dividend dates. Includes a box to **override the forecast** and the **Fetch Finviz** button. |
| **Candidates** | Strategies allowed at PPI Global with positive EV that don't span an earnings date, sorted by EV. Each row has the legs, net premium, EV, robust EV, max loss and breakeven drift. `THIN` marks legs with open interest under 10 (stale quotes may make the EV look better than it is). |
| **Variance premium** | Per bank and expiry: forward price, at-the-money implied volatility (bid/mid/ask) against the forecast, and skew. A positive premium favours selling options. |
| **Coverage of the digest** | Every edge and strategy in the digest, and whether it can be evaluated with the data we have (e.g. VIX, FOMC and weekend trades can't). |
| **All evaluated rows** | Every strategy priced, including those with negative EV. |

### Forecast override

Type a volatility in % in a bank's box and submit, or put it in the URL, e.g. `http://127.0.0.1:8000/?vol_BAC=24&vol_C=30`. Valid values are 1–300; anything else shows a message and uses the default.

### Finviz data

Click **Fetch Finviz** once a day. It fetches the earnings date and surprise, fundamentals, the ATR and monthly volatility, and dividends, and saves them in `finviz_cache.json`. It makes **at most one request per bank per New York day**, so later clicks the same day do nothing. Without Finviz data the page still works and shows "Finviz data unavailable".

### Caveats

- **Small edges:** a robust EV of a few dollars per contract is less than commissions and slippage.
- **Estimated earnings dates:** if Finviz shows no upcoming report, the next one is estimated as last report + 91 days. Expiries after it are kept out of Candidates.

## Tests

```bash
for t in test_*.py; do .venv/bin/python $t; done     # each prints "ok"
```

The tests run offline (no Yahoo, Finviz, news or Claude requests) but read the option databases read-only.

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
| `no forecast` or `No model forecast` | The price history has gaps. Run `update_history.py` (see Price history). |
| `no snapshot from the last 25 minutes` | The market is closed or the collector isn't running. Only expired trades are settled. |
| App: `Address already in use` | Another copy of the app is running on port 8000; stop it first. |
