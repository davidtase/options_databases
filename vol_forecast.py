#!/usr/bin/env python3
"""
vol_forecast.py

Volatility forecast for the next 5, 10 and 21 sessions, from daily prices. It averages three forecasters
(Sinclair Ch. 3: averages beat single models):

  garch   GARCH with fixed parameters, as the book advises
  har     regression on the variance of the last 1, 5, 22 and 1000 sessions, fitted on 97 bank tickers up to 2012
  kalman  the Kalman AR(8) filter of the HRV project, on log daily variance instead of beat-to-beat intervals;
          several sessions ahead it runs in closed loop, as the pacemaker does

Each one is rescaled online by its own past errors, and knows that the sessions around Christmas and after
Thanksgiving are quiet. Price direction is not forecast: the same filter has no
skill on returns (docs/EXPERIMENTS.md, which also says why the HRV network was left out).

    .venv/bin/python vol_forecast.py                    # today's forecast per bank
    .venv/bin/python vol_forecast.py --evaluate val     # 2013-2019, for choosing models
    .venv/bin/python vol_forecast.py --evaluate test    # 2020 on: read docs/EXPERIMENTS.md first
"""

import argparse
import bisect
import functools
import glob
import math
import os
import sqlite3
import statistics
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal

DIR = os.path.dirname(os.path.abspath(__file__))
# traded ticker: the pasted price file that holds its history. The collector has its own list (DEFAULT_TICKERS)
FILES = {"BAC": "banks", "JPM": "banks", "C": "banks", "WFC": "banks", "XOM": "petroleo", "OXY": "petroleo", "SLB": "petroleo",
         "FCX": "mining", "NEM": "mining", "TXN": "tech"}
TICKERS = list(FILES)
NY = ZoneInfo("America/New_York")
H = (5, 10, 21)       # forecast horizons in sessions
MODELS = ("garch", "har", "kalman", "model")  # "model" is their average, the one the system trades on
WINDOW, ORDER = 30, 8  # as the HRV engine
HAR = {5: (0.073, 0.201, 0.569, 0.088, -0.673), 10: (0.037, 0.165, 0.615, 0.106, -0.678), 21: (0.019, 0.132, 0.631, 0.117, -0.821)}
CALIB = 1000          # sessions of past errors behind the online rescaling
FLOOR = 1e-6          # daily variance floor (1.6% annual vol): a day without range has no log
MAX_MISSING = 8       # sessions allowed to be missing from the last 30 before a forecast is refused
MIN_SNAPSHOTS = 20    # a collected session with fewer gives no usable intraday variance


# --------------------------------------------------------------------------
# Daily variance: pasted history + collected sessions
# --------------------------------------------------------------------------

def _read(path, sql, args=()):
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def price_file(ticker, hourly=""):
    return os.path.join(DIR, f"{FILES.get(ticker, 'banks')}_us_tickers{hourly}.db")


def history(ticker, start="1995-01-01"):
    """DataFrame(var, close) per session from daily OHLC: overnight return^2 + Garman-Klass intraday variance."""
    rows = _read(price_file(ticker), f'SELECT substr(Date, 1, 10), Open, High, Low, Close FROM "{ticker}" WHERE Date >= ? ORDER BY Date', (start,))
    d = pd.DataFrame(rows, columns=["day", "o", "h", "l", "c"]).drop_duplicates("day", keep="last").set_index("day")
    d.index = pd.to_datetime(d.index).date
    x = np.log(d.where(d > 0))
    var = (x.o - x.c.shift()) ** 2 + 0.5 * (x.h - x.l) ** 2 - (2 * math.log(2) - 1) * (x.c - x.o) ** 2
    return pd.DataFrame({"var": var.clip(lower=FLOOR), "close": d.c})


def collected_prices(bank, start, until):
    """[(New York time, stock price)] of the collector's snapshots in [start, until], median over the option files."""
    series, lo, hi = {}, *(t.astimezone(timezone.utc).isoformat(timespec="seconds") for t in (start, until))
    for p in glob.glob(os.path.join(DIR, bank, "*.db")):
        if os.path.basename(p)[:10] < str(start.date()):
            continue  # expired before the period
        try:
            for ts, px in _read(p, "SELECT collected_at, AVG(underlying_price) FROM option_observations WHERE collected_at "
                                   "BETWEEN ? AND ? AND underlying_price > 0 GROUP BY collected_at", (lo, hi)):
                series.setdefault(ts, []).append(px)
        except sqlite3.Error:
            continue  # an empty or half-created file; the other files hold the same prices
    return [(datetime.fromisoformat(ts).astimezone(NY), statistics.median(px)) for ts, px in sorted(series.items())]


