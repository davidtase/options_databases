#!/usr/bin/env python3
"""
options_collector.py

Collects historical option-chain data (calls and puts) for a set of stock
tickers using the `yfinance` library, and stores it in SQLite databases so
that the evolution of each contract's data over time is preserved.

Layout on disk
---------------
For each ticker a directory is created next to the script (or under
--output-dir). Inside that directory there is exactly one SQLite database
file per (expiration date, strike price) combination, e.g.:

    ./BAC/2026-01-16_45.00.db
    ./BAC/2026-01-16_47.50.db
    ./JPM/2026-02-20_250.00.db
    ...

Each such database holds two things:
  - a `meta` table identifying the ticker / expiration / strike it belongs to
  - an `option_observations` table that accumulates one row per collection
    run, for both the CALL and the PUT contract that share that expiration
    date and strike price. Nothing is ever overwritten or deleted; every run
    appends new timestamped rows, so the full history is preserved.

Data-quality rule
------------------
`bid`, `ask` and `impliedVolatility` are mandatory and must be positive. If
any one of them is missing/None/NaN or zero for a given contract at
collection time, that observation is discarded entirely (no row is written
for it). Yahoo reports bid=0 for contracts nobody is bidding on, and then
fills in a meaningless implied volatility, so those rows are not usable.

Deep in-the-money contracts are discarded too: calls whose strike is more
than 20% below the stock price, and puts whose strike is more than 20%
above it. Their quotes are very wide (often below intrinsic value) and
their implied volatilities are meaningless.

Rate limiting
-------------
To reduce the risk of being throttled or blocked by Yahoo Finance, requests
for different tickers are separated by at least MIN_SECONDS_BETWEEN_TICKERS
(60s by default). This is enforced by timing how long each ticker's own
fetch took and sleeping off the remainder before moving to the next ticker.

Market hours
------------
Data is only collected while the NYSE regular session is open, according to
the official NYSE calendar (weekends, holidays and 13:00 early closes are
handled by `pandas_market_calendars`). Yahoo's option quotes lag the market
by ~15 minutes, so the collection window is shifted by that delay: on a
normal day it runs 09:45-16:15 New York time, which captures quotes from
09:30-16:00. The `underlying_price` column is Yahoo's real-time stock price,
so it is ~15 minutes ahead of the option quotes in the same row.

End-of-day backfill
--------------------
After the close, the script fills the `underlying_price_at_quote` column
with the stock price from 15 minutes before `collected_at` - i.e. at the
moment the option quotes in that row were current. It costs one Yahoo
request per ticker per day (1-minute price bars covering the last 5
trading days), so rows missed by an interrupted or --run-once run are
filled by the next normal run.

Continuous operation
---------------------
By default the script does NOT run once and exit: it keeps looping over the
ticker list (BAC -> JPM -> C -> WFC -> BAC -> ...), always respecting the
>=60s gap between any two ticker fetches, until today's collection window
closes, and then runs the end-of-day backfill (same >=60s gap between
requests). If it is started before the window opens, it waits for it. If the
NYSE is closed today (weekend/holiday) or today's window has already
closed, it logs that fact and exits immediately. That makes it safe to
launch from cron every weekday morning.

Usage
-----
    python3 options_collector.py
        # waits for the open if needed, then runs until today's close

    python3 options_collector.py --run-once
        # single pass over all tickers, then exit (only if the market is open)

    python3 options_collector.py --tickers BAC JPM C WFC --output-dir ./data
    python3 options_collector.py -v          # verbose/debug logging

Every pass only *adds* new observations; nothing is ever overwritten, and
new database files are created automatically the first time a new
expiration/strike combination is seen. Stop the loop early at any time with
Ctrl+C (SIGINT) - it shuts down cleanly after the ticker in progress.
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import pandas as pd

try:
    import yfinance as yf
except ImportError:  # pragma: no cover
    sys.exit(
        "The 'yfinance' package is required. Install it with:\n"
        "    pip install yfinance"
    )

try:
    import pandas_market_calendars as mcal
except ImportError:  # pragma: no cover
    sys.exit(
        "The 'pandas_market_calendars' package is required. Install it with:\n"
        "    pip install pandas_market_calendars"
    )


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

DEFAULT_TICKERS = ["BAC", "JPM", "C", "WFC", "XOM", "OXY", "SLB", "FCX", "NEM", "TXN"]

# Minimum time that must elapse between starting the fetch for one ticker
# and starting the fetch for the next one (also enforced across the wrap
# from the last ticker of one lap back to the first ticker of the next).
MIN_SECONDS_BETWEEN_TICKERS = 60

MARKET_TIMEZONE = ZoneInfo("America/New_York")
NYSE_CALENDAR = mcal.get_calendar("NYSE")

# Yahoo's option quotes are delayed ~15 minutes (the underlying price is
# real time), so the regular session is visible through Yahoo between
# open + delay and close + delay. That's the collection window.
YAHOO_OPTIONS_DELAY = timedelta(minutes=15)

# The end-of-day backfill takes the 1-minute bar containing the moment the
# option quotes were current; a bar further back than this isn't used.
MAX_BAR_GAP = timedelta(minutes=5)

# Yahoo reports an implied volatility of 0.00001 (shown as 0.00%) when it
# has none; treat anything at or below this as missing.
MIN_IMPLIED_VOLATILITY = 1e-4

# Calls with a strike more than this fraction below the stock price, and
# puts with a strike more than this fraction above it, are discarded.
DEEP_ITM_THRESHOLD = 0.20

logger = logging.getLogger("options_collector")


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def utc_now_iso() -> str:
    """Current UTC timestamp as an ISO-8601 string (second precision)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def is_present(value) -> bool:
    """
    True if `value` is a usable value: not None and not NaN/NaT.

    Note: 0 counts as present here (e.g. a volume of zero is legitimate).
    The mandatory bid/ask/impliedVolatility fields use is_positive instead.
    """
    if value is None:
        return False
    try:
        result = pd.isna(value)
    except (TypeError, ValueError):
        return True
    # pd.isna can return an array for array-likes; we only ever pass scalars.
    return not bool(result)


