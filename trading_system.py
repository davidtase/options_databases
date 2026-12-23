#!/usr/bin/env python3
"""
trading_system.py

Paper-trading system on the collected option chains, built on Sinclair's method. One step does, in this order:

  1. settle   positions whose expiry has passed, at the stock's last price that day. In-the-money options count as closed
              that day, with their costs: exercise would mean buying or selling 100 shares
  2. manage   close a position when closing now pays more than its expected value at today's forecast, or when it
              has come to span an earnings report. No price stops and no "repairs" (Ch. 9)
  3. edge     value every trade PPI Global allows with the volatility forecast and the fat tails of past moves, sold at
              the bid, bought at the ask, after commissions. No view on direction. The edge must survive a forecast that
              is 10% wrong either way
  4. news     Sonnet 5.5's reading of the headlines (news.py): high risk stops new short-volatility trades, medium
              halves them, and buying volatility needs a catalyst (Ch. 4)
  5. size     a tenth of the Kelly size computed on the simulated P/L, so skew counts, but at least one lot, within the
              loss limits below. A sold put is covered with cash. One new trade a week, two from $2,000

No order is sent anywhere: trades only exist in paper_account.json.

    .venv/bin/python trading_system.py            # one step on the newest snapshot, during market hours
    .venv/bin/python trading_system.py replay     # the same step on every collected session with each forecaster, no news
"""
import json
import math
import os
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime
from multiprocessing import Pool

import numpy as np

import news
import strategy_app as sa
import vol_forecast as vf
from vol_forecast import TICKERS, DIR, NY

ACCOUNT = os.path.join(DIR, "paper_account.json")
START = 1_000             # paper dollars
FEE = 2.625 * 1.21        # per contract and side: PPI Global's fee for foreign options + VAT (July 2026)
PER_WEEK = lambda equity: 2 if equity >= 2_000 else 1  # new trades per calendar week
KELLY = 0.10              # the book's range is 1/20 to 1/3 (Tables 9.2-9.3)
STRESS = 0.30             # the worst case is at least this move either way: past moves alone show no risk in far strikes
MAX_LOSS = 0.20           # of equity, per trade, in the worst case: $200 of $1,000, chosen by David on 2026-12-23
MAX_TOTAL = 0.30          # of equity, all open trades together: these stocks fall together
MAX_DRAWDOWN = 0.30       # below the account's peak: no new trades
ERROR = 0.10              # forecast error the edge must survive
EXPIRY = (5, 45)          # sessions to expiry of new trades
MIN_OI = 10
MIN_BID = 0.05            # options cheaper than this are not sold: the premium is noise next to the risk
FRESH = timedelta(minutes=25)
DECIDE = dtime(15, 45)    # the replay acts on each session's last snapshot up to this time


# --------------------------------------------------------------------------
# Snapshots
# --------------------------------------------------------------------------

def chains(bank, times):
    """{time: {expiry: surface}} of the bank's snapshots taken at `times` (New York datetimes)."""
    if not times:
        return {}  # a ticker with no data yet has no folder
    iso = {t.astimezone(timezone.utc).isoformat(timespec="seconds"): t for t in times}
    sql = ("SELECT collected_at, option_type, bid, ask, open_interest FROM option_observations "
           f"WHERE collected_at IN ({','.join('?' * len(iso))})")
    raw = {}
    for name in os.listdir(os.path.join(DIR, bank)):
        try:
            e, k = name[:-3].split("_")
            e, k = date.fromisoformat(e), float(k)
            if e < min(times).date():
                continue
            rows = vf._read(os.path.join(DIR, bank, name), sql, tuple(iso))
        except (ValueError, sa.sqlite3.Error):
            continue  # not a data file, or one the collector has just created
        for ts, kind, bid, ask, oi in rows:
            raw.setdefault(iso[ts], {}).setdefault(e, []).append((k, kind[0], bid, ask, oi))
    return {t: {e: s for e, c in by.items() if (s := sa.surface(c, sa.trading_T(t - sa.DELAY, e)))} for t, by in raw.items()}


