# Experiments

What was tried, what it showed, and what was decided. Failed attempts stay in.

**Split:** daily prices of the 97 tickers in `banks_us_tickers.db`. Fitted up to 2012, choices made on 2013–2019 (validation), 2020 to April 2, 2026 held back (test).
**Test period status: opened on 2026-12-22**, once for the final design and once more to report the holiday adjustment. Don't choose anything with it.

**Measures.** QLIKE is an error for variance forecasts; lower is better. RMSE is in volatility points.

## 1. The pasted notebooks: price direction (not used)

The `Train_*` notebooks predict up, down or neutral with a CNN-LSTM plus an XGBoost meta-model and news sentiment. Their own saved outputs are weak: accuracy 0.434 over three classes, precision 0.39 for calls and 0.38 for puts. The meta-model's ROC-AUC of 0.60 is optimistic, because it was trained on the first model's test set with a random split.

The HRV project's AR(8) filter on daily returns (2013–2019) does no better: R² of −0.06 to −0.07 and the right sign 46–49% of the time in the four banks.

**Decision:** no direction forecast. Used from the pasted material: the price databases, the idea of a range-based variance (`yang_zhang_volatility`; the system uses the Garman-Klass form, which works for a single day), and the news step.

## 2. Volatility forecast

What resembles HRV is the daily *variance* of a stock, not its price: it is persistent and returns to its mean. So the HRV models forecast log variance.

QLIKE for the four banks, final design:

| | 5 sessions, val / test | 10 sessions, val / test | 21 sessions, val / test |
|---|---|---|---|
| 30-day historical | 0.333 / 0.343 | 0.286 / 0.356 | 0.246 / 0.457 |
| EWMA 0.94 | 0.307 / 0.307 | 0.269 / 0.322 | 0.238 / 0.454 |
| GARCH, fixed parameters | 0.306 / 0.301 | 0.271 / 0.325 | 0.248 / 0.478 |
| HAR regression | 0.288 / 0.273 | 0.257 / 0.297 | 0.222 / 0.413 |
| **Kalman AR(8), from HRV** | 0.283 / 0.248 | 0.246 / 0.268 | 0.216 / 0.404 |
| **Average of the last three (used)** | 0.286 / 0.266 | 0.252 / 0.290 | 0.218 / 0.424 |

- The average beats EWMA on 89–93% of all tickers in validation and 97–100% in test.
- The Kalman filter alone is better in most columns. The average was chosen before the test was opened, and changing it now would be choosing on the test.
- The forecast is 1–4 points above realized volatility on average. That makes the system careful when it sells volatility and too eager when it buys it, one more reason to ask for a catalyst before buying.

**Are trades priced right?** Straddle payoff divided by the model's value, where 1.00 is perfect: 0.99–1.20 in validation and 0.89–1.00 in test. The 10% forecast error that an edge must survive covers most of this, not all.

## 3. The HRV network (not used)

`tcn_lite` (4,147 weights) as a correction on top of HAR, trained on 180,000 windows up to 2012.

- On its early-stopping data it hardly corrected anything: error 0.2768 against 0.2819 for HAR alone in one run, 0.2765 against 0.2769 in a second run with slightly different training windows.
- In validation, averaging it with the Kalman filter beat the simple average by 1.3–3.1% in QLIKE for the four banks. That is far less than an option's bid/ask spread.

**Decision:** left out. It would need TensorFlow, a weights file and retraining for a gain too small to trade on.

## 4. Holidays

Found when the system wanted to buy a straddle for Christmas week. In the four banks, 1997–2019, variance relative to the forecast was 0.33 on December 24, 0.53 on December 26–31 (below normal in 22 of 23 years) and 0.56 on the day after Thanksgiving. In early January it looked 1.46 times too high, because the filter had learned from the quiet days.

**Decision:** fixed weights of 0.35 and 0.55 for those sessions. Realized volatility divided by the forecast, for the next 5 sessions:

| Starting on | 1997–2019, before → after | 2020–2025, before → after |
|---|---|---|
| Dec 18–24 | 0.75 → 0.90 | 0.67 → 0.79 |
| Dec 26 – Jan 5 | 1.05 → 1.02 | 1.10 → 1.06 |

## 5. Replay on the collected option chains

