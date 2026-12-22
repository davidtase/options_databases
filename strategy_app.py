#!/usr/bin/env python3
"""
strategy_app.py

Local web page that prices every structure from Sinclair's "Positional Option
Trading" (see sinclair-positional-option-trading-digest.md) on the option
chains options_collector.py stores for the traded tickers, and lists the
ones with positive expected value after crossing the bid/ask spread. It also
shows the paper account of trading_system.py and the news assessment.

    cd /home/david/Documents/options_databases && .venv/bin/python strategy_app.py
    # then open http://127.0.0.1:8000/

The databases are opened read-only. The only network access is the
"Fetch Finviz" button (POST /finviz): one request per bank per New York day,
cached in finviz_cache.json, which is the only file this app writes.
"""

import bisect
import glob
import html
import json
import math
import os
import re
import sqlite3
import statistics
import sys
import time
import traceback
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pandas_market_calendars as mcal

import news
import vol_forecast as vf
from vol_forecast import TICKERS, DIR, NY

CACHE = os.path.join(DIR, "finviz_cache.json")
ACCOUNT = os.path.join(DIR, "paper_account.json")  # written by trading_system.py
DELAY = timedelta(minutes=15)  # Yahoo option quotes lag collected_at by ~15 min
FV_NA = "Finviz data unavailable"


def _sessions():
    today = datetime.now(NY).date()
    s = mcal.get_calendar("NYSE").schedule(start_date=today - timedelta(days=800), end_date=today + timedelta(days=4 * 366))
    return [d.date() for d in s.index]


SESSIONS = _sessions()  # shortcut: half-days count as full sessions, use market_close if early closes ever matter


def sessions_between(a, b):
    """Number of NYSE sessions s with a < s <= b."""
    return bisect.bisect_right(SESSIONS, b) - bisect.bisect_right(SESSIONS, a)


def _is_session(d):
    i = bisect.bisect_left(SESSIONS, d)
    return i < len(SESSIONS) and SESSIONS[i] == d


# --------------------------------------------------------------------------
# Data (read-only)
# --------------------------------------------------------------------------

def connect_ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def _query(p, *queries):
    """[rows of each (sql, args) query], one read-only open per file."""
    conn = connect_ro(p)
    try:
        return [conn.execute(*q).fetchall() for q in queries]
    finally:
        conn.close()


QA = ("SELECT collected_at, option_type, bid, ask, underlying_price, open_interest FROM option_observations "
      "WHERE collected_at=(SELECT MAX(collected_at) FROM option_observations)")
QB = ("SELECT collected_at, AVG(underlying_price) FROM option_observations "
      "WHERE collected_at>=? AND underlying_price IS NOT NULL GROUP BY collected_at")


def load_bank(bank, today):
    """({expiry: {"ts", "chain": [(K, "C"|"P", bid, ask, oi)]}}, [(collected_at, price)], {"empty": n, "unreadable": n})."""
    i = bisect.bisect_right(SESSIONS, today) - 1
    start = datetime.combine(SESSIONS[max(i - 20, 0)], dtime(9, 30), NY).astimezone(timezone.utc).isoformat(timespec="seconds")
    files, skipped = {}, {"empty": 0, "unreadable": 0}
    for p in glob.glob(os.path.join(DIR, bank, "*.db")):
        try:
            e, k = os.path.basename(p)[:-3].split("_")
            e, k = date.fromisoformat(e), float(k)
        except ValueError:
            skipped["unreadable"] += 1
            continue
        if e < today:
            continue
        try:
            rows, pts = _query(p, (QA,), (QB, (start,)))
        except sqlite3.Error:
            skipped["unreadable"] += 1
            continue
        if rows:
            files[p] = (e, k, rows, pts)
        else:
            skipped["empty"] += 1
    by_exp = {}
    for p, (e, k, rows, _) in files.items():
        by_exp.setdefault(e, []).append((k, p, rows))
    data = {}
    for e, lst in by_exp.items():
        # shortcut: commits across files of one expiry aren't atomic (ms window), read a stable older snapshot if this ever shows
        ts = max(r[0] for _, _, rows in lst for r in rows)
        data[e] = {"ts": ts, "chain": [(k, r[1][0], r[2], r[3], r[5]) for k, _, rows in lst for r in rows if r[0] == ts]}
    series = {}
    # every file, so snapshots where only far strikes were quoted (e.g. the 09:47 open) still give a price;
    # each expiry stores a slightly different stock price per run, so take the median
    for _, _, _, pts in files.values():
        for ts, px in pts:
            series.setdefault(ts, []).append(px)
    return data, sorted((ts, statistics.median(px)) for ts, px in series.items()), skipped


# --------------------------------------------------------------------------
# Pricing
# --------------------------------------------------------------------------

def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def b76(F, K, s, T, call, mu=0):
    """Undiscounted Black-76; mu is the Ch. 7 subjective drift over risk-free (Eq. 7.5)."""
    F = F * math.exp(mu * T)
    if T <= 0 or s <= 0:
        return max(F - K, 0) if call else max(K - F, 0)
    v = s * math.sqrt(T)
    d1 = math.log(F / K) / v + v / 2
    return F * ncdf(d1) - K * ncdf(d1 - v) if call else K * ncdf(v - d1) - F * ncdf(-d1)


def delta(F, K, s, T, call):
    d1 = math.log(F / K) / (s * math.sqrt(T)) + s * math.sqrt(T) / 2
    return ncdf(d1) if call else ncdf(d1) - 1


def solve(f, lo, hi):
    """Bisection root of f on [lo, hi], None without a sign change."""
    flo, fhi = f(lo), f(hi)
    if flo == 0 or fhi == 0:
        return lo if flo == 0 else hi
    if (flo > 0) == (fhi > 0):
        return None
    while hi - lo > 1e-7:
        mid = (lo + hi) / 2
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


def implied_vol(p, F, K, T, call):
    if T <= 0 or p < max(F - K if call else K - F, 0):
        return None
    return solve(lambda s: b76(F, K, s, T, call) - p, 0.01, 5)


def trading_T(quote_ny, expiry):
    """Years of trading time: sessions after the quote date up to expiry + what's left of today's session, / 252."""
    d = quote_ny.date()
    left = 0.0
    if _is_session(d):
        left = min(max((datetime.combine(d, dtime(16), NY) - quote_ny).total_seconds() / (390 * 60), 0.0), 1.0)
    return (sessions_between(d, expiry) + left) / 252