@functools.cache
def _calendar():
    return [d.date() for d in mcal.get_calendar("NYSE").schedule(start_date="2026-01-01", end_date=date.today() + timedelta(days=1200)).index]


def sessions(start, end):
    return [d for d in _calendar() if start <= d <= end]


def add_sessions(hist, prices):
    """Append sessions built from collected (time, price) points to a history() frame; the last one may be unfinished."""
    days = {}
    for t, p in prices:
        if dtime(9, 45) <= t.time() and t.date() > hist.index[-1]:
            days.setdefault(t.date(), []).append((t, p))
    if not days:
        return hist
    cal, last = sessions(hist.index[-1], max(days)), hist.index[-1]
    close, rows = hist.close.iloc[-1], {}
    for d, pts in sorted(days.items()):
        if len(pts) < MIN_SNAPSHOTS:
            continue  # its move ends up in the next session's gap
        intraday = sum(math.log(b / a) ** 2 for (_, a), (_, b) in zip(pts, pts[1:]))
        minutes = (min(pts[-1][0].time(), dtime(16)).hour * 60 + min(pts[-1][0].time(), dtime(16)).minute) - 585
        if d == max(days) and minutes < 375:
            intraday *= 375 / max(minutes, 1)  # session in progress: scaled to a full day
        gap = cal.index(d) - cal.index(last) if last in cal else 99
        # shortcut: after more than 5 missing sessions the gap return says nothing about one night, so that day is skipped
        if gap <= 5:
            rows[d] = max(math.log(pts[0][1] / close) ** 2 / gap + intraday, FLOOR), pts[-1][1]
        close, last = pts[-1][1], d
    return pd.concat([hist, pd.DataFrame.from_dict(rows, "index", columns=["var", "close"])]) if rows else hist


def weight(d):
    """Variance of a holiday-season session relative to a normal one (the four banks, 1997-2019)."""
    if d.month == 12 and d.day >= 24:
        return 0.35 if d.day == 24 else 0.55
    return 0.55 if d.month == 11 and d.weekday() == 4 and 23 <= d.day <= 29 else 1.0


def recent_enough(index, day):
    """At most MAX_MISSING of the last WINDOW sessions up to `day` are missing from the series."""
    want = sessions(day - timedelta(days=60), day)[-WINDOW:]
    return len(set(want) - set(index[-WINDOW:])) <= MAX_MISSING


# --------------------------------------------------------------------------
# Forecasters. v is an array (sessions, series) of daily variance / weight(day), and so are the forecasts;
# every output row uses rows <= its own only
# --------------------------------------------------------------------------

def _roll(v, n, least=None):
    return pd.DataFrame(v).rolling(n, min_periods=least or n).mean().values


def garch_forecast(v):
    """Variance decays from its EWMA (0.94) to its ~4-year mean at 0.97 per session."""
    long, now = _roll(v, 1000, 250), pd.DataFrame(v).ewm(alpha=0.06, min_periods=30).mean().values
    return np.stack([long + (now - long) * np.mean(0.97 ** np.arange(h)) for h in H], -1)


def har_forecast(v):
    x = np.log(np.stack([v, _roll(v, 5), _roll(v, 22), _roll(v, 1000, 250), np.full(v.shape, math.e)], -1))
    return np.exp(x @ np.array([HAR[h] for h in H]).T)