`trading_system.py replay`, without news. Since the missing prices were added (2026-12-22, `update_history.py`: 181 days and 1,263 hours for each of the ten tickers), all 36 sessions have a forecast. The results are in section 9. Before that only 12 had one, and those results are replaced by these. Checks on the new prices: no session missing, old rows unchanged, and on 35 shared days the banks' closes are within 1.6% of the last price the collector recorded (median about 0.1%).

**Were the options or the models closer to what the four banks then did?** (October 28 to December 21, overlapping days, volatility points)

| | Next 5 sessions (124 bank-days): error, correlation | Next 10 sessions (108): error, correlation |
|---|---|---|
| Options (at-the-money implied) | 7.2, +0.44 | 5.4, +0.38 |
| Average | 8.8, −0.10 | 5.1, +0.19 |
| GARCH | 8.6, −0.08 | 5.0, +0.23 |
| HAR | 9.2, −0.17 | 5.8, +0.09 |
| Kalman | 8.8, −0.05 | 5.2, +0.22 |

- So there is no sign that the models know more than the option prices: they are worse over 5 sessions and equal over 10.
- Were options dear or cheap? It depends on the measure. Implied was 0.91 (5 sessions) and 0.89 (10) times realized volatility from the daily range, the measure the models use, but 1.10 and 1.08 times volatility from closes.
- **Is the range measure biased?** Not in the long run: it is 0.99 (2003–2012) and 1.03 (2013–2019) times the close-to-close figure, on average over the ten tickers, and past moves divided by the forecast, which price the trades, have a standard deviation of 0.99–1.02. But for the four banks it has been 1.11 (April 3 to October 27) and 1.14 (since) times. If that lasts, the forecasts for banks are too high and options look cheaper than they are. Not corrected: it is seen only in the test period.

Four related banks and a few weeks are close to a single observation.

## 6. A sizing bug worth remembering

The loss limit first used only simulated past moves. For strikes beyond every past move the simulated loss was zero, so a test case sold 2,015 strangles at 0.01 $. The worst case now also includes a ±30% move, and options under 0.05 $ are not sold.

## 7. 1,000 dollars at PPI Global: which forecaster is best?

Question (2026-12-22): starting with 1,000 $, which model gives the most profitable, accurate and safe result? PPI charges 2.625 $ + VAT = 3.18 $ per contract, each way.

**What the options must be worth to pay the costs** (real chains, median day). Selling only pays if realized volatility ends below this share of implied volatility:

| Most at risk per trade | BAC | WFC | C | JPM |
|---|---|---|---|---|
| 100 $ | 0.70 | 0.51 | nothing fits | nothing fits |
| 200 $ | 0.90 | 0.86 | 0.75 | 0.56 |
| 500 $ | 1.00 | 1.02 | 0.96 | 0.95 |

With 0.65 $ per contract, BAC at 100 $ would need 0.90 instead of 0.69. The fee is per contract, so only wider trades dilute it, not more of them.

**Simulated option market, 2013 to April 2026.** There is no option history before October 2026, so every forecaster trades against prices set by the average of five of them, times 1.0 or 1.1, with the strikes, spreads and skew of the collected chains, holding 10 or 21 sessions. Accounts start every month and run for two years, one new trade a week and two from 2,000 $. It was a one-off script, not kept in the project. It ranks the models; it doesn't predict profit, because real option prices are probably harder to beat than an average of these forecasts.

- **A trade every week, with or without an edge:** 88–100% of the accounts lost 30%, and 0–13% ever reached 2,000 $. This holds for every model and every risk size.
- **Only with an edge, 100 $ at risk:** a trade on 0–2% of days. The account stays at 1,000 $.
- **Only with an edge, 200 $ at risk**, over the four settings:

| | P/L per trade | Accounts that lost 30% | Accounts that reached 2,000 $ |
|---|---|---|---|
| **Average of the three (used)** | +83, +26, −16, 0 | 0–58% | 0–16% |
| HAR | +46, +8, −5, +12 | 0–57% | 0–13% |
| Kalman | +20, +15, −4, −2 | 27–76% | 0–3% |
| GARCH | +24, −7, −30, −7 | 0–81% | 0–2% |
| 30-day historical | +16, −4, +47, −10 | 0–90% | 0–1% |
| EWMA 0.94 | no trade, −9, no trade, −13 | 0–73% | 0% |
| Always sell, no forecast | −23, −12, −22, −11 | 95–99% | 0–3% |