# --------------------------------------------------------------------------
# Edge and size
# --------------------------------------------------------------------------

def trades(surf):
    """[(name, legs)] of what PPI Global allows: bought calls, puts, straddles and strangles, and puts sold against cash.
    A covered call pays the same as the put sold at its strike and costs more to open, so it is not listed."""
    q, F, T, K0 = (surf[k] for k in ("quotes", "F", "T", "K0"))
    leg = lambda n, k, K: (n, k, K, *q[k, K][:2], F, T, q[k, K][2])
    far = lambda k: sorted((o["K"] for o in surf["opts"] if o["kind"] == k and o["K"] != K0 and abs(o["delta"] or 0) >= 0.05),
                           key=lambda K: abs(K - K0))
    calls, puts = [K0, *far("C")], [K0, *far("P")]
    return ([("Long call", [leg(1, "C", K)]) for K in calls] + [("Long put", [leg(1, "P", K)]) for K in puts]
            + [("Short put", [leg(-1, "P", K)]) for K in puts]
            + [("Long strangle" if i else "Long straddle", [leg(1, "C", c), leg(1, "P", p)]) for i, (c, p) in enumerate(zip(calls, puts))])


def payoff(legs, S):
    """$ per lot for each stock price S on the last day: in-the-money legs are traded out (fee + half their opening spread)."""
    tot = 0.0
    for q, kind, K, bid, ask, *_ in legs:
        x = np.maximum(S - K if kind == "C" else K - S, 0)
        tot = tot + 100 * q * x - (x > 0) * (FEE + 50 * (ask - bid)) * abs(q)
    return tot


def outcomes(legs, vol, z):
    """payoff() for every past move, rescaled to `vol` and centred on the forward (no view on direction)."""
    F, T = legs[0][5:7]
    S = np.exp(z[min(z, key=lambda h: abs(h - T * 252))] * vol * math.sqrt(T))
    return payoff(legs, S * F / S.mean())


def kelly(pl, equity):
    """Lots that maximize expected log growth for the $ P/L outcomes of one lot (0 without an edge)."""
    if pl.mean() <= 0:
        return 0.0
    if pl.min() >= 0:
        return math.inf
    lo, hi = 0.0, equity / -pl.min()
    for _ in range(50):
        n = (lo + hi) / 2
        lo, hi = (n, hi) if (pl / (equity + n * pl)).mean() > 0 else (lo, n)
    return lo


def assess(legs, vol, z, equity, room, risk, cash):
    """(trade figures or None, reason). risk is the news risk, None when news are not used (the replay)."""
    if any((l[7] or 0) < MIN_OI for l in legs):
        return None, "open interest too low"
    if any(l[0] < 0 and l[3] < MIN_BID for l in legs):
        return None, "premium too small to sell"
    cost = 100 * sum(l[0] * (l[4] if l[0] > 0 else l[3]) for l in legs) + FEE * sum(abs(l[0]) for l in legs)
    need = cost + 100 * sum(l[2] for l in legs if l[0] < 0)  # a sold put ties up the money to buy the stock at its strike
    if need > cash:
        return None, "not enough cash"
    if cost > min(MAX_LOSS * equity, room):
        return None, "one lot costs more than the limit per trade"
    pl = outcomes(legs, vol, z) - cost
    low, high = (outcomes(legs, vol * k, z).mean() - cost for k in (1 - ERROR, 1 + ERROR))
    if min(pl.mean(), low, high) <= 0:
        return None, "no edge that survives the forecast error"
    short = high <= low
    if not short and risk == "low":
        return None, "long volatility without a catalyst"
    if short and risk == "high":
        return None, "short volatility with high news risk"
    worst = max(cost - min(pl.min() + cost, payoff(legs, legs[0][5] * np.array([1 - STRESS, 1 + STRESS])).min()), 1.0)
    part = 0.5 if short and risk == "medium" else 1
    full = kelly(pl, equity)
    if full < 1:
        return None, "edge too small: one lot is already more than full Kelly"
    lots = int(min(max(part * KELLY * full, 1), part * min(MAX_LOSS * equity, room) / worst, cash / need))
    if lots < 1:
        return None, "edge, but one lot is too large for the account"
    return {"lots": lots, "cost": cost, "ev": pl.mean(), "win": (pl > 0).mean(), "worst": worst,
            "growth": np.log1p(np.maximum(lots * pl / equity, -0.99)).mean()}, "trade"