def kalman_forecast(v, q=1e-5, a=0.02, p0=100.0, r0=0.16, r_min=1e-4, clamp=3.0):
    """HRV Kalman AR(8): regressors are the last 8 values centred on the 30-session window, the target is the next
    change; random-walk coefficients, EWMA observation noise. Horizons > 1 run in closed loop."""
    x = np.log(v)
    T, N = x.shape
    win = np.lib.stride_tricks.sliding_window_view(x, WINDOW, axis=0)  # (sessions - 29, series, 30), oldest first
    ok = np.isfinite(win).all(-1)
    win = np.where(ok[..., None], win, 0)
    phi = win[..., :-ORDER - 1:-1] - win.mean(-1, keepdims=True)
    w, P, r = np.zeros((N, ORDER)), np.repeat(np.eye(ORDER)[None] * p0, N, 0), np.full(N, r0)
    ws = np.zeros(phi.shape)
    for t in range(1, len(win)):
        if (u := ok[t] & ok[t - 1]).any():
            f, C = phi[t - 1, u], P[u] + q * np.eye(ORDER)
            g = np.einsum("nij,nj->ni", C, f)
            s = (f * g).sum(1)
            e = win[t, u, -1] - win[t, u, -2] - (w[u] * f).sum(1)
            w[u] += g / (s + r[u])[:, None] * e[:, None]
            C -= g[:, :, None] * g[:, None, :] / (s + r[u])[:, None, None]
            r[u] = (1 - a) * r[u] + a * np.maximum(e * e - s, r_min)
            C *= np.minimum(1, 1e4 / np.maximum(np.trace(C, axis1=1, axis2=2), 1e-12))[:, None, None]  # wind-up guard
            P[u] = (C + C.transpose(0, 2, 1)) / 2
        ws[t] = w
    out, total = np.full((T, N, len(H)), np.nan), 0.0
    for k in range(H[-1]):  # closed loop, every session at once: the forecast becomes the newest value of the window
        step = (ws * (win[..., :-ORDER - 1:-1] - win.mean(-1, keepdims=True))).sum(-1)
        new = win[..., -1] + np.clip(step, -clamp, clamp)
        win = np.concatenate([win[..., 1:], new[..., None]], -1)
        total = total + np.exp(np.clip(new, -14, 0))
        if k + 1 in H:
            out[WINDOW - 1:, :, H.index(k + 1)] = np.where(ok, total / (k + 1), np.nan)
    return out


def future_mean(v, h):
    """Mean variance of the next h sessions (what the forecast of each row is compared with)."""
    return pd.DataFrame(v[::-1]).rolling(h).mean().values[::-1][1:].tolist() + [[np.nan] * v.shape[1]]


def rescale(v, f):
    """Multiply each forecast by its mean realized/forecast ratio over the last CALIB sessions already known."""
    out = np.empty_like(f)
    for i, h in enumerate(H):
        ratio = pd.DataFrame(np.minimum(np.array(future_mean(v, h)) / f[..., i], 20))
        out[..., i] = f[..., i] * ratio.rolling(CALIB, min_periods=100).mean().shift(h).values
    return out


def forecasts(v):
    """{name in MODELS: (sessions, series, horizons) daily variance}."""
    f = {k: rescale(v, fn(v)) for k, fn in (("garch", garch_forecast), ("har", har_forecast), ("kalman", kalman_forecast))}
    return f | {"model": (sum(np.sqrt(x) for x in f.values()) / len(f)) ** 2}


def bank_forecasts(series, keep=5500):
    """{name in MODELS: ({bank: {5: vol, 10: vol, 21: vol}}, {5: z, ...})}: annualized forecasts after the last session of
    each history()-like frame, and every past move / its forecast, all banks pooled: the fat tails trades are priced with."""
    s = [x.dropna().iloc[-keep:] for x in series.values()]
    n = min(len(x) for x in s)
    v, close, w = (np.column_stack([x[c].values[-n:] if c in x else [weight(d) for d in x.index[-n:]] for x in s])
                   for c in ("var", "close", "weight"))
    out, ahead = {}, {h: np.array(future_mean(w, h))[:-h] for h in H}
    for name, f in forecasts(v / w).items():
        z = {}
        for i, h in enumerate(H):
            m = np.log(close[h:] / close[:-h]) / np.sqrt(h * f[:-h, :, i] * ahead[h])
            z[h] = np.sort(m[np.isfinite(m)])
        out[name] = {b: {h: math.sqrt(252 * f[-1, k, i]) for i, h in enumerate(H)} for k, b in enumerate(series)}, z
    return out


def vol_for(fc, n, day):
    """Forecast vol for the n sessions after `day`: linear in log(n) between the horizons, flat outside them, times the
    holiday weights of those sessions."""
    ahead = [weight(d) for d in _calendar()[bisect.bisect_right(_calendar(), day):][:max(round(n), 1)]]
    return float(np.interp(math.log(max(n, 1)), np.log(H), [fc[h] for h in H])) * math.sqrt(sum(ahead) / len(ahead))