def realized_vol(series):
    """Local RV from (collected_at UTC ISO, real-time price) points: intraday rate x 375 min + mean overnight r^2."""
    pts = []
    for ts, p in series:
        t = datetime.fromisoformat(ts).astimezone(NY)
        if p and p > 0 and dtime(9, 45) <= t.time() <= dtime(16):
            pts.append((t, p))
    pts.sort()
    ss = mins = 0.0
    n, nights = 0, []
    for (t0, p0), (t1, p1) in zip(pts, pts[1:]):
        r = math.log(p1 / p0)
        if t0.date() == t1.date():
            ss, mins, n = ss + r * r, mins + (t1 - t0).total_seconds() / 60, n + 1
        elif t0.time() >= dtime(15, 45) and t1.time() <= dtime(10):
            i = bisect.bisect_left(SESSIONS, t1.date())
            if i > 0 and SESSIONS[i - 1] == t0.date():
                nights.append(r)
    out = {"rv": None, "intraday": None, "overnight": None, "n_intraday": n, "n_nights": len(nights),
           "nights": nights, "sessions": len({t.date() for t, _ in pts})}
    if mins:
        intra = 252 * ss / mins * 375
        # shortcut: with no clean night the overnight variance counts as 0 (RV biased low), fills in after one more session
        over = 252 * sum(r * r for r in nights) / len(nights) if nights else 0.0
        out.update(rv=math.sqrt(intra + over), intraday=math.sqrt(intra), overnight=math.sqrt(over) if nights else None)
    return out


def range_vol(pct):
    """Annualized vol from a mean daily range in % of price (E[range] = sigma*sqrt(8/pi))."""
    # shortcut: mean-range approximation, replace with local close-to-close RV once >=20 sessions exist
    return None if pct is None else pct / 100 / math.sqrt(8 / math.pi) * math.sqrt(252)


def surface(chain, T):
    """{"F", "K0", "T", "atm": {bid, mid, ask IV}, "straddle": (bid, ask), "quotes": {(kind, K): (bid, ask, oi)}, "opts": OTM options}."""
    q = {(kind, K): (bid, ask, oi) for K, kind, bid, ask, oi in sorted(chain, key=lambda r: (r[0], r[1]))
         if bid and ask and ask >= bid > 0}
    both = [K for kind, K in q if kind == "C" and ("P", K) in q]
    if not both or T <= 0:
        return None
    mid = lambda kind, K: (q[kind, K][0] + q[kind, K][1]) / 2
    K0 = min(both, key=lambda K: abs(mid("C", K) - mid("P", K)))
    # shortcut: European parity with r=0; American early exercise biases F for long-dated expiries, upgrade with rates curve + dividend schedule
    F = K0 + mid("C", K0) - mid("P", K0)
    ks = sorted({K for _, K in q})
    i = bisect.bisect(ks, F)
    if K0 not in ks[max(i - 1, 0):i + 1]:  # only far strikes are two-sided: the "ATM" straddle wouldn't be ATM
        return None
    sb, sa = q["C", K0][0] + q["P", K0][0], q["C", K0][1] + q["P", K0][1]
    straddle = lambda s: b76(F, K0, s, T, True) + b76(F, K0, s, T, False)
    atm = {name: solve(lambda s: straddle(s) - px, 0.01, 5) for name, px in (("bid", sb), ("mid", (sb + sa) / 2), ("ask", sa))}
    opts = []
    for (kind, K), (bid, ask, oi) in q.items():
        if (kind == "C" and K > F) or (kind == "P" and K < F):
            iv = implied_vol((bid + ask) / 2, F, K, T, kind == "C")
            opts.append({"kind": kind, "K": K, "bid": bid, "ask": ask, "oi": oi, "iv": iv,
                         "delta": delta(F, K, iv, T, kind == "C") if iv else None})
    return {"F": F, "K0": K0, "T": T, "atm": atm, "straddle": (sb, sa), "quotes": q, "opts": opts}


def pick(opts, kind, target):
    """Nearest OTM option of `kind` whose |delta| is within 0.10 of target, or None."""
    c = [o for o in opts if o["kind"] == kind and o["delta"] is not None and abs(abs(o["delta"]) - target) <= 0.10]
    return min(c, key=lambda o: abs(abs(o["delta"]) - target), default=None)


def _atm(surf, kind, K=None):
    """An option dict for a quoted strike (default K0), with the ATM mid IV for display."""
    K = surf["K0"] if K is None else K
    bid, ask, oi = surf["quotes"][kind, K]
    iv = surf["atm"]["mid"]
    return {"kind": kind, "K": K, "bid": bid, "ask": ask, "oi": oi, "iv": iv,
            "delta": delta(surf["F"], K, iv, surf["T"], kind == "C") if iv else None}


def _leg(qty, o, F, T):
    """Leg = (qty, kind C/P/S, K, bid, ask, F, T, oi, iv, delta); pricing uses the first 7."""
    return None if o is None else (qty, o["kind"], o["K"], o["bid"], o["ask"], F, T, o["oi"], o["iv"], o["delta"])