No positive result is statistically reliable (the highest t is 1.8, among dozens of combinations).

**Decision:** the average stays as the trading forecast: it is close to the most accurate one and lost the least among those that trade. The limit stays at 10% of the account per trade (raised to 20% on 2026-12-23, section 10), so with 1,000 $ the system will sit out almost always.

## 8. Which companies to add to the four banks

Question (2026-12-22): which six profitable companies, from the pasted price files, can the forecast handle? Checked on 63 liquid tickers (over 400 M$ traded a day, history from before 2005, 20–420 $), 2013–2019, next 10 sessions. The measure is the median of realized variance / forecast. Far below 1 means a few jumps, mostly earnings days, inflate the forecast for the weeks without earnings, so ordinary options look cheap when they aren't.

| | Median realized / forecast |
|---|---|
| The four banks | 0.78–0.83 |
| **NEM, SLB, OXY, TXN, XOM, FCX (chosen)** | 0.89, 0.87, 0.85, 0.84, 0.83, 0.83 |
| INTC, NVDA, MSFT | 0.74, 0.74, 0.69 |
| AAPL, CSCO, GOOGL, AMZN, NFLX | 0.63, 0.62, 0.61, 0.58, 0.53 |

- All six chosen companies reported a net profit in the third quarter of 2026.
- `vol_forecast.py --evaluate val` with the ten: the average forecast beats EWMA (QLIKE 0.219 / 0.185 / 0.162 against 0.236 / 0.201 / 0.179 at 5 / 10 / 21 sessions), and a straddle paid 0.97–1.26 times its model value.
- Left out: AEM, PAAS, AA, SCCO and HAL forecast as well, but repeat an industry already covered or trade less. ON has a merger pending. ETFs are not companies.
- Not checked: the bid/ask spreads of the new options, because there is no data yet. JPM and TXN are probably too expensive for a 1,000 $ account.

## 9. Only what PPI Global allows, with 1,000 dollars

Question (2026-12-22): PPI allows calls, puts, long straddles, long strangles, puts sold against cash and covered calls, and David can use at most 1,000 $. Can any of these pay? This replaces the spreads of section 7, which can't be traded there.

**Bought options, real chains, 36 sessions.** How far realized volatility must end above implied for the best purchase of up to 100 $ to pay its costs (median day): JPM 1.04, C 1.06, WFC 1.10, BAC 1.12, nearly always with an out-of-the-money call of 27–52 $. Puts need 1.16–1.20. Straddles don't fit in 100 $. A larger budget barely lowers these figures. In these weeks implied volatility was 0.89 to 1.10 times what followed, depending on the measure (section 5), so options were not clearly cheap.

**Puts sold against cash.** The costs are bearable, but the size isn't: BAC needs about 4,750 $ in cash and loses about 1,160 $ if the stock falls 30%; WFC 7,625 $, C 11,000 $, JPM 29,500 $. With 1,000 $ the strike can't be above 10 $, and none of the ten stocks is near that.

**Simulated market, 2013 to April 2026**, as in section 7: four banks, up to 100 $ per purchase, one a week and two from 2,000 $, two-year accounts.

- **A purchase every week, edge or not**, chosen by any of the four forecasters:

| Options priced at | P/L per trade | Trades that won | Accounts that lost 30% | Accounts that reached 2,000 $ |
|---|---|---|---|---|
| 10% below the average forecast | +2 to +5 $ | 7–11% | 21–56% | 1–18% |
| the average forecast | −4 to −2 $ | 4–10% | 47–62% | 0–2% |
| 10% above it | −15 to −6 $ | 4–9% | 63–87% | 0–1% |

- **Only with an edge:** the average forecast traded on fewer than 0.5% of days in every setting. Kalman traded most (9% of days when options were 10% too cheap): +7 $ per trade, 12% of trades won, t = 1.0. None of it is reliable.

**Replay on the real chains** (36 sessions, October 28 to December 22, 2026, all with a forecast, no news, four banks):