def is_positive(value, minimum: float = 0.0) -> bool:
    """True if `value` is present and strictly greater than `minimum`."""
    return is_present(value) and float(value) > minimum


def is_deep_itm(option_type: str, strike: float, underlying_price) -> bool:
    """True if the contract is in the money by more than DEEP_ITM_THRESHOLD."""
    if not is_positive(underlying_price):
        return False
    if option_type == "CALL":
        return strike < (1 - DEEP_ITM_THRESHOLD) * float(underlying_price)
    return strike > (1 + DEEP_ITM_THRESHOLD) * float(underlying_price)


def field(row: pd.Series, key: str, cast=None):
    """Fetch row[key], returning None if missing, else optionally cast it."""
    value = row.get(key)
    if not is_present(value):
        return None
    return cast(value) if cast is not None else value


def format_strike(strike: float) -> str:
    """Stable, filesystem-friendly representation of a strike price."""
    return f"{float(strike):.2f}"


def db_path_for(base_dir: Path, ticker: str, expiration: str, strike: float) -> Path:
    """Path to the SQLite file for one (ticker, expiration, strike) combo."""
    ticker_dir = base_dir / ticker
    ticker_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{expiration}_{format_strike(strike)}.db"
    return ticker_dir / filename


def collection_window(day: date) -> Optional[tuple[datetime, datetime]]:
    """
    (start, stop) of the collection window on `day`, as New York datetimes:
    the NYSE regular session shifted by YAHOO_OPTIONS_DELAY. Returns None
    if the NYSE is closed all day (weekend or holiday).
    """
    schedule = NYSE_CALENDAR.schedule(start_date=day, end_date=day)
    if schedule.empty:
        return None
    session = schedule.iloc[0]
    start = session["market_open"].to_pydatetime().astimezone(MARKET_TIMEZONE)
    stop = session["market_close"].to_pydatetime().astimezone(MARKET_TIMEZONE)
    return start + YAHOO_OPTIONS_DELAY, stop + YAHOO_OPTIONS_DELAY


# --------------------------------------------------------------------------
# Database layer
# --------------------------------------------------------------------------