def structures(surf, T):
    """[(name, legs, directional)] for one expiry; rows with a missing or colliding pick are skipped."""
    F, opts = surf["F"], surf["opts"]
    L = lambda qty, o: _leg(qty, o, F, T)
    c0, p0 = _atm(surf, "C"), _atm(surf, "P")
    P = {d: pick(opts, "P", d) for d in (0.05, 0.10, 0.20)}
    C = {d: pick(opts, "C", d) for d in (0.05, 0.10, 0.20, 0.40)}
    iv = surf["atm"]["mid"]
    puts = [o for o in opts if o["kind"] == "P" and o["delta"] is not None]
    # p. 139: the put with the largest $ premium over its ATM-vol value, not the highest IV
    sp = max(puts, key=lambda o: o["bid"] - b76(F, o["K"], iv, T, False), default=None) if iv else None
    sc = pick(opts, "C", abs(sp["delta"])) if sp else None
    cc = min((o for o in opts if o["kind"] == "C"), key=lambda o: o["K"], default=None)
    stock = (1, "S", F, F, F, F, T, None, None, 1.0)  # shortcut: no stock spread, use the stock bid/ask once it is collected
    rows = [
        ("Short straddle", [L(-1, c0), L(-1, p0)], False),
        ("Long straddle", [L(1, c0), L(1, p0)], False),
        ("Short strangle", [L(-1, sp), L(-1, sc)], False),
        ("Iron fly", [L(-1, c0), L(-1, p0), L(1, P[0.05]), L(1, C[0.05])], False),
        ("Iron condor", [L(-1, P[0.20]), L(-1, C[0.20]), L(1, P[0.05]), L(1, C[0.05])], False),
        ("Long call", [L(1, c0)], True),
        ("Bull call spread", [L(1, c0), L(-1, C[0.20])], True),
        ("PEAD call spread", [L(1, C[0.40]), L(-1, C[0.10])], True),
        ("Bear put spread", [L(1, p0), L(-1, P[0.20])], True),
        ("Short put", [L(-1, p0)], True),
        ("Covered call", [stock, L(-1, cc)], True),
        ("Bull put spread", [L(-1, p0), L(1, P[0.20])], True),
        ("Risk reversal + 5Δ put", [L(-1, P[0.20]), L(1, C[0.20]), L(1, P[0.05])], True),
        ("Put backspread", [L(-1, P[0.10]), L(2, P[0.05])], False),
        ("1×2 ratio", [L(1, c0), L(-2, C[0.20])], False),
    ]
    return [(n, legs, d) for n, legs, d in rows
            if None not in legs and len({(l[1], l[2]) for l in legs}) == len(legs)]


def _near(surfs, n, later=False):
    """Expiry nearest n whole sessions away; ties go to the earlier expiry, or the later one if `later`."""
    return min(surfs, key=lambda e: (abs(int(surfs[e]["T"] * 252) - n), -surfs[e]["T"] if later else surfs[e]["T"]))


def calendar(surfs):
    """((name, legs, False), front expiry, back expiry) or None: short ~21-session K0 straddle, long ~42-session one."""
    if len(surfs) < 2:
        return None
    fe, be = _near(surfs, 21), _near(surfs, 42, later=True)
    f, b = surfs[fe], surfs[be]
    K = f["K0"]
    if fe == be or ("C", K) not in b["quotes"] or ("P", K) not in b["quotes"]:
        return None
    # shortcut: not vega-weighted (book weights vega-flat or by vol beta), 1:1 lots
    legs = [_leg(-1, _atm(f, "C"), f["F"], f["T"]), _leg(-1, _atm(f, "P"), f["F"], f["T"]),
            _leg(1, _atm(b, "C", K), b["F"], b["T"]), _leg(1, _atm(b, "P", K), b["F"], b["T"])]
    return ("Straddle calendar", legs, False), fe, be


def ev(legs, s, mu=0):
    """Expected P/L per lot at expiry: 100 x sum qty x (model value at vol s - ask if buying / bid if selling)."""
    tot = 0.0
    for qty, kind, K, bid, ask, F, T, *_ in legs:
        val = F * math.exp(mu * T) if kind == "S" else b76(F, K, s, T, kind == "C", mu)
        tot += qty * (val - (ask if qty > 0 else bid))
    return 100 * tot


def max_loss(legs):
    """Worst P/L at expiry as a positive $ per lot; inf if unlimited, None for mixed expiries (calendar)."""
    if len({l[6] for l in legs}) > 1:
        return None
    if sum(l[0] for l in legs if l[1] in ("C", "S")) < 0:
        return math.inf
    ks = [l[2] for l in legs if l[1] != "S"]
    F = legs[0][5]

    def pl(S):
        return 100 * sum(q * ((max(S - K, 0) if k == "C" else max(K - S, 0) if k == "P" else S) - (a if q > 0 else b))
                         for q, k, K, b, a, *_ in legs)
    return max(0.0, -min(pl(S) for S in [0.0, *ks, 2 * max(ks, default=F) + F]))


def breakeven_drift(legs, s):
    """Annual drift over risk-free that makes EV zero, searched on [-2, 2]."""
    return solve(lambda m: ev(legs, s, m), -2, 2)


# --------------------------------------------------------------------------
# Finviz
# --------------------------------------------------------------------------

def fnum(s):
    """'346.83B' -> 3.4683e11, '10.73%' -> 10.73, '-' -> None."""
    if s is None:
        return None
    s = s.strip().replace(",", "").rstrip("%")
    mult = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}.get(s[-1:], 1)
    try:
        return float(s[:-1] if mult != 1 else s) * mult
    except ValueError:
        return None


def parse_finviz(s):
    cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
             for c in re.findall(r'<td[^>]*snapshot-td2[^>]*>(.*?)</td>', s, re.S)]
    fields = dict(zip(cells[::2], cells[1::2]))
    return fields if fields.get("Price") else None


def earnings(fields, today):
    """Finviz 'Earnings' ('Oct 14 BMO', no year) -> last/next dates, EPS surprise, session counts; None if absent."""
    m = re.match(r"([A-Z][a-z]{2}) (\d{1,2})\s*(\w*)", (fields or {}).get("Earnings", ""))
    if not m:
        return None
    try:
        d = datetime.strptime(f"{m[1]} {m[2]} {today.year}", "%b %d %Y").date()
        if (d - today).days > 183:
            d = d.replace(year=d.year - 1)
        elif (today - d).days > 183:
            d = d.replace(year=d.year + 1)
    except ValueError:
        return None
    upcoming = d > today or (d == today and m[3] != "BMO")  # a BMO report today is out by the open
    last, nxt = (None, d) if upcoming else (d, d + timedelta(days=91))
    while nxt < today:
        nxt += timedelta(days=91)
    return {"last": last, "next": nxt, "confirmed": last is None, "timing": m[3],
            "surprise": fnum((fields.get("EPS/Sales Surpr.") or "").split(" ")[0]),
            "since": sessions_between(last, today) if last else None, "to": sessions_between(today, nxt)}


def _spans(E, e):
    """Does expiry e live through the next report? BMO on D: yes if e >= D. AMC on D: only if e > D."""
    return bool(E) and (e > E["next"] or (e == E["next"] and E["timing"] != "AMC"))


FACTORS = [("P/E", -1), ("P/FCF", -1), ("Market Cap", 1), ("ROE", 1), ("ROA", 1), ("Debt/Eq", 1)]  # +1: high = long vol (p. 95)