def current(until=None, prices=None):
    """bank_forecasts() at `until` (default now) for the banks with recent data. `prices` ({bank: collected_prices()})
    saves reading the option databases again."""
    until = until or datetime.now(NY)
    series = {}
    for b in TICKERS:
        s = history(b)
        s = s[s.index < until.date()]
        pts = collected_prices(b, datetime.combine(s.index[-1], dtime(0), NY), until) if prices is None else prices[b]
        s = add_sessions(s, [(t, p) for t, p in pts if t <= until])
        if recent_enough(s.index, until.date()):
            series[b] = s
    return bank_forecasts(series) if series else {name: ({}, {}) for name in MODELS}


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------

def evaluate(split):
    """QLIKE and error in vol points against the book's baselines (Ch. 3), on every bank of the pasted file and every traded ticker."""
    first, last = {"val": ("2013-01-01", "2019-12-31"), "test": ("2020-01-01", "2026-04-02")}[split]
    tick = [t for t, in _read(price_file("BAC"), "SELECT name FROM sqlite_master WHERE type='table'")]
    tick += [t for t in TICKERS if t not in tick]
    warm = f"{int(first[:4]) - 9}-01-01"
    df = pd.DataFrame({t: s for t in tick if len(s := history(t, warm)["var"].loc[:date.fromisoformat(last)]) > 1500})
    v, on = df.values, df.index >= date.fromisoformat(first)
    e94 = pd.DataFrame(v).ewm(alpha=.06, min_periods=30).mean().values
    f = {"hist30": _roll(v, 30), "ewma94": e94}
    w = np.array([[weight(d)] for d in df.index])
    ahead = np.stack([np.array(future_mean(w, h)) for h in H], -1)
    f = {k: rescale(v, np.repeat(x[..., None], len(H), -1)) for k, x in f.items()} | {k: x * ahead for k, x in forecasts(v / w).items()}
    ours = [df.columns.get_loc(b) for b in TICKERS]
    for i, h in enumerate(H):
        y = np.array(future_mean(v, h))
        ok = np.isfinite(y) & on[:, None] & np.all([np.isfinite(x[..., i]) for x in f.values()], 0)
        q = {k: np.nanmean(np.where(ok, y / x[..., i] - np.log(y / x[..., i]) - 1, np.nan), 0) for k, x in f.items()}
        print(f"\n{split} {first}..{last}, next {h} sessions, {len(df.columns)} tickers")
        for k, x in f.items():
            e = 100 * (np.sqrt(252 * x[..., i]) - np.sqrt(252 * y))
            e = np.where(ok, e, np.nan)[:, ours]
            print(f"  {k:7s} QLIKE {np.nanmedian(q[k]):.4f}, beats ewma94 on {np.nanmean(q[k] < q['ewma94']):4.0%} | "
                  f"{len(ours)} traded: QLIKE {q[k][ours].mean():.4f}, RMSE {np.sqrt(np.nanmean(e ** 2)):.2f}, bias {np.nanmean(e):+.2f} vol points")
        # trades are priced as forecast x past moves: does that give what a straddle then paid?
        c = np.column_stack([history(b, warm).close.reindex(df.index) for b in TICKERS])
        paid, sd = np.abs(c[h:] / c[:-h] - 1), np.sqrt(h * f["model"][:-h, ours, i])
        now = on[:-h]
        past = np.nanmean((paid / sd)[~on[h:]])
        print("  straddle payoff / model value:", ", ".join(f"{b} {np.nansum(paid[now, j]) / np.nansum(sd[now, j] * past):.2f}" for j, b in enumerate(TICKERS)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--evaluate", choices=["val", "test"])
    a = ap.parse_args()
    if a.evaluate:
        evaluate(a.evaluate)
    else:
        fc, _ = current()["model"]
        for b in TICKERS:
            print(b, "  ".join(f"{h} sessions {vol_for(fc[b], h, date.today()):.1%}" for h in H) if b in fc else
                  f"no forecast: more than {MAX_MISSING} of the last {WINDOW} sessions are missing (run update_history.py)")