def closing_value(legs, surf):
    """$ per lot received for closing now: longs sold at the bid, shorts bought at the ask."""
    tot = 0.0
    for q, kind, K, *_ in legs:
        if (kind, K) in surf["quotes"]:
            px = surf["quotes"][kind, K][0 if q > 0 else 1]
        else:  # not quoted on both sides: a long is worth nothing, a short its value at the ATM volatility
            px = 0.0 if q > 0 else sa.b76(surf["F"], K, surf["atm"]["mid"] or 0, surf["T"], kind == "C")
        tot += 100 * q * px
    return tot


# --------------------------------------------------------------------------
# One step
# --------------------------------------------------------------------------

def new_account():
    return {"cash": START, "equity": START, "peak": START, "open": [], "closed": [], "updated": None, "notes": []}


def _finish(acct, p, value, when, how):
    acct["cash"] += p["lots"] * value
    acct["open"].remove(p)
    acct["closed"].append({**p, "closed": f"{when:%Y-%m-%d %H:%M}", "how": how, "pnl": p["lots"] * (value - p["cost"])})
    return f"{p['bank']}: {how} {p['name']} {p['expiry']} x{p['lots']}, P/L {p['lots'] * (value - p['cost']):+,.0f} $"


def step(acct, when, surfs, forecast, earnings, news_risk, last_price):
    """Settle, manage and open at `when`. surfs {bank: {expiry: surface}}; forecast is vf.current()'s result; earnings
    {bank: sa.earnings()}; news_risk {bank: risk} or None when news are not used; last_price(bank, day) -> price or None."""
    (vols, z), notes = forecast, []
    for p in list(acct["open"]):
        b, e = p["bank"], date.fromisoformat(p["expiry"])
        if when.date() > e or (when.date() == e and when.time() >= dtime(16)):
            S = last_price(b, e)
            if S is None:
                notes.append(f"{b}: {p['name']} {e} has expired but there is no price for that day yet")
                continue
            notes.append(_finish(acct, p, float(payoff(p["legs"], S)), when, "settled"))
            continue
        if when.date() == e:
            continue  # its last day: left to expire
        s = surfs.get(b, {}).get(e)
        if s is None:
            notes.append(f"{b}: no quotes for the open {p['name']} {e}, left as it is")
            continue
        p["mark"] = closing_value(p["legs"], s)
        out = p["mark"] - FEE * sum(abs(l[0]) for l in p["legs"])
        if sa._spans(earnings.get(b), e):
            notes.append(_finish(acct, p, out, when, "closed before earnings:"))
        elif b in vols and outcomes([(*l, s["F"], s["T"]) for l in p["legs"]],
                                    vf.vol_for(vols[b], s["T"] * 252, when.date()), z).mean() < out:
            notes.append(_finish(acct, p, out, when, "closed, edge gone:"))
        elif news_risk and news_risk.get(b) == "high":
            notes.append(f"{b}: high news risk on the open {p['name']} {e}, look at it")
    acct["equity"] = acct["cash"] + sum(p["lots"] * p["mark"] for p in acct["open"])
    acct["peak"] = max(acct["peak"], acct["equity"])

    equity, stopped = acct["equity"], acct["equity"] < (1 - MAX_DRAWDOWN) * acct["peak"]
    if stopped:
        notes.append(f"No new trades: the account is more than {MAX_DRAWDOWN:.0%} below its peak")
    found = []
    week = lambda d: d.isocalendar()[:2]
    left = PER_WEEK(equity) - sum(week(date.fromisoformat(p["opened"][:10])) == week(when) for p in acct["open"] + acct["closed"])
    if left <= 0:
        notes.append("No new trades: this week's limit is reached")
    room = MAX_TOTAL * equity - sum(p["lots"] * p["worst"] for p in acct["open"])
    cash = acct["cash"] - 100 * sum(p["lots"] * l[2] for p in acct["open"] for l in p["legs"] if l[0] < 0)
    for b in TICKERS:
        if stopped or left <= 0 or b not in surfs or any(p["bank"] == b for p in acct["open"]):
            continue
        E = earnings.get(b)
        if b not in vols or not E or (news_risk is not None and b not in news_risk):
            notes.append(f"{b}: no trade, " + ("no volatility forecast" if b not in vols else "earnings date unknown" if not E
                                               else "today's news could not be read"))
            continue
        best, why = None, Counter()
        for e, s in surfs[b].items():
            if not EXPIRY[0] <= sa.sessions_between(when.date(), e) <= EXPIRY[1] or sa._spans(E, e):
                continue
            vol = vf.vol_for(vols[b], s["T"] * 252, when.date())
            for name, legs in trades(s):
                t, reason = assess(legs, vol, z, equity, room, news_risk and news_risk[b], cash)
                why[reason] += 1
                if t and (best is None or t["growth"] > best["growth"]):
                    best = {"bank": b, "name": name, "expiry": str(e), "opened": f"{when:%Y-%m-%d %H:%M}",
                            "legs": [list(l[:5]) for l in legs], "iv": s["atm"]["mid"], "vol": vol,
                            **{k: float(x) if k != "lots" else x for k, x in t.items()}}
                    best["mark"] = closing_value(best["legs"], s)
        if best:
            found.append(best)
        else:
            notes.append(f"{b}: no trade" + (f" ({why.most_common(1)[0][0]})" if why else " (no expiry in range before earnings)"))
    found.sort(key=lambda p: -p["growth"])
    for p in found[:1]:  # room and cash were checked for one trade
        acct["cash"] -= p["lots"] * p["cost"]
        acct["open"].append(p)
        notes.append(f"{p['bank']}: opened {p['name']} {p['expiry']} x{p['lots']}, IV {p['iv']:.1%} against forecast "
                     f"{p['vol']:.1%}, EV {p['lots'] * p['ev']:+,.0f} $, worst {-p['lots'] * p['worst']:,.0f} $")
    notes += [f"{p['bank']}: {p['name']} {p['expiry']} also has an edge, but only the best trade is opened" for p in found[1:]]
    acct["equity"] = acct["cash"] + sum(p["lots"] * p["mark"] for p in acct["open"])
    acct["updated"], acct["notes"] = f"{when:%Y-%m-%d %H:%M}", notes
    return notes