def factor_rank(all_fields):
    """[(bank, mean rank)] best first: first = 'value' = long-straddle side, last = short side."""
    ranks = {b: [] for b, f in all_fields.items() if f}
    for key, sign in FACTORS:
        vals = {b: fnum(all_fields[b].get(key)) for b in ranks}
        vals = {b: v for b, v in vals.items() if v is not None}
        for i, b in enumerate(sorted(vals, key=lambda b: -sign * vals[b])):
            ranks[b].append(i + 1)
    return sorted(((b, sum(r) / len(r)) for b, r in ranks.items() if r), key=lambda x: x[1])


def _load_cache():
    try:
        with open(CACHE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_cache(cache):
    tmp = CACHE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cache, f, indent=1)
    os.replace(tmp, CACHE)


def _fetch(bank):
    from curl_cffi import requests  # lazy: only the Finviz button needs it
    return requests.get(f"https://finviz.com/quote.ashx?t={bank}&p=d", impersonate="chrome", timeout=20)


def refresh_finviz(today):
    """At most one Finviz request per bank per New York day; failures keep the old fields."""
    cache, sent = _load_cache(), False
    for bank in TICKERS:
        ent = cache.setdefault(bank, {})
        if ent.get("attempted") == str(today):
            continue
        if sent:
            time.sleep(3)
        ent["attempted"] = str(today)
        _save_cache(cache)  # saved before the request so a crash or retry can't send it twice today
        print(f"finviz GET {bank}", file=sys.stderr)
        sent = True
        try:
            r = _fetch(bank)
            fields = parse_finviz(r.text) if r.status_code == 200 else None
        except Exception as e:
            print(f"finviz {bank} failed: {e!r}", file=sys.stderr)
            fields = None
        if fields:
            ent.update(fields=fields, fetched=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            _save_cache(cache)
    return cache


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------

ALLOWED = {"Long call", "Long straddle", "Short put", "Covered call"}  # of these structures, what PPI Global lets David trade
NOTES = {
    "Short straddle": "IV above your RV forecast. 57% win; smallest tails of the naked shorts. Adjust only when your forecast changes.",
    "Long straddle": "Long vol needs IV below your forecast; long-vol edges are rarer and weaker (Ch. 5).",
    "Short strangle": "Same, plus skew premium; put with the largest $ skew premium (p. 139). 78% win; much fatter tails. The high win rate can hide a lack of edge.",
    "Iron fly": "Short vol with capped risk. 46% win; max loss 26% of the time. Costs more to trade.",
    "Iron condor": "Same, wider profit zone. 58% win; max loss 30% of the time. Hedge both tails, not just puts.",
    "Long call": "Bullish, IV not rich. If IV is overpaid, only ITM calls stay positive (Table 7.3).",
    "Bull call spread": "Bullish with a target: long ATM, short 20Δ. 58% win; no skew in P/L. Short strike = profit target.",
    "PEAD call spread": "After a beat: short-dated 40Δ/10Δ call spread (PEAD, level 3).",
    "Bear put spread": "Bearish, e.g. after an earnings miss (book: long 50Δ put, short 20Δ put). Also sells the expensive skew.",
    "Short put": "Mildly bullish, IV rich. 78% win. Enter when the variance premium is high.",
    "Covered call": "Mildly bullish, IV rich. BXM 8.5%/yr at 12.6% vol vs S&P 7.7% at 17.3%.",
    "Bull put spread": "Most conservative bullish trade. 78% win (76% with real skew). Sell put spreads to harvest skew.",
    "Risk reversal + 5Δ put": "Bullish and skew is rich (author's favorite). 91% win before the 5Δ put, with real skew.",
    "Put backspread": "Cheap crash hedge: the book judges it by crash scenarios (beat a single put at −20% and −30%), not EV.",
    "1×2 ratio": "Avoid. 52% win; worst −$15,230. \"No free option positions\".",
    "Straddle calendar": "Front-month IV rich vs back month. 87% win vs 72% for a naked short straddle. Book weights vega-flat; here 1:1.",
}

EDGES = [  # (edge, level, the digest's suggested trade, how this page evaluates it)
    ("Vol term structure", 3, "Contango: sell VIX futures or index options. Backwardation: buy them",
     "Not evaluable (the trade needs VIX/index data). Per-bank ATM IV ~42 vs ~21 sessions, info only: the book says it doesn't work across single stocks"),
    ("Fundamental factors", 3, "Long straddles on \"value\" stocks, short straddles on \"growth\" stocks, rebalanced weekly",
     "Finviz rank of the traded tickers by P/E↓ P/FCF↓ Market Cap↑ ROE↑ ROA↑ Debt/Eq↑. Info only: a few names from four industries, and the book's test excluded financials"),
    ("Post-earnings announcement drift (PEAD)", 3, "After a beat: short-dated 40Δ/10Δ call spread. After a miss: 50Δ/20Δ put spread",
     "Finviz last earnings date + EPS surprise sign; drift window ~6 months for large firms, a disproportionate share in the first 5 days"),
    ("Earnings IV run-up and crush", 2, "Long: buy the shortest straddle spanning earnings 3–10 days before, exit before the release. Short: sell it just before the release",
     "ACTIVE 3–10 sessions before (long) or ≤1 session before (short) a confirmed date; shows the spanning straddle's cost, no model EV"),
    ("Overnight effect", 2, "Sell very short-dated options so the position spans as many nights as possible",
     "Partial: overnight vs intraday RV split and the front-weekly short straddle row"),
    ("FOMC", 2, "Buy S&P futures 2 days before; before the release sell them and sell VIX futures; cover 45 min after",
     "Not evaluable (needs the FOMC calendar + VIX/S&P futures)"),
    ("Weekend effect", 2, "Friday: sell options expiring Monday", "Not evaluable as specified (no Monday expiries, only Friday weeklies)"),
    ("Vol-of-vol premium", 2, "VVIX extremely high: sell VIX futures or SPX straddles. Extremely low: buy",
     "Not evaluable (needs VVIX or a year of IV history)"),
    ("Earnings-induced reversal", 1, "Sell the pre-earnings straddle, delta shaded against the pre-earnings run",
     "Not evaluable (inactive now; needs market-adjusted returns)"),
    ("Pre-earnings announcement drift", 1, "Directional long vol in the direction of earlier industry reporters, e.g. 1-month 50Δ/20Δ call spread",
     "Not evaluable (needs peer report order and returns)"),
]

STRATS = [  # (book strategy, use when, rows of this page it maps to, or a special key)
    ("Short straddle", "IV above your RV forecast", ["Short straddle"]),
    ("Short strangle", "Same, plus skew premium", ["Short strangle"]),
    ("Iron butterfly", "Short vol with capped risk", ["Iron fly"]),
    ("Iron condor", "Same, wider profit zone", ["Iron condor"]),
    ("Straddle calendar", "Front-month IV rich vs back month", ["Straddle calendar"]),
    ("Pre-earnings long straddle", "IV run-up before earnings", "earn_long"),
    ("Earnings short straddle", "IV crush after earnings", "earn_short"),
    ("Weekend / overnight short", "Options decay most when markets are shut", "overnight"),
    ("Vol-factor straddle book", "Fundamentals predict vol returns", "factor"),
    ("VIX futures trades", "Contango, FOMC, extreme VVIX", None),
    ("Long call", "Bullish, IV not rich", ["Long call"]),
    ("Bull call spread", "Bullish with a target", ["Bull call spread", "PEAD call spread"]),
    ("Bear put spread", "Bearish, e.g. after an earnings miss", ["Bear put spread"]),
    ("Short put / covered call", "Mildly bullish, IV rich", ["Short put", "Covered call"]),
    ("Bull put spread", "Most conservative bullish trade", ["Bull put spread"]),
    ("Risk reversal + 5Δ put", "Bullish and skew is rich (author's favorite)", ["Risk reversal + 5Δ put"]),
    ("Put backspread", "Cheap crash hedge", ["Put backspread"]),
    ("1×2 ratio (long 1, short 2)", "Avoid", ["1×2 ratio"]),
]


class Raw(str):
    """Markup that must not be escaped again; every other table cell is escaped."""


def _c(x):
    return x if isinstance(x, Raw) else html.escape(str(x))


def _table(caption, head, rows):
    h = "".join(f'<th scope="col">{html.escape(c)}</th>' for c in head)
    body = "".join("<tr>" + "".join(f'<th scope="row">{_c(c)}</th>' if i == 0 else f"<td>{_c(c)}</td>"
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><caption>{html.escape(caption)}</caption><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>"


def pct(x, d=1):
    return "—" if x is None else f"{x * 100:.{d}f}%"


def usd(x):
    return "—" if x is None else "unlimited" if x == math.inf else f"{x:+,.0f}".replace("-", "−")


def _leg_str(l):
    qty, kind, K, bid, ask = l[:5]
    oi, iv, d = (tuple(l[7:10]) + (None, None, None))[:3]
    s = f"{qty:+d} {kind} @{ask if qty > 0 else bid:.2f}" if kind == "S" else f"{qty:+d} {kind} {K:g} @{ask if qty > 0 else bid:.2f}"
    if kind != "S":
        s += (" Δ" + f"{d:+.2f}".replace("0.", ".")) if d is not None else ""
        s += f" IV {iv * 100:.0f}%" if iv else ""
        s += " OI " + (f"{oi:,}" if oi is not None else "n/a")
    return s.replace("-", "−")


def _row(bank, e, label, name, legs, directional, sf, forecasts, flag):
    v = ev(legs, sf)
    ml = max_loss(legs)
    return {"bank": bank, "e": e, "exp": label, "name": name, "legs": legs, "flag": flag, "ev": v,
            "robust": min(ev(legs, s) for s in {sf, *forecasts}),
            "net": -100 * sum(l[0] * (l[4] if l[0] > 0 else l[3]) for l in legs),
            "ml": ml, "ratio": v / ml if ml and ml != math.inf else None,
            "be": breakeven_drift(legs, sf) if directional else None, "directional": directional,
            "thin": any(l[1] != "S" and (l[7] is None or l[7] < 10) for l in legs)}


def _analyse(bank, today, fields, raw, loaded, model):
    """model: vol_forecast's {horizon: vol} for the bank, or None (then the mean of the simple estimates is used)."""
    data, series, skipped = loaded
    rv = realized_vol(series)
    f = fields or {}
    price, atr = fnum(f.get("Price")), fnum(f.get("ATR (14)"))
    vm = f.get("Volatility", "").split()
    atr_vol = range_vol(100 * atr / price) if atr and price else None
    volm = range_vol(fnum(vm[-1])) if vm else None
    forecasts = [v for v in (rv["rv"], atr_vol, volm) if v]
    sf = model[10] if model else sum(forecasts) / len(forecasts) if forecasts else None  # Ch. 3: averages beat single models
    msg = None
    if raw:
        try:
            v = float(raw)
        except ValueError:
            v = math.nan
        if 1 <= v <= 300:
            sf, model = v / 100, None
        else:
            msg = f"vol_{bank}={raw!r} is not a number from 1 to 300; using the default forecast."
    vol = lambda T: vf.vol_for(model, T * 252, today) if model else sf  # the model's forecast depends on the time to expiry
    E = earnings(fields, today)
    surfs = {}
    for e, snap in sorted(data.items()):
        quote = datetime.fromisoformat(snap["ts"]).astimezone(NY) - DELAY
        n = sessions_between(quote.date(), e)
        if n >= 2:
            s = surface(snap["chain"], trading_T(quote, e))
            if s:
                s.update(n=n, quote=quote)
                surfs[e] = s
    rows = []
    if sf:
        for e, s in surfs.items():
            if (e - today).days <= 90:
                for name, legs, d in structures(s, s["T"]):
                    rows.append(_row(bank, e, f"{e} ({s['n']})", name, legs, d, vol(s["T"]), forecasts, _spans(E, e)))
        cal = calendar(surfs)
        if cal:
            (name, legs, d), fe, be = cal
            rows.append(_row(bank, fe, f"{fe}→{be} ({surfs[fe]['n']}/{surfs[be]['n']})", name, legs, d,
                             vol(surfs[fe]["T"]), forecasts, _spans(E, be)))
    return {"rv": rv, "atr": atr_vol, "volm": volm, "forecasts": forecasts, "sf": sf, "vol": vol, "model": model, "raw": raw, "msg": msg,
            "E": E, "surfs": surfs, "rows": rows, "skipped": skipped, "fields": fields}


def _best(an, names):
    rs = [r for r in an["rows"] if r["name"] in names]
    if not rs:
        return "no valid strikes" if an["sf"] else "no forecast"
    if all(r["flag"] for r in rs):
        return f"every row spans earnings ({an['E']['next']})"
    r = max((r for r in rs if not r["flag"]), key=lambda r: r["ev"])
    return (f"{'+EV' if r['ev'] > 0 else 'no +EV'}: best EV {usd(r['ev'])} $/lot ({r['name']}, {r['exp']})"
            + (" robust ✓" if r["robust"] > 0 else ""))


def _sess(n):
    return f"{n} session{'' if n == 1 else 's'}"


def _earn_cell(an, side):
    E = an["E"]
    if not E:
        return FV_NA
    if E["confirmed"] and (3 <= E["to"] <= 10 if side == "long" else E["to"] <= 1):
        e = min((e for e in an["surfs"] if _spans(E, e)), default=None)
        if e is None:
            return f"ACTIVE ({side}) for {E['next']}, but no collected expiry spans it"
        s = an["surfs"][e]
        b, a = s["straddle"]
        return (f"ACTIVE ({side}): {E['next']} {E['timing']} in {_sess(E['to'])}; {e} K{s['K0']:g} straddle "
                f"{b:.2f}/{a:.2f} → {'pay $' + format(a * 100, ',.0f') if side == 'long' else 'collect $' + format(b * 100, ',.0f')}. No model EV")
    est = "" if E["confirmed"] else "~"
    return f"inactive, next {est}{E['next']}{'' if E['confirmed'] else ' (est. = last + 91 days)'}, {_sess(E['to'])} away"


def _pead_cell(an):
    E = an["E"]
    if not E:
        return FV_NA
    s = E["surprise"]
    when = (f"last report {E['last']} {E['timing']}, {_sess(E['since'])} ago" if E["last"]
            else f"next report {E['next']} confirmed; previous date not on Finviz")
    if s is None or s == 0:
        return f"{when}; no EPS surprise sign"
    row = "PEAD call spread" if s > 0 else "Bear put spread"
    window = ""
    if E["since"] is not None:
        window = ("; inside the ~6-month drift window" if E["since"] <= 126 else "; outside the ~6-month drift window") + \
                 (", first 5 days" if E["since"] <= 5 else "")
    sign = f"{s:+.1f}%".replace("-", "−")
    return f"{when}; EPS surprise {sign} ({'beat' if s > 0 else 'miss'}) → {row} rows{window}. {_best(an, [row])}"


def _term_cell(an):
    surfs = an["surfs"]
    if len(surfs) < 2:
        return "n/a"
    f, b = surfs[_near(surfs, 21)], surfs[_near(surfs, 42, later=True)]
    a, c = f["atm"]["mid"], b["atm"]["mid"]
    if f is b or not a or not c:
        return "n/a"
    return f"{'contango' if c > a else 'backwardation'}: {f['n']}s {pct(a)} vs {b['n']}s {pct(c)} (info only)"


def _overnight_cell(an):
    rv, surfs = an["rv"], an["surfs"]
    front = min(surfs, default=None)
    r = next((r for r in an["rows"] if r["name"] == "Short straddle" and r["e"] == front), None)
    st = f"front weekly {front} short straddle EV {usd(r['ev'])}" if r else "no front-weekly row"
    return f"RV overnight {pct(rv['overnight'])} ({rv['n_nights']} night{'' if rv['n_nights'] == 1 else 's'}) vs intraday {pct(rv['intraday'])}; {st}"


def _factor_cell(bank, ranks):
    if len(ranks) < 2:
        return FV_NA
    i = next((i for i, (b, _) in enumerate(ranks) if b == bank), None)
    if i is None:
        return FV_NA
    side = " (long-straddle side)" if i == 0 else " (short side)" if i == len(ranks) - 1 else ""
    return f"rank {i + 1} of {len(ranks)}, mean rank {ranks[i][1]:.1f}{side}; info only"


CSS = """body{font:14px/1.4 system-ui,sans-serif;margin:16px;color:#111;background:#fff}
table{border-collapse:collapse;margin:8px 0 24px;font-variant-numeric:tabular-nums}
th,td{border:1px solid #ccc;padding:3px 6px;vertical-align:top;text-align:left}
thead th{background:#eee}caption{text-align:left;font-weight:600;padding:4px 0}
.msg{background:#fee;border:1px solid #c66;padding:6px}.banner{background:#f4f4f4;padding:8px;border:1px solid #ccc}
input[type=number]{width:5em}"""


def _account_section():
    try:
        with open(ACCOUNT) as f:
            a = json.load(f)
    except (OSError, ValueError):
        a = None
    out = "<h2>Paper account</h2>"
    if a:
        legs = lambda p: Raw("<br>".join(html.escape(f"{q:+d} {k} {K:g} @{ask if q > 0 else bid:.2f}".replace("-", "−")) for q, k, K, bid, ask in p["legs"]))
        out += (f"<p>Equity {a['equity']:,.0f} $ on {html.escape(a['updated'])} (New York), highest {a['peak']:,.0f} $.</p><ul>"
                + "".join(f"<li>{html.escape(n)}</li>" for n in a["notes"]) + "</ul>")
        if a["open"]:
            out += _table("Open paper trades", ["Bank", "Strategy", "Expiry", "Lots", "Legs", "Opened", "IV", "Forecast", "EV $", "P/L now $"],
                          [[p["bank"], p["name"], p["expiry"], p["lots"], legs(p), p["opened"], pct(p["iv"]), pct(p["vol"]),
                            usd(p["lots"] * p["ev"]), usd(p["lots"] * (p["mark"] - p["cost"]))] for p in a["open"]])
        if a["closed"]:
            out += _table("Closed paper trades", ["Bank", "Strategy", "Expiry", "Lots", "Legs", "Opened", "Closed", "How", "EV $", "P/L $"],
                          [[p["bank"], p["name"], p["expiry"], p["lots"], legs(p), p["opened"], p["closed"], p["how"].rstrip(":"),
                            usd(p["lots"] * p["ev"]), usd(p["pnl"])] for p in reversed(a["closed"])])
    else:
        out += "<p>Empty. Run trading_system.py during market hours to start it.</p>"
    n = news.load()
    if n:
        out += _table("News, judged by Claude Sonnet 5.5 (it can only block or shrink trades)", ["Bank", "Day", "Risk", "Catalyst", "Why"],
                      [[b, x["day"], x["risk"], x["catalyst"], x["why"]] for b, x in n.items()])
    return out


def build_page(query):
    """Whole page as HTML; `query` is the raw query string (e.g. 'vol_BAC=24')."""
    t0 = time.time()
    today = datetime.now(NY).date()
    q = parse_qs(query or "")
    cache = _load_cache()
    fv = {b: (cache.get(b) or {}).get("fields") for b in TICKERS}
    ranks = factor_rank(fv)
    loaded = {b: load_bank(b, today) for b in TICKERS}
    model, _ = vf.current(prices={b: [(datetime.fromisoformat(ts).astimezone(NY), px) for ts, px in x[1]] for b, x in loaded.items()})["model"]
    an = {b: _analyse(b, today, fv[b], q.get(f"vol_{b}", [""])[0].strip(), loaded[b], model.get(b)) for b in TICKERS}
    rows = [r for b in TICKERS for r in an[b]["rows"]]
    out = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
           f"<title>Bank option strategies</title><style>{CSS}</style></head><body><h1>Bank option strategies</h1>"]

    # 1. Banner
    cov = "; ".join(f"{b} {an[b]['rv']['sessions']} sessions, {an[b]['rv']['n_intraday']} intraday returns, "
                    f"{an[b]['rv']['n_nights']} nights" for b in TICKERS)
    empty, bad = (sum(an[b]["skipped"][k] for b in TICKERS) for k in ("empty", "unreadable"))
    out.append("<div class='banner'><p><strong>Data:</strong> " + html.escape(cov)
               + (f". Skipped {empty} empty database file(s)" if empty else "")
               + (f". Skipped {bad} unreadable database file(s)" if bad else "") + ".</p>"
               "<p><strong>Forecast:</strong> vol_forecast.py, from daily prices since 1995. Local RV and the Finviz "
               "estimates are rougher; they only enter the robust EV, or replace the model if it has no recent prices.</p>"
               "<p><strong>Method:</strong> undiscounted Black-76 on the put-call-parity forward, T = NYSE sessions/252, "
               "IV recomputed from mids; EV = model value at your forecast σ<sub>f</sub> − ask (buys) / bid (sells), held to "
               "expiry, ×100 per lot; robust EV = worst EV over all forecasts.</p></div>")
    for b in TICKERS:
        if an[b]["msg"]:
            out.append(f"<p class='msg' role='alert'>{html.escape(an[b]['msg'])}</p>")

    missing = [b for b in TICKERS if b not in model]
    if missing:
        out.append(f"<p class='msg' role='alert'>No model forecast for {', '.join(missing)}: too many recent sessions are missing "
                   "from the price history (run update_history.py). The mean of the simple estimates is used.</p>")

    # Paper account and news, written by trading_system.py and news.py
    out.append(_account_section())

    # 2. Forecast table + override form
    frows = []
    for b in TICKERS:
        a, rv, E, f = an[b], an[b]["rv"], an[b]["E"], an[b]["fields"]
        last = max((s["quote"] for s in a["surfs"].values()), default=None)
        thin_on = rv["n_nights"] <= 2
        big = max(rv["nights"], key=abs, default=None)
        rv_s = (f"{pct(rv['rv'])} = intraday {pct(rv['intraday'])} (n={rv['n_intraday']}) + overnight "
                f"{pct(rv['overnight'])} (n={rv['n_nights']} night{'s' if rv['n_nights'] != 1 else ''}"
                + (f"; only {rv['n_nights']} gap{'s' if rv['n_nights'] != 1 else ''}, very noisy" if thin_on else "")
                + (f"; largest gap {big * 100:+.1f}% = {big * big / sum(r * r for r in rv['nights']):.0%} of it" if big else "")
                + ")").replace("-", "−")
        val = html.escape(a["raw"], quote=True)
        inp = Raw(f"<label for='vol_{b}'>σ % </label><input type='number' id='vol_{b}' name='vol_{b}' min='1' max='300' "
                  f"step='0.1' value='{val}' placeholder='{(a['sf'] or 0) * 100:.1f}'>")
        earn = FV_NA if not f else ("—" if not E else
                                    (f"next {E['next']} {E['timing']}" if E["confirmed"] else
                                     f"last {E['last']} {E['timing']}; next ~{E['next']} (est.)"))
        frows.append([b, last.strftime("%Y-%m-%d %H:%M NY (quote time)") if last else "no data", rv_s,
                      pct(a["atr"]) if f else FV_NA, pct(a["volm"]) if f else FV_NA,
                      " / ".join(pct(a["vol"](h / 252)) for h in vf.H) + " (5 / 10 / 21 sessions)" if a["model"] else
                      pct(a["sf"]) + (" (override)" if a["raw"] and not a["msg"] else ""), inp, earn,
                      (f.get("Dividend Ex-Date") or "—") if f else FV_NA])
    out.append("<h2>Forecast</h2><form method='get' action='/'>"
               + _table("Vol forecasts per bank (σf = the model's forecast for each time to expiry, unless overridden)",
                        ["Bank", "Snapshot", "Local RV", "ATR(14) vol", "Vol(M) vol", "σf used", "Override (1–300%)",
                         "Earnings", "Ex-div"], frows)
               + "<button type='submit'>Recompute with overrides</button></form>")
    att = ", ".join(f"{b} {(cache.get(b) or {}).get('attempted', 'never')}" for b in TICKERS)
    out.append("<form method='post' action='/finviz'><button type='submit'>Fetch Finviz</button> "
               f"<small>One request per bank per New York day. Last attempts: {html.escape(att)}.</small></form>")

    # 3. Candidates
    head = ["Bank", "Strategy", "Expiry (sessions)", "Legs", "Net premium $ (+ = credit)", "EV $", "Robust EV $",
            "Max loss $", "EV / max loss", "Breakeven μ", "Thin (OI<10)", "Book note"]

    def cells(r):
        return [r["bank"], r["name"], r["exp"], Raw("<br>".join(html.escape(_leg_str(l)) for l in r["legs"])),
                usd(r["net"]), usd(r["ev"]), usd(r["robust"]) + (" ✓" if r["robust"] > 0 else ""),
                "n/a" if r["ml"] is None else usd(r["ml"]).lstrip("+"),
                "—" if r["ratio"] is None else f"{r['ratio']:.2f}".replace("-", "−"),
                ("—" if not r["directional"] else "outside ±200%" if r["be"] is None else pct(r["be"], 0).replace("-", "−")),
                "THIN" if r["thin"] else "", NOTES[r["name"]]]
    cands = sorted((r for r in rows if r["ev"] > 0 and not r["flag"] and r["name"] in ALLOWED), key=lambda r: -r["ev"])
    out.append("<h2>Candidates</h2>")
    unknown = [b for b in TICKERS if an[b]["sf"] and not an[b]["E"]]
    if unknown:
        out.append(f"<p>Earnings dates unknown for {html.escape(', '.join(unknown))} ({FV_NA}): their rows are not "
                   "earnings-filtered.</p>")
    out.append(_table("Allowed at PPI Global, positive EV after crossing the spread, not spanning earnings, by EV. A short put "
                      "needs 100 × strike in cash, a covered call 100 shares", head, map(cells, cands))
               if cands else "<p>No structure allowed at PPI Global has positive EV after crossing the spread.</p>")

    # 4. Variance premium
    vrows = []
    for b in TICKERS:
        a = an[b]
        for e, s in a["surfs"].items():
            iv = s["atm"]
            p20, c20 = pick(s["opts"], "P", 0.20), pick(s["opts"], "C", 0.20)
            ratio = lambda o: f"{o['iv'] / iv['mid']:.2f}" if o and iv["mid"] else "—"
            vrows.append([b, f"{e} ({s['n']})", f"{s['F']:.2f}", f"{s['K0']:g}", f"{s['straddle'][0]:.2f}/{s['straddle'][1]:.2f}",
                          f"{pct(iv['bid'])} / {pct(iv['mid'])} / {pct(iv['ask'])}", pct(a["vol"](s["T"])),
                          "—" if not (iv["mid"] and a["sf"]) else f"{(iv['mid'] - a['vol'](s['T'])) * 100:+.1f}".replace("-", "−"),
                          ratio(p20), ratio(c20),
                          "?" if not a["E"] else ("spans earnings" if _spans(a["E"], e) else "")])
    out.append("<h2>Variance premium</h2>" + _table(
        "ATM straddle IV vs forecast per expiry (bid/ask IVs are the executable breakevens to sell/buy)",
        ["Bank", "Expiry (sessions)", "F", "K0", "Straddle bid/ask", "IV bid / mid / ask", "σf", "IV mid − σf (pts)",
         "20Δ put IV/ATM (SPX 1.36)", "20Δ call IV/ATM (SPX 0.77)", "Earnings"], vrows))

    # 5. Coverage
    erows = []
    for name, lvl, trade, how in EDGES:
        per = {"Vol term structure": _term_cell, "Overnight effect": _overnight_cell,
               "Post-earnings announcement drift (PEAD)": _pead_cell,
               "Earnings IV run-up and crush": lambda a: f"long: {_earn_cell(a, 'long')}; short: {_earn_cell(a, 'short')}"}.get(name)
        cells_b = ([_factor_cell(b, ranks) for b in TICKERS] if name == "Fundamental factors"
                   else [per(an[b]) for b in TICKERS] if per else ["not evaluable"] * len(TICKERS))
        erows.append([name, lvl, trade, how, *cells_b])
    srows = []
    for name, when, m in STRATS:
        if isinstance(m, list):
            how, cb = "EV rows: " + ", ".join(m), [_best(an[b], m) for b in TICKERS]
        elif m in ("earn_long", "earn_short"):
            how, cb = "Finviz earnings status", [_earn_cell(an[b], m[5:]) for b in TICKERS]
        elif m == "overnight":
            how, cb = "Weekend: not evaluable (no Monday expiries). Overnight: partial", [_overnight_cell(an[b]) for b in TICKERS]
        elif m == "factor":
            how, cb = "Finviz factor rank", [_factor_cell(b, ranks) for b in TICKERS]
        else:
            how, cb = "Not evaluable (needs VIX futures and VVIX)", ["not evaluable"] * len(TICKERS)
        srows.append([name, when, how, *cb])
    out.append("<h2>Coverage of the digest</h2>"
               + _table("Chapter 5 edges", ["Edge", "Level", "Book's trade", "Evaluated here", *TICKERS], erows)
               + _table("Strategy comparison", ["Strategy", "Use when", "Evaluated here", *TICKERS], srows))

    # 6. All rows
    out.append(f"<details><summary>All {len(rows)} evaluated rows</summary>"
               + _table("Every structure, including negative EV and earnings-spanning rows", head + ["Spans earnings"],
                        [cells(r) + ["yes" if r["flag"] else "" if an[r["bank"]]["E"] else "?"]
                         for r in sorted(rows, key=lambda r: -r["ev"])])
               + "</details>")
    out.append(f"<p><small>Built {datetime.now(NY):%Y-%m-%d %H:%M:%S} NY in {time.time() - t0:.2f} s.</small></p></body></html>")
    return "".join(out)


# --------------------------------------------------------------------------
# Server
# --------------------------------------------------------------------------

LOCAL = ("127.0.0.1", "localhost")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, headers=()):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _local(self):
        # Host check blocks DNS rebinding; Origin check blocks other sites' forms from spending the Finviz budget
        origin = self.headers.get("Origin")
        return (urlparse("//" + self.headers.get("Host", "")).hostname in LOCAL
                and (origin is None or urlparse(origin).hostname in LOCAL))

    def do_GET(self):
        u = urlparse(self.path)
        if not self._local():
            return self._send(403, "Forbidden")
        if u.path != "/":
            return self._send(404, "Not found")
        try:
            page = build_page(u.query)
        except Exception as e:
            traceback.print_exc()
            return self._send(500, f"<h1>Page failed</h1><pre>{html.escape(repr(e))}</pre>")
        self._send(200, page)

    def do_POST(self):
        if not self._local():
            return self._send(403, "Forbidden")
        if urlparse(self.path).path != "/finviz":
            return self._send(404, "Not found")
        try:
            refresh_finviz(datetime.now(NY).date())
        except Exception as e:
            traceback.print_exc()
            return self._send(500, f"<h1>Finviz refresh failed</h1><pre>{html.escape(repr(e))}</pre>")
        self._send(303, "", [("Location", "/")])


def main():
    server = HTTPServer(("127.0.0.1", 8000), Handler)
    print("Serving http://127.0.0.1:8000/ (Ctrl+C to stop)", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
