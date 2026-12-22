#!/usr/bin/env python3
"""
update_history.py

Adds the missing sessions to the pasted stock-price files (*_us_tickers.db and *_us_tickers_hourly.db)
with yfinance. Rows are only added, never changed. Yahoo limit: one request per minute, and never while the
collector runs, so start it with the collector's lock (flock waits until the collector has finished):

    flock .collector.lock .venv/bin/python update_history.py          # the ten traded tickers, ~20 minutes
    flock .collector.lock .venv/bin/python update_history.py --all    # and the other banks in the file, ~3.5 hours
"""
import argparse
import sqlite3
import time
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

from vol_forecast import NY, TICKERS, _read, price_file

PAUSE = 60  # seconds before every request, the collector's MIN_SECONDS_BETWEEN_TICKERS


def missing_rows(bars, last, close, now):
    """Bars after `last` (the newest stored time, with its stored close) of sessions that have ended, or an error text."""
    bars = bars[bars["Close"].notna()]
    at_seam = bars["Close"].get(last)
    if at_seam is None or abs(at_seam / close - 1) > 0.005:
        return (f"stored close {close:.2f} at {last} but Yahoo now says {at_seam}: probably a split since then, "
                "nothing added (this ticker's whole history has to be downloaded again)")
    done = now.date() if now.hour >= 17 else now.date() - timedelta(days=1)
    return bars[(bars.index > last) & [t.date() <= done for t in bars.index]]


def append(conn, ticker, new):
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{ticker}")')]
    rows = [(str(t), *(float(r[c]) if c != "Volume" else int(r[c]) for c in cols[1:])) for t, r in new.iterrows()]
    with conn:
        conn.executemany(f'INSERT INTO "{ticker}" VALUES ({",".join("?" * len(cols))})', rows)
    return len(rows)


def update(path, interval, ticker):
    """One request: the missing bars of one ticker in one file."""
    conn = sqlite3.connect(path)
    try:
        key = conn.execute(f'PRAGMA table_info("{ticker}")').fetchone()[1]
        t, close = conn.execute(f'SELECT "{key}", Close FROM "{ticker}" WHERE Close > 0 ORDER BY 1 DESC LIMIT 1').fetchone()
        last, now = pd.Timestamp(t).tz_convert(NY), datetime.now(NY)
        # unadjusted: prices adjusted for later dividends would leave a false jump next to the stored rows
        bars = yf.Ticker(ticker).history(start=last.date(), interval=interval, auto_adjust=False)
        new = missing_rows(bars, last, close, now) if len(bars) else "Yahoo returned nothing"
        print(f"{now:%H:%M:%S} {ticker} {interval}:", new if isinstance(new, str) else
              f"{append(conn, ticker, new)} rows added after {last.date()}", flush=True)
    except Exception as e:  # one bad ticker must not stop the others
        print(f"{ticker} {interval}: failed, {e!r}", flush=True)
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="also the banks in the file that are not traded")
    a = ap.parse_args()
    for hourly, interval in (("", "1d"), ("_hourly", "1h")):
        known = [t for t, in _read(price_file("BAC", hourly), "SELECT name FROM sqlite_master WHERE type='table'")]
        for t in TICKERS + ([t for t in known if t not in TICKERS] if a.all else []):
            time.sleep(PAUSE)  # also before the first: the collector may have just used Yahoo
            update(price_file(t, hourly), interval, t)


if __name__ == "__main__":
    main()
