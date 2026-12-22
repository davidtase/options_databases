"""Offline self-check for strategy_app.py: .venv/bin/python test_strategy_app.py prints ok. No network."""
import contextlib, io, json, math, os, sqlite3, tempfile
from datetime import date, datetime, timedelta, timezone

import strategy_app as sa

close = lambda a, b, tol=1e-9: abs(a - b) <= tol

# 1. Black-76 vs the digest's Table 7.1 (1y, F=100, 30% vol; mu = 10% subjective drift), parity
for K, bsm, subj in ((100, 11.92, 18.49), (120, 5.44, 9.51)):
    assert close(sa.b76(100, K, .3, 1, True), bsm, .005) and close(sa.b76(100, K, .3, 1, True, .1), subj, .005), K
    assert close(sa.b76(100, K, .3, 1, True) - sa.b76(100, K, .3, 1, False), 100 - K)

# 2. IV round trip, below intrinsic, put delta
for K, call in ((90, True), (110, False), (120, True)):
    assert close(sa.implied_vol(sa.b76(100, K, .37, .25, call), 100, K, .25, call), .37, 1e-6)
assert sa.implied_vol(9.9, 110, 100, .25, True) is None and sa.implied_vol(1, 100, 105, .25, False) is None
assert close(sa.delta(100, 95, .3, .5, False), sa.delta(100, 95, .3, .5, True) - 1)

# 3. Synthetic chain at 30% vol, bid/ask = model -/+ 0.05
T = 30 / 252
chain = []
for K in [60 + 2.5 * i for i in range(33)]:
    for kind in "CP":
        m = sa.b76(100, K, .3, T, kind == "C")
        if m > .05:
            chain.append((K, kind, m - .05, m + .05, 100))
surf = sa.surface(chain, T)
assert surf["K0"] == 100 and close(surf["F"], 100, 1e-9) and close(surf["atm"]["mid"], .3, 1e-6)
assert all(close(o["iv"], .3, 1e-5) for o in surf["opts"])
# only far strikes two-sided (C 2026-12-11 on 2026-11-02): no fake "ATM" straddle
far = [r for r in chain if r[0] in (85, 115) or (r[0] in (95, 100, 105) and r[1] == "C")]
assert sa.surface(far, T) is None
rows = {n: legs for n, legs, _ in sa.structures(surf, T)}
assert sa.ev(rows["Short straddle"], .2) > 0 > sa.ev(rows["Long straddle"], .2)
assert close(sa.ev(rows["Short straddle"], .3), -10, 1e-6) and close(sa.ev(rows["Long straddle"], .3), -10, 1e-6)

# 4. max_loss: condor = width - credit, naked short call unlimited, long straddle = premium
condor = [(-1, "P", 95, 2, 2.1, 100, T), (-1, "C", 105, 2, 2.1, 100, T), (1, "P", 90, .9, 1, 100, T), (1, "C", 110, .9, 1, 100, T)]
assert close(sa.max_loss(condor), (5 - 2) * 100, 1e-6)
assert sa.max_loss([(-1, "C", 100, 5, 5.1, 100, T)]) == math.inf
assert close(sa.max_loss([(1, "C", 100, 4, 4.2, 100, T), (1, "P", 100, 4, 4.2, 100, T)]), 840, 1e-6)

# 5. realized_vol: +-x every 4 min on two sessions (Thu 15:57 -> Fri 09:45 night y)
def series(x, y, k0):
    out, p = [], 100.0
    for d, first in ((29, 0), (30, k0)):
        t0 = datetime(2026, 10, d, 9, 45, tzinfo=sa.NY)
        for k in range(first, 94):  # 09:45 + 4k min, last 15:57
            p *= math.exp(y if k == first else x if k % 2 else -x) if out else 1
            out.append(((t0 + timedelta(minutes=4 * k)).astimezone(timezone.utc).isoformat(), p))
    return out
x, y = .001, .01
r = sa.realized_vol(series(x, y, 0))
assert r["n_nights"] == 1 and r["n_intraday"] == 186 and close(r["rv"], math.sqrt(252 * (x * x * 375 / 4 + y * y)), 1e-9), r
r = sa.realized_vol(series(x, y, 4))  # day 2 starts 10:01: the gap is not a clean night
assert r["n_nights"] == 0 and r["overnight"] is None and close(r["rv"], math.sqrt(252 * x * x * 375 / 4), 1e-9), r

# 6. Finviz parsing (markup copied from a real BAC page), fnum, earnings year inference
TD = ('<td class="snapshot-td2 cursor-pointer max-xl:w-[4%] xl:w-px" align="left" data-boxover-html="x"><div class="snapshot-td-label">{}</div></td>'
      '<td class="snapshot-td2 max-xl:w-[8%] xl:w-full xl:max-w-0" align="left" style=""><div class="snapshot-td-content"><b>{}</b></div></td>')
EARN = ('<td class="snapshot-td2 cursor-pointer max-xl:w-[4%] xl:w-px" align="left" data-boxover-html="Earnings date&lt;br&gt;&lt;br&gt;BMO = Before Market Open&lt;br&gt;AMC = After Market Close"><div class="snapshot-td-label"><a href="stock?t=BAC&ta=1&p=d&ty=ea" class="hover:underline">Earnings</a></div></td>'
        '<td class="snapshot-td2 max-xl:w-[8%] xl:w-full xl:max-w-0" align="left" style=""><div class="snapshot-td-content"><a href="stock?t=BAC&ta=1&p=d&ty=ea" class="hover:underline"><b><small class="text-2xs">{}</small></b></a></div></td>')
