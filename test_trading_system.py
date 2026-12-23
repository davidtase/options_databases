"""Offline self-check for the trading system: .venv/bin/python test_trading_system.py prints ok. No network, no Claude call."""
import json, math, os, subprocess, tempfile
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

import news
import strategy_app as sa
import trading_system as ts
import update_history as uh
import vol_forecast as vf

close = lambda a, b, tol=1e-9: abs(a - b) <= tol
rng = np.random.default_rng(1)

# 1. Forecasts: nothing depends on later sessions, and a constant variance is forecast as itself
x = np.zeros((1600, 2))
for t in range(1, len(x)):
    x[t] = 0.95 * x[t - 1] + rng.normal(0, 0.3, 2)
v = 2e-4 * np.exp(x + rng.normal(0, 0.8, x.shape))
f = vf.forecasts(v)
changed = v.copy()
changed[1500:] *= 9
g = vf.forecasts(changed)
for k in f:
    assert np.isfinite(f[k][1400:]).all(), k
    assert np.allclose(f[k][:1500], g[k][:1500], rtol=1e-12, atol=0, equal_nan=True) and not np.allclose(f[k][1500:], g[k][1500:]), k
assert np.allclose(vf.kalman_forecast(np.full((60, 1), 2e-4))[-1], 2e-4)
assert np.allclose(vf.garch_forecast(np.full((300, 1), 2e-4))[-1], 2e-4)
y = np.array(vf.future_mean(v, 5))
assert close(y[10, 0], v[11:16, 0].mean(), 1e-15) and np.isnan(y[-5:]).all() and np.isfinite(y[-6]).all()
curve, spring, dec23 = {5: .2, 10: .3, 21: .4}, date(2026, 3, 2), date(2026, 12, 23)
assert close(vf.vol_for(curve, 5, spring), .2) and close(vf.vol_for(curve, 60, spring), .4)
# Dec 24 (half session), 28, 29, 30, 31 are quiet
assert close(vf.vol_for(curve, 5, dec23), .2 * math.sqrt((.35 + 4 * .55) / 5)) and vf.weight(date(2026, 11, 27)) < 1 == vf.weight(date(2026, 11, 20))

# 2. Collected sessions: +-0.1% every 4 minutes after a 1% gap; a session with 3 snapshots is skipped; today is scaled up
def session(d, n, start=100.0):
    t0 = datetime.combine(d, vf.dtime(9, 45), vf.NY)
    return [(t0 + timedelta(minutes=4 * k), start * math.exp(.001 * (k % 2))) for k in range(n)]
hist = pd.DataFrame({"var": [2e-4], "close": [100 / math.exp(.01)]}, index=[date(2026, 12, 14)])
d = vf.add_sessions(hist, session(date(2026, 12, 15), 98))
assert close(d["var"].iloc[-1], .01 ** 2 + 97e-6, 1e-12) and d.index[-1] == date(2026, 12, 15)
d = vf.add_sessions(hist, session(date(2026, 12, 15), 98) + session(date(2026, 12, 16), 3) + session(date(2026, 12, 17), 48))
assert list(d.index) == [date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 17)]
assert close(d["var"].iloc[-1], .001 ** 2 / 2 + 47e-6 * 375 / 188, 1e-12), d  # -0.1% over two nights + the session so far
assert vf.recent_enough(vf.sessions(date(2026, 8, 3), date(2026, 12, 21)), date(2026, 12, 22))
assert not vf.recent_enough([date(2026, 4, 2)] * 40, date(2026, 12, 22))

# 3. Simulated value: no view on direction, and normal moves give Black-76
T, z = 10 / 252, {h: np.quantile(rng.normal(size=400_000), (np.arange(4000) + .5) / 4000) for h in vf.H}
C, P = (1, "C", 100, 0, 0, 100, T, 99), (1, "P", 100, 0, 0, 100, T, 99)
fee, ts.FEE = ts.FEE, 0
assert close(ts.outcomes([C, (-1, *P[1:])], .3, z).mean(), 0, 1e-9)
assert close(ts.outcomes([C, P], .3, z).mean(), 100 * (sa.b76(100, 100, .3, T, True) + sa.b76(100, 100, .3, T, False)), 3)
ts.FEE = fee
# on the last day an in-the-money leg pays the fee and half its spread, the other expires for free
assert close(ts.payoff([(1, "C", 100, 4, 4.2), (1, "P", 100, 4, 4.2)], 103.0), 300 - fee - 10, 1e-9)

# 4. Kelly: a 60/40 even-money bet is 20% of equity; no edge, no size; negative skew lowers it for the same mean and variance
assert close(ts.kelly(np.array([100.] * 6 + [-100.] * 4), 10_000), 20, 1e-6) and ts.kelly(np.array([1., -2.]), 1e4) == 0
s = rng.exponential(size=100_000)
s = (s - s.mean()) / s.std()
assert ts.kelly(100 * (.1 - s), 1e4) < ts.kelly(100 * (.1 + s), 1e4)