def earnings_on(day):
    cache = sa._load_cache()
    return {b: sa.earnings((cache.get(b) or {}).get("fields"), day) for b in TICKERS}


def price_lookup(prices):
    """last_price() for step(): the day's last collected price, else the close in the price history."""
    def last_price(bank, day):
        pts = [p for t, p in prices[bank] if t.date() == day]
        return pts[-1] if pts else vf.history(bank, str(day - timedelta(days=5))).close.get(day)
    return last_price


# --------------------------------------------------------------------------
# Live step and replay
# --------------------------------------------------------------------------

def _prices(args):
    return vf.collected_prices(*args)


def live():
    now = datetime.now(NY)
    until = now - timedelta(minutes=1)  # a snapshot still being written is not used
    start = [datetime.combine(vf.history(b, "2026-01-01").index[-1], dtime(0), NY) for b in TICKERS]
    with Pool(4) as pool:
        prices = dict(zip(TICKERS, pool.map(_prices, [(b, s, until) for b, s in zip(TICKERS, start)])))
    fresh = {b: pts[-1][0] for b, pts in prices.items() if pts and now - pts[-1][0] < FRESH}
    try:
        with open(ACCOUNT) as f:
            acct = json.load(f)
    except FileNotFoundError:
        acct = new_account()
    surfs = {b: chains(b, [t])[t] for b, t in fresh.items()}
    risk = {b: a["risk"] for b, a in news.today().items()} if fresh else {}
    print(f"{now:%Y-%m-%d %H:%M} New York" + ("" if fresh else ": no snapshot from the last 25 minutes, only expired trades are settled"))
    for n in step(acct, now, surfs, vf.current(until, prices)["model"], earnings_on(now.date()), risk, price_lookup(prices)):
        print(" ", n)
    print(f"  equity {acct['equity']:,.0f} $, {len(acct['open'])} open, {len(acct['closed'])} closed")
    with open(ACCOUNT + ".tmp", "w") as f:
        json.dump(acct, f, indent=1)
    os.replace(ACCOUNT + ".tmp", ACCOUNT)