def ensure_quote_price_column(conn: sqlite3.Connection) -> None:
    """Add underlying_price_at_quote to databases created before it existed."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(option_observations)")}
    if "underlying_price_at_quote" not in columns:
        conn.execute("ALTER TABLE option_observations ADD COLUMN underlying_price_at_quote REAL")


class OptionStore:
    """
    Manages SQLite connections for one collection run.

    A single (expiration, strike) database is shared by both the CALL and
    PUT contract, so connections are cached and reused for that pair rather
    than being reopened for every row.
    """

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self._connections: dict[Path, sqlite3.Connection] = {}
        self._initialized: set[Path] = set()

    def _get_connection(self, db_file: Path) -> sqlite3.Connection:
        conn = self._connections.get(db_file)
        if conn is None:
            conn = sqlite3.connect(db_file)
            conn.execute("PRAGMA journal_mode=WAL;")
            self._connections[db_file] = conn
        return conn

    @staticmethod
    def _init_schema(conn: sqlite3.Connection, ticker: str, expiration: str, strike: float) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                id               INTEGER PRIMARY KEY CHECK (id = 1),
                ticker           TEXT NOT NULL,
                expiration_date  TEXT NOT NULL,
                strike           REAL NOT NULL,
                created_at       TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS option_observations (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                collected_at        TEXT NOT NULL,
                option_type         TEXT NOT NULL CHECK (option_type IN ('CALL', 'PUT')),
                contract_symbol     TEXT,
                last_trade_date     TEXT,
                last_price          REAL,
                bid                 REAL NOT NULL,
                ask                 REAL NOT NULL,
                change              REAL,
                percent_change      REAL,
                volume              INTEGER,
                open_interest       INTEGER,
                implied_volatility  REAL NOT NULL,
                in_the_money        INTEGER,
                contract_size       TEXT,
                currency            TEXT,
                underlying_price    REAL,
                underlying_price_at_quote REAL
            )
            """
        )
        ensure_quote_price_column(conn)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_obs_collected_at "
            "ON option_observations (collected_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_obs_option_type "
            "ON option_observations (option_type)"
        )
        conn.execute(
            "INSERT OR IGNORE INTO meta (id, ticker, expiration_date, strike, created_at) "
            "VALUES (1, ?, ?, ?, ?)",
            (ticker, expiration, float(strike), utc_now_iso()),
        )
        conn.commit()

    @staticmethod
    def _insert_observation(
        conn: sqlite3.Connection,
        option_type: str,
        row: pd.Series,
        collected_at: str,
        underlying_price: Optional[float],
    ) -> None:
        last_trade_date = row.get("lastTradeDate")
        last_trade_date_str = (
            last_trade_date.isoformat()
            if is_present(last_trade_date) and hasattr(last_trade_date, "isoformat")
            else field(row, "lastTradeDate")
        )

        conn.execute(
            """
            INSERT INTO option_observations (
                collected_at, option_type, contract_symbol, last_trade_date,
                last_price, bid, ask, change, percent_change, volume,
                open_interest, implied_volatility, in_the_money,
                contract_size, currency, underlying_price
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                collected_at,
                option_type,
                field(row, "contractSymbol"),
                last_trade_date_str,
                field(row, "lastPrice", float),
                float(row["bid"]),
                float(row["ask"]),
                field(row, "change", float),
                field(row, "percentChange", float),
                field(row, "volume", int),
                field(row, "openInterest", int),
                float(row["impliedVolatility"]),
                field(row, "inTheMoney", lambda v: int(bool(v))),
                field(row, "contractSize"),
                field(row, "currency"),
                float(underlying_price) if is_present(underlying_price) else None,
            ),
        )

    def store(
        self,
        ticker: str,
        expiration: str,
        option_type: str,
        row: pd.Series,
        collected_at: str,
        underlying_price: Optional[float],
    ) -> bool:
        """
        Validate and store one option row. Returns True if a row was
        written, False if the observation was discarded as invalid/incomplete.
        """
        strike = row.get("strike")
        bid = row.get("bid")
        ask = row.get("ask")
        iv = row.get("impliedVolatility")

        if not is_present(strike):
            logger.debug("%s %s: row missing strike price; skipping.", ticker, expiration)
            return False

        if not (is_positive(bid) and is_positive(ask) and is_positive(iv, MIN_IMPLIED_VOLATILITY)):
            logger.debug(
                "%s %s strike=%s %s: missing or zero bid/ask/impliedVolatility; discarding observation.",
                ticker, expiration, strike, option_type,
            )
            return False

        if is_deep_itm(option_type, float(strike), underlying_price):
            logger.debug(
                "%s %s strike=%s %s: deep in the money (underlying %s); discarding observation.",
                ticker, expiration, strike, option_type, underlying_price,
            )
            return False

        db_file = db_path_for(self.base_dir, ticker, expiration, strike)
        conn = self._get_connection(db_file)
        if db_file not in self._initialized:
            self._init_schema(conn, ticker, expiration, strike)
            self._initialized.add(db_file)

        self._insert_observation(conn, option_type, row, collected_at, underlying_price)
        return True

    def close(self) -> None:
        for conn in self._connections.values():
            try:
                conn.commit()
                conn.close()
            except sqlite3.Error:
                logger.exception("Error closing a database connection.")
        self._connections.clear()


# --------------------------------------------------------------------------
# Collection logic
# --------------------------------------------------------------------------

def store_dataframe(
    store: OptionStore,
    ticker: str,
    expiration: str,
    df: Optional[pd.DataFrame],
    option_type: str,
    collected_at: str,
    underlying_price: Optional[float],
) -> tuple[int, int]:
    """Store every valid row of a calls/puts DataFrame. Returns (stored, skipped)."""
    stored = skipped = 0
    if df is None or df.empty:
        return stored, skipped

    for _, row in df.iterrows():
        if store.store(ticker, expiration, option_type, row, collected_at, underlying_price):
            stored += 1
        else:
            skipped += 1

    return stored, skipped


def process_ticker(ticker: str, base_dir: Path, stop_at: Optional[datetime] = None) -> None:
    """
    Fetch and store the full option chain (all expirations) for one ticker.
    Stops early, between expirations, once `stop_at` is reached.
    """
    # Requirement 1: always ensure the ticker's directory exists, even if no
    # usable option data ends up being collected on this run.
    ticker_dir = base_dir / ticker
    ticker_dir.mkdir(parents=True, exist_ok=True)

    logger.info("[%s] Fetching available option expiration dates...", ticker)
    ticker_obj = yf.Ticker(ticker)

    try:
        expirations = ticker_obj.options
    except Exception:
        logger.exception("[%s] Failed to fetch expiration dates; skipping ticker.", ticker)
        return

    if not expirations:
        logger.warning("[%s] No option expiration dates available.", ticker)
        return

    logger.info("[%s] %d expiration date(s) found: %s", ticker, len(expirations), ", ".join(expirations))

    collected_at = utc_now_iso()
    store = OptionStore(base_dir)
    total_stored = total_skipped = 0

    try:
        for expiration in expirations:
            if stop_at is not None and datetime.now(stop_at.tzinfo) >= stop_at:
                logger.info("[%s] Collection window closed; skipping remaining expirations.", ticker)
                break

            try:
                chain = ticker_obj.option_chain(expiration)
            except Exception:
                logger.exception("[%s] Failed to fetch option chain for %s; skipping.", ticker, expiration)
                continue

            underlying_price = None
            if chain.underlying:
                underlying_price = chain.underlying.get("regularMarketPrice")

            for df, option_type in ((chain.calls, "CALL"), (chain.puts, "PUT")):
                stored, skipped = store_dataframe(
                    store, ticker, expiration, df, option_type, collected_at, underlying_price
                )
                total_stored += stored
                total_skipped += skipped

            # Each database belongs to a single expiration, so close them now
            # instead of holding hundreds of files open for the whole ticker
            # (cron's default limit is 1024 open files, ~3 per WAL database).
            store.close()
            logger.debug("[%s] %s: processed expiration.", ticker, expiration)
    finally:
        store.close()

    logger.info(
        "[%s] Done. %d observation(s) stored, %d discarded (missing/zero bid/ask/IV or deep in-the-money).",
        ticker, total_stored, total_skipped,
    )


def _sleep_respecting_cutoff(seconds: float, stop_at: Optional[datetime]) -> None:
    """
    Sleep for `seconds`, but wake up early (without raising) if `stop_at`
    is reached first - so we never wait around past the cutoff just to
    start a ticker we're about to refuse to process anyway.
    """
    if seconds <= 0:
        return
    if stop_at is None:
        time.sleep(seconds)
        return

    deadline = time.monotonic() + seconds
    while True:
        now_tz = datetime.now(stop_at.tzinfo)
        if now_tz >= stop_at:
            return
        remaining = min(deadline - time.monotonic(), (stop_at - now_tz).total_seconds())
        if remaining <= 0:
            return
        time.sleep(min(remaining, 5))  # wake up periodically to re-check the cutoff


def run_collection(tickers: list[str], base_dir: Path, stop_at: Optional[datetime] = None) -> None:
    """Run exactly one pass over every ticker (used by --run-once)."""
    base_dir.mkdir(parents=True, exist_ok=True)

    for index, ticker in enumerate(tickers):
        if stop_at is not None and datetime.now(stop_at.tzinfo) >= stop_at:
            logger.info("Stop time reached before processing %s; stopping.", ticker)
            return

        start = time.monotonic()
        try:
            process_ticker(ticker, base_dir, stop_at)
        except Exception:
            logger.exception("[%s] Unexpected error while processing ticker.", ticker)

        is_last = index == len(tickers) - 1
        if not is_last:
            elapsed = time.monotonic() - start
            remaining = MIN_SECONDS_BETWEEN_TICKERS - elapsed
            if remaining > 0:
                logger.info(
                    "Waiting %.1fs before moving to the next ticker (rate-limit protection).",
                    remaining,
                )
                _sleep_respecting_cutoff(remaining, stop_at)


def run_until_stop_time(tickers: list[str], base_dir: Path, stop_at: datetime) -> None:
    """
    Continuously cycle through `tickers` (BAC -> JPM -> C -> WFC -> BAC -> ...),
    always respecting the >=60s gap between any two consecutive ticker
    fetches - including the wrap-around from the last ticker of one lap to
    the first ticker of the next - until `stop_at` (a tz-aware datetime) is
    reached.
    """
    base_dir.mkdir(parents=True, exist_ok=True)
    tz = stop_at.tzinfo
    lap = 0
    index = 0
    n = len(tickers)

    while True:
        now = datetime.now(tz)
        if now >= stop_at:
            logger.info(
                "Reached stop time (%s %s); shutting down.",
                stop_at.strftime("%Y-%m-%d %H:%M"), tz,
            )
            return

        ticker = tickers[index % n]
        if index % n == 0:
            lap += 1
            logger.info("Starting lap %d over all tickers.", lap)

        start = time.monotonic()
        try:
            process_ticker(ticker, base_dir, stop_at)
        except Exception:
            logger.exception("[%s] Unexpected error while processing ticker.", ticker)

        index += 1

        # Re-check right after the fetch: if we're already at/past the
        # cutoff, stop now instead of sleeping 60s for nothing.
        now = datetime.now(tz)
        if now >= stop_at:
            logger.info(
                "Reached stop time (%s %s); shutting down.",
                stop_at.strftime("%Y-%m-%d %H:%M"), tz,
            )
            return

        elapsed = time.monotonic() - start
        remaining = MIN_SECONDS_BETWEEN_TICKERS - elapsed
        if remaining > 0:
            logger.info(
                "Waiting %.1fs before the next ticker (rate-limit protection).",
                remaining,
            )
            _sleep_respecting_cutoff(remaining, stop_at)


# --------------------------------------------------------------------------
# End-of-day backfill
# --------------------------------------------------------------------------

def fetch_minute_opens(ticker: str) -> pd.Series:
    """Opening price of every regular-session minute over the last 5 trading days, UTC-indexed."""
    bars = yf.Ticker(ticker).history(period="5d", interval="1m")
    if bars.empty:
        return pd.Series(dtype=float)
    opens = bars["Open"].dropna()
    opens.index = opens.index.tz_convert("UTC")
    return opens


def price_at(opens: pd.Series, when: pd.Timestamp) -> Optional[float]:
    """Opening price of the minute bar containing `when`, or None if no bar is close enough."""
    pos = opens.index.searchsorted(when, side="right") - 1
    if pos < 0 or when - opens.index[pos] > MAX_BAR_GAP:
        return None
    return float(opens.iloc[pos])


def backfill_ticker(ticker: str, base_dir: Path) -> None:
    """
    Fill underlying_price_at_quote for one ticker's rows with the stock
    price YAHOO_OPTIONS_DELAY before collected_at. One Yahoo request.
    """
    try:
        opens = fetch_minute_opens(ticker)
    except Exception:
        logger.exception("[%s] Failed to fetch minute prices; skipping backfill.", ticker)
        return

    if opens.empty:
        logger.warning("[%s] No minute prices returned; skipping backfill.", ticker)
        return

    # Rows collected on a given day can only be in databases whose
    # expiration date (the start of the file name) is on or after that day.
    first_day = opens.index[0].tz_convert(MARKET_TIMEZONE).date().isoformat()
    prices: dict[str, Optional[float]] = {}
    total_rows = total_files = 0

    for db_file in sorted((base_dir / ticker).glob("*.db")):
        if db_file.name[:10] < first_day:
            continue

        conn = sqlite3.connect(db_file)
        try:
            ensure_quote_price_column(conn)
            pending = conn.execute(
                "SELECT DISTINCT collected_at FROM option_observations "
                "WHERE underlying_price_at_quote IS NULL"
            ).fetchall()

            updates = []
            for (collected_at,) in pending:
                if collected_at not in prices:
                    prices[collected_at] = price_at(opens, pd.Timestamp(collected_at) - YAHOO_OPTIONS_DELAY)
                if prices[collected_at] is not None:
                    updates.append((prices[collected_at], collected_at))

            if updates:
                cursor = conn.executemany(
                    "UPDATE option_observations SET underlying_price_at_quote = ? "
                    "WHERE collected_at = ? AND underlying_price_at_quote IS NULL",
                    updates,
                )
                total_rows += cursor.rowcount
                total_files += 1
            conn.commit()
        finally:
            conn.close()

    logger.info(
        "[%s] Backfill done. underlying_price_at_quote filled for %d row(s) in %d file(s).",
        ticker, total_rows, total_files,
    )


def run_backfill(tickers: list[str], base_dir: Path) -> None:
    """
    Backfill every ticker, waiting MIN_SECONDS_BETWEEN_TICKERS before each
    request - including the first, which follows the collection loop's
    last fetch.
    """
    for ticker in tickers:
        logger.info(
            "Waiting %ds before backfilling %s (rate-limit protection).",
            MIN_SECONDS_BETWEEN_TICKERS, ticker,
        )
        time.sleep(MIN_SECONDS_BETWEEN_TICKERS)
        try:
            backfill_ticker(ticker, base_dir)
        except Exception:
            logger.exception("[%s] Unexpected error during backfill.", ticker)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect historical option-chain data via yfinance into "
                    "per (expiration, strike) SQLite databases, one directory per ticker."
    )
    parser.add_argument(
        "--tickers",
        nargs="+",
        default=DEFAULT_TICKERS,
        help=f"Tickers to collect (default: {' '.join(DEFAULT_TICKERS)})",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="Base directory under which per-ticker folders are created (default: current directory)",
    )
    parser.add_argument(
        "--run-once",
        action="store_true",
        help="Do a single pass over all tickers and exit, if the market is "
             "open right now (useful for cron or testing)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable debug-level logging",
    )
    return parser.parse_args(argv)


def main(argv=None) -> None:
    args = parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    base_dir = Path(args.output_dir)

    now = datetime.now(MARKET_TIMEZONE)
    window = collection_window(now.date())

    if window is None:
        logger.warning("The NYSE is closed today (%s); nothing to do.", now.strftime("%A %Y-%m-%d"))
        return

    start_at, stop_at = window

    if now >= stop_at:
        logger.warning(
            "Current time (%s %s) is already past today's collection window "
            "(closed at %s); nothing to do.",
            now.strftime("%Y-%m-%d %H:%M"), MARKET_TIMEZONE, stop_at.strftime("%H:%M"),
        )
        return

    if args.run_once:
        if now < start_at:
            logger.warning(
                "Today's collection window hasn't opened yet (opens at %s %s); nothing to do.",
                start_at.strftime("%H:%M"), MARKET_TIMEZONE,
            )
            return
        logger.info("Starting a single collection pass for: %s", ", ".join(args.tickers))
        run_collection(args.tickers, base_dir, stop_at)
        logger.info("Collection run complete.")
        return

    if now < start_at:
        logger.info(
            "Waiting until %s %s for today's collection window to open "
            "(NYSE open + %d min Yahoo quote delay).",
            start_at.strftime("%H:%M"), MARKET_TIMEZONE,
            YAHOO_OPTIONS_DELAY.total_seconds() // 60,
        )
        try:
            _sleep_respecting_cutoff((start_at - now).total_seconds(), start_at)
        except KeyboardInterrupt:
            logger.info("Interrupted by user (Ctrl+C) before the market opened.")
            return
        now = datetime.now(MARKET_TIMEZONE)

    logger.info(
        "Starting continuous collection for: %s. Will run until %s %s (in ~%.1f min).",
        ", ".join(args.tickers),
        stop_at.strftime("%Y-%m-%d %H:%M"), stop_at.tzinfo,
        (stop_at - now).total_seconds() / 60,
    )

    try:
        run_until_stop_time(args.tickers, base_dir, stop_at)
        logger.info("Collection loop finished; starting the end-of-day backfill.")
        run_backfill(args.tickers, base_dir)
    except KeyboardInterrupt:
        logger.info("Interrupted by user (Ctrl+C); shutting down cleanly.")
        return

    logger.info("All done for today.")


if __name__ == "__main__":
    main()