| Forecaster | Trades closed | Won | Equity from 1,000 $ | Lowest |
|---|---|---|---|---|
| Average | 4 | 0 | 867 $ | 867 $ |
| GARCH | 4 | 1 (+111 $) | 1,000 $ | 946 $ |
| HAR | 4 | 0 | 855 $ | 855 $ |
| Kalman | 4 (+1 open) | 0 | 853 $ | 853 $ |

Every trade was a bought call or strangle, taken because the forecast was 5 to 11 points above implied volatility. Their expected value was positive each time, and 15 of the 16 lost. Trades of this kind win about 1 time in 10, so four losses in a row are normal and don't prove the forecast wrong; they give no support for it either. The first replay, with 12 sessions, had suggested that the average stays out of the market. With all the sessions it doesn't.

**Decision:** the average stays for the paper account, because it was chosen on 2013–2019. GARCH isn't better for having had the one winner. Nothing here supports trading real money.

## 10. A limit of 200 dollars per trade

Question (2026-12-23): David raised the limit per trade from 10% to 20% of the account, 200 $ of 1,000 $. What changes? The limits of 30% for all open trades and of 30% below the peak stay.

**Replay on the real chains** (October 28 to December 23, no news, four banks until December 22), equity from 1,000 $:

| Forecaster | Limit 100 $ | Limit 200 $ |
|---|---|---|
| Average | 867 $ | 867 $ (the same four trades) |
| GARCH | 1,000 $ | 1,058 $ |
| HAR | 855 $ | 845 $ |
| Kalman | 853 $ | 882 $ |

**Simulated market, 2013 to April 2026**, as in section 9, the average forecast:

- **Only with an edge:** it almost never trades, with either limit.
- **A purchase every week, edge or not.** Each range covers 10 and 21 sessions:

| Options priced at | P/L per trade: 100 $, 200 $ | Accounts that lost 30%: 100 $, 200 $ | Accounts that reached 2,000 $ (both limits) |
|---|---|---|---|
| 10% below the average forecast | +2 to +5 $, +1 to +4 $ | 27–28%, 38–39% | 3–13% |
| the average forecast | −3 to −2 $, −5 to −4 $ | 46–59%, 50–64% | 0–1% |
| 10% above it | −15 to −6 $, −19 to −6 $ | 64–86%, 66–86% | 0% |

The larger limit adds risk and no visible gain: more accounts lose 30%, and no more of them double. It does let JPM, XOM and NEM be priced, where one contract used to be over the limit or too thinly traded. On its first day the live step opened nothing with either limit.

## 11. One more week, and every trade instead of the best one

Question (2026-12-30): with the data up to today, is any option worth buying or selling?

**Today's chains** (12:33 New York, ten tickers, 5–45 sessions, before earnings): 680 trades priced, 576 liquid. 27 keep a positive EV when the forecast is 10% wrong, all of them bought TXN options (implied 38–39%, forecast 48–49%). The live step opened nothing: TXN has no catalyst in the news, and on a 1,000 $ account one lot of each TXN trade under 200 $ is already more than full Kelly.

**Replay**, 41 sessions: average 867 $ (the same four losing trades), GARCH 1,050 $, HAR 845 $, Kalman 875 $. Over the next 5 sessions (140 bank-days) the options were still closer than the average forecast: error 7.8 against 9.7 points, correlation +0.54 against +0.10.

**Every liquid trade of every session, held to expiry** (four banks, eight expiries, November 6 to December 24, after costs; one-off script). Only those with an EV that survives the 10% error:

| | Trades | Mean EV | Mean P/L | Won |
|---|---|---|---|---|
| Bought calls | 607 | +43 $ | −124 $ | 0% |
| Bought puts | 323 | +37 $ | +357 $ | 74% |
| Bought straddles | 41 | +86 $ | +315 $ | 78% |
| Bought strangles | 342 | +80 $ | +199 $ | 60% |
| Sold puts | 411 | +62 $ | −124 $ | 71% |

- Puts won and calls lost because the four banks fell 5–10% in the period. The model has no view on direction, so this is not skill.
- Straddles don't depend on direction. The ones with an edge did better than the others in each of their six expiries, but that is 41 overlapping entries in four related banks, and only 2 of the 41 cost under 200 $.

**Decision:** nothing changes. The straddles are worth checking again when there are more expiries.