PAGE = "<tr>" + TD.format("Market Cap", "346.83B") + EARN.format("Oct 14 BMO") + TD.format("Price", "50.10") + "</tr><tr>" + \
       TD.format("ATR (14)", "1.11") + TD.format("Volatility", '<small class="text-2xs">1.88% 1.98%</small>') + "</tr>"
f = sa.parse_finviz(PAGE)
assert f == {"Market Cap": "346.83B", "Earnings": "Oct 14 BMO", "Price": "50.10", "ATR (14)": "1.11", "Volatility": "1.88% 1.98%"}, f
assert sa.parse_finviz(TD.format("ATR (14)", "1.11")) is None
assert close(sa.fnum("346.83B"), 3.4683e11, 1) and sa.fnum("10.73%") == 10.73 and sa.fnum("1,234") == 1234 and sa.fnum("-") is None and sa.fnum(None) is None
nov2 = date(2026, 11, 2)
e = sa.earnings(f, nov2)
assert e["last"] == date(2026, 10, 14) and not e["confirmed"] and e["timing"] == "BMO" and e["next"] > nov2
e = sa.earnings({"Earnings": "Jan 14 AMC"}, nov2)
assert e["next"] == date(2027, 1, 14) and e["last"] is None and e["confirmed"]
assert sa.earnings({}, nov2) is None
# report day rule: BMO on D is out by D's open; AMC on D comes after D's close, so an expiry on D doesn't span it
e = sa.earnings({"Earnings": "Nov 2 BMO"}, nov2)
assert e["last"] == nov2 and e["next"] > nov2 and not e["confirmed"], e
e = sa.earnings({"Earnings": "Nov 2 AMC"}, nov2)
assert e["next"] == nov2 and e["confirmed"] and e["to"] == 0, e
fri = date(2026, 11, 6)
assert not sa._spans({"next": fri, "timing": "AMC"}, fri) and sa._spans({"next": fri, "timing": "BMO"}, fri)
assert sa._spans({"next": fri, "timing": "AMC"}, fri + timedelta(7)) and not sa._spans(None, fri)
assert close(sa.range_vol(1.98), .0198 / math.sqrt(8 / math.pi) * math.sqrt(252)) and sa.range_vol(None) is None

# 7. Finviz rate limit, fully faked
class Resp:
    def __init__(self, code, text): self.status_code, self.text = code, text
tmp = tempfile.mkdtemp()
saved = sa.CACHE, sa._fetch, sa.time.sleep
calls, sleeps = [], []
sa.CACHE, sa.time.sleep = os.path.join(tmp, "cache.json"), sleeps.append
try:
    with contextlib.redirect_stderr(io.StringIO()):
        sa._fetch = lambda b: calls.append(b) or Resp(200, PAGE)
        sa.refresh_finviz(nov2); sa.refresh_finviz(nov2)
        assert calls == sa.TICKERS and len(sleeps) == len(sa.TICKERS) - 1, (calls, sleeps)
        assert all(json.load(open(sa.CACHE))[b]["fields"]["Price"] == "50.10" for b in sa.TICKERS)

        def boom(b):
            calls.append(b); raise OSError("down")
        sa._fetch = boom
        c = sa.refresh_finviz(nov2 + timedelta(1))  # must not raise; attempts recorded, old fields kept
        assert len(calls) == 2 * len(sa.TICKERS) and all(c[b]["attempted"] == "2026-11-03" and c[b]["fields"]["Price"] == "50.10" for b in sa.TICKERS)
        sa.refresh_finviz(nov2 + timedelta(1))
        assert len(calls) == 2 * len(sa.TICKERS)

        sa._fetch = lambda b: calls.append(b) or Resp(503, "")
        c = sa.refresh_finviz(nov2 + timedelta(2))
        assert len(calls) == 3 * len(sa.TICKERS) and all(c[b]["fields"]["Price"] == "50.10" for b in sa.TICKERS)
        assert json.load(open(sa.CACHE)) == c
finally:
    sa.CACHE, sa._fetch, sa.time.sleep = saved

# 8. Read-only data access
db = os.path.join(tmp, "t.db")
sqlite3.connect(db).execute("CREATE TABLE t (x)").connection.commit()
try:
    sa.connect_ro(db).execute("INSERT INTO t VALUES (1)")
    raise AssertionError("INSERT on a read-only connection succeeded")
except sqlite3.OperationalError:
    pass
assert open(sa.__file__).read().count("sqlite3.connect(") == 1
orig, opened = sqlite3.connect, []

def ro_only(p, *a, **k):
    assert "mode=ro" in p and k.get("uri") is True, (p, k)
    opened.append(p)
    return orig(p, *a, **k)
sqlite3.connect = ro_only
try:
    data, ser, _ = sa.load_bank("BAC", datetime.now(sa.NY).date())
finally:
    sqlite3.connect = orig
assert opened and data and ser

print("ok")