def _replay_bank(bank):
    pts = vf.collected_prices(bank, datetime(2026, 10, 1, tzinfo=NY), datetime.now(NY) - timedelta(minutes=1))
    last = {t.date(): t for t, _ in pts if t.time() <= DECIDE}
    return pts, chains(bank, list(last.values()))


def replay():
    with Pool(4) as pool:
        got = dict(zip(TICKERS, pool.map(_replay_bank, TICKERS)))
        prices = {b: g[0] for b, g in got.items()}
        days = {}
        for b, (_, ch) in got.items():
            for t, s in ch.items():
                days.setdefault(t.date(), {})[b] = (t, s)
        whens = [max(t for t, _ in days[d].values()) for d in sorted(days)]
        fcs = pool.starmap(vf.current, [(w, prices) for w in whens], chunksize=1)
    print(f"{len(whens)} sessions, {sum(1 for f in fcs if f['model'][0])} with a forecast, {START:,} $, "
          f"{FEE:.2f} $ per contract. This is a small sample of related stocks.\n"
          "Bought options are taken without the news catalyst that the live run asks for")
    for name in vf.MODELS:
        acct, curve = new_account(), [START]
        print(f"\n{name}")
        for w, fc in zip(whens, fcs):
            notes = step(acct, w, {b: s for b, (_, s) in days[w.date()].items()}, fc[name], earnings_on(w.date()), None, price_lookup(prices))
            curve.append(acct["equity"])
            for n in notes:
                if ": opened" in n or "P/L" in n:
                    print(f"  {w:%m-%d}", n)
        print(f"  equity {acct['equity']:,.0f} $ (lowest {min(curve):,.0f}), {len(acct['closed'])} trades closed, {len(acct['open'])} open")
    compare(whens, fcs, days, prices)


def compare(whens, fcs, days, prices, h=5):
    """Whose volatility was closer to what the stock did over the next h sessions: the options' or the models'?"""
    rows = []
    for b in TICKERS:
        hist = vf.history(b)
        v = vf.add_sessions(hist, prices[b])["var"]
        for w, fc in zip(whens, fcs):
            nxt = v[v.index > w.date()].iloc[:h]
            s = days[w.date()].get(b)
            ivs = {e: x["atm"]["mid"] for e, x in s[1].items() if x["atm"]["mid"] and x["T"] * 252 >= 3} if s else {}
            if b in fc["model"][0] and len(nxt) == h and ivs and nxt.index[-1] < whens[-1].date():
                e = min(ivs, key=lambda e: abs(s[1][e]["T"] * 252 - h))
                rows.append((math.sqrt(252 * nxt.mean()), ivs[e], *(vf.vol_for(fc[m][0][b], h, w.date()) for m in vf.MODELS)))
    if rows:
        real, *others = 100 * np.array(rows).T
        print(f"\nNext {h} sessions, {len(rows)} overlapping bank-days (volatility points): realized {real.mean():.1f} on average")
        for name, x in zip(("options (ATM IV)", *vf.MODELS), others):
            print(f"  {name:17s} mean {x.mean():.1f}, error {np.sqrt(((x - real) ** 2).mean()):.1f}, correlation {np.corrcoef(x, real)[0, 1]:+.2f}")


if __name__ == "__main__":
    replay() if sys.argv[1:] == ["replay"] else live() if not sys.argv[1:] else sys.exit(__doc__)