# 5. News may only reduce trading. Put sold at 40% IV with a 25% forecast
def surface(iv, T=T, half=.02):
    q = [(K, k, max(sa.b76(100, K, iv, T, k == "C") - half, .01), sa.b76(100, K, iv, T, k == "C") + half, 500) for K in range(70, 131) for k in "CP"]
    return sa.surface(q, T)
first = lambda s, name: next(l for n, l in ts.trades(s) if n == name)
put = first(surface(.4), "Short put")
size = lambda risk, legs=put, vol=.25, eq=1e6, cash=1e9: ts.assess(legs, vol, z, eq, 1e9, risk, cash)[0]
assert size("low")["lots"] == size(None)["lots"] > 1 and size("high") is None
assert size("medium")["lots"] in (size("low")["lots"] // 2, size("low")["lots"] // 2 + 1)
assert size("low")["lots"] * size("low")["worst"] <= ts.MAX_LOSS * 1e6
assert size("low", vol=.39) is None, "an edge within the forecast error is no edge"
assert size("low", cash=20_000)["lots"] == 2 and size("low", cash=9_000) is None, "a sold put is covered with cash"
straddle = first(surface(.2), "Long straddle")
assert [l[2] for l in straddle] == [100, 100]
assert size("low", straddle, .35) is None and size(None, straddle, .35)["lots"] == size("medium", straddle, .35)["lots"] > 0
assert ts.assess([(*l[:7], 3) for l in put], .25, z, 1e6, 1e9, "low", 1e9)[0] is None  # thin
assert {n for n, l in ts.trades(surface(.2)) if any(q < 0 for q, *_ in l)} == {"Short put"}, "nothing else is sold"
# strikes beyond every past move: the simulation shows no loss, the stress move does (this once sold 2015 lots at a penny)
far = lambda bid: [(-1, "P", 75, bid, bid + .01, 100, T, 99), (-1, "C", 125, bid, bid + .01, 100, T, 99)]
assert ts.outcomes(far(.1), .15, z).min() == 0 and size("low", far(.01), .15) is None
t = size("low", far(.1), .15)
assert close(t["worst"], 500 - 20 + 3 * ts.FEE + .5, 1e-6) and t["lots"] <= ts.MAX_LOSS * 1e6 / t["worst"]

assert ts.chains("no folder yet", []) == {}

# 6. One account through a trade's life. With $10,000, so that a straddle fits
start, ts.START, per_week = ts.START, 10_000, ts.PER_WEEK
ts.PER_WEEK = lambda equity: per_week(equity / 10)
now, exp = datetime(2026, 12, 7, 15, 0, tzinfo=vf.NY), date(2026, 12, 21)
E = {b: {"next": date(2027, 1, 13), "timing": "BMO"} for b in vf.TICKERS}
fc = ({"BAC": {5: .35, 10: .35, 21: .35}}, z)
no_price = lambda b, d: None
a = ts.new_account()
assert "today's news could not be read" in " ".join(ts.step(a, now, {"BAC": {exp: surface(.2)}}, fc, E, {}, no_price)) and not a["open"]
ts.step(a, now, {"BAC": {exp: surface(.2)}}, fc, {}, {"BAC": "medium"}, no_price)
assert not a["open"], "earnings date unknown"
ts.step(a, now, {"BAC": {exp: surface(.2)}}, fc, E, {"BAC": "low"}, no_price)
assert not a["open"], "no catalyst"
ts.step(a, now, {"BAC": {exp: surface(.2)}}, fc, {"BAC": {"next": date(2026, 12, 18), "timing": "BMO"}}, {"BAC": "medium"}, no_price)
assert not a["open"], "spans earnings"
ts.step(a, now, {"BAC": {exp: surface(.2)}}, fc, E, {"BAC": "medium"}, no_price)
p = a["open"][0]
assert close(a["cash"], ts.START - p["lots"] * p["cost"]) and a["equity"] < ts.START and p["lots"] * p["worst"] <= ts.MAX_LOSS * ts.START
json.loads(json.dumps(a))
b = json.loads(json.dumps(a))
ts.step(b, now + timedelta(1), {"BAC": {exp: surface(.2)}}, fc, E, {"BAC": "medium"}, no_price)
assert len(b["open"]) == 1, "still wanted, so still held; one trade per bank"
ts.step(b, now + timedelta(2), {"BAC": {exp: surface(.6)}}, fc, E, {"BAC": "medium"}, no_price)
assert not b["open"] and b["closed"][0]["how"].startswith("closed, edge gone") and b["closed"][0]["pnl"] > 0
after = datetime(2026, 12, 22, 12, 0, tzinfo=vf.NY)
ts.step(a, after, {}, fc, E, {}, no_price)
assert len(a["open"]) == 1, "no settlement without a price"
ts.step(a, after, {}, fc, E, {}, lambda b, d: 100.0 if d == exp else None)
value = float(ts.payoff(p["legs"], 100.0))
assert not a["open"] and close(a["equity"], ts.START + p["lots"] * (value - p["cost"]), 1e-6) and close(a["closed"][0]["pnl"], a["equity"] - ts.START, 1e-6)
two, risk2 = {"BAC": {exp: surface(.2)}, "WFC": {exp: surface(.18)}}, {"BAC": "medium", "WFC": "medium"}
c = ts.new_account()
said = " ".join(ts.step(c, now, two, ({k: fc[0]["BAC"] for k in two}, z), E, risk2, no_price))
assert [q["bank"] for q in c["open"]] == ["WFC"] and "only the best trade is opened" in said, said
ts.step(c, now + timedelta(4), two, ({k: fc[0]["BAC"] for k in two}, z), E, risk2, no_price)
assert len(c["open"]) == 1, "Friday of the same week"
ts.step(c, now + timedelta(7), two, ({k: fc[0]["BAC"] for k in two}, z), E, risk2, no_price)
assert len(c["open"]) == 2 and per_week(1999) == 1 and per_week(2000) == 2
a["cash"] = .65 * a["peak"]
assert "No new trades" in " ".join(ts.step(a, now, {"BAC": {exp: surface(.2)}}, fc, E, {"BAC": "medium"}, no_price)) and not a["open"]

a, ts.START, ts.PER_WEEK = None, start, per_week
c = ts.new_account()
ts.step(c, now, {"BAC": {exp: surface(.2)}}, fc, E, {"BAC": "medium"}, no_price)
p = c["open"][0]
assert p["lots"] * p["worst"] <= ts.MAX_LOSS * ts.START and all(l[0] > 0 for l in p["legs"])
c = ts.new_account()
said = " ".join(ts.step(c, now, {"BAC": {exp: surface(.6)}}, fc, E, {"BAC": "medium"}, no_price))
assert not c["open"], "options are dear, but $1,000 can't cover a put on a $100 stock"

# 7. News: feed parsing, answer check, and a call that uses Sonnet 5.5, medium effort, no tools and no API key
item = "<item><title>{}</title><pubDate>{}</pubDate><source url='u'>S</source></item>"
xml = "<rss><channel>" + item.format("old", "Mon, 21 Dec 2026 10:00:00 GMT") + item.format("A &amp; B", "Tue, 22 Dec 2026 10:00:00 GMT") + "</channel></rss>"
items = news.parse_rss(xml)
assert [(i["n"], i["title"], i["date"]) for i in items] == [(0, "A & B", "2026-12-22"), (1, "old", "2026-12-21")]
answer = {"risk": "low", "catalyst": "", "why": "w", "headlines": [1, 7]}
assert news.check(answer, items)["headlines"] == ["old"]
for bad in (None, {}, {**answer, "risk": "none"}):
    try:
        news.check(bad, items)
    except ValueError:
        continue
    raise AssertionError(bad)
seen, run = {}, subprocess.run
def fake(cmd, **k):
    seen.update(cmd=cmd, **k)
    return subprocess.CompletedProcess(cmd, 0, json.dumps({"structured_output": answer}), "")
subprocess.run, os.environ["ANTHROPIC_API_KEY"] = fake, "x"
try:
    assert news.ask("BAC", items)["risk"] == "low"
finally:
    subprocess.run = run
    del os.environ["ANTHROPIC_API_KEY"]
arg = lambda name: seen["cmd"][seen["cmd"].index(name) + 1]
assert (arg("--model"), arg("--effort"), arg("--tools")) == ("claude-sonnet-5-5", "medium", "") and "ANTHROPIC_API_KEY" not in seen["env"]

# 8. Price update: only finished sessions after the last stored one, and only if the prices line up with it
ix = pd.date_range("2026-12-17", periods=4, freq="B", tz="America/New_York")
bars = pd.DataFrame({"Close": [50., 51., 52., 53.]}, index=ix)
noon = datetime(2026, 12, 22, 12, 0, tzinfo=vf.NY)
assert list(uh.missing_rows(bars, ix[0], 50.0, noon).index) == list(ix[1:3])
assert len(uh.missing_rows(bars, ix[0], 50.0, noon.replace(hour=17))) == 3
assert isinstance(uh.missing_rows(bars, ix[0], 100.0, noon), str) and isinstance(uh.missing_rows(bars[1:], ix[0], 50.0, noon), str)

# 9. The page: the model's forecast is used per expiry, and account and news texts are escaped
saved, old = (sa.ACCOUNT, news.load, vf.current), tempfile.mkdtemp()
b["notes"], sa.ACCOUNT = ["<script>x"], os.path.join(old, "a.json")
json.dump(b, open(sa.ACCOUNT, "w"))
news.load = lambda: {"BAC": {"day": "d", "risk": "low", "catalyst": "<b>c", "why": "w"}}
model, today = {5: .211, 10: .222, 21: .233}, datetime.now(vf.NY).date()
vf.current = lambda until=None, prices=None: {"model": ({k: model for k in vf.TICKERS}, z)}
try:
    page = sa.build_page("vol_JPM=44")
finally:
    sa.ACCOUNT, news.load, vf.current = saved
assert page.count(" / ".join(sa.pct(vf.vol_for(model, h, today)) for h in vf.H) + " (5 / 10 / 21 sessions)") == len(vf.TICKERS) - 1 and "44.0% (override)" in page
assert "&lt;script&gt;x" in page and "<script>" not in page and "&lt;b&gt;c" in page and "Closed paper trades" in page

print("ok")
