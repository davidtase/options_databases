# Positional Option Trading — Study Digest

Digest as of Oct 27, 2026. The live, editable version is the Docs artifact "Positional Option Trading — Study Digest".

## How to use this digest

This condenses Euan Sinclair's *Positional Option Trading: An Advanced Guide* (Wiley, 2020) to the parts you can trade with: fundamentals, edges, structures, sizing and execution. Stories, quotes and opinion pieces are cut.

The book's whole method fits in one line: **find a robust edge, pick the structure that monetizes it, size it, and never forget how much you don't know** (p. 22). It assumes you hedge rarely or never, which fits a retail or positional trader.

- **Page references** like "p. 117" are the printed edition's pages. They match the page markers inside your EPUB. Your PDF is a re-render with its own numbering, so the table below gives both.
- **Equation numbers** (Eq. 1.7) match the book.
- **\[Added\]** marks background the book assumes you already know. It is not from the book.
- The book's numbers come from simulations and backtests (mostly 1990–2019). Treat them as evidence for a rule, not as forecasts.

| Chapter | Print pages | PDF pages | What you get from it |
| --- | --- | --- | --- |
| Introduction | 18–22 | 18–22 | The process: edge → structure → sizing |
| 1. Options: A Summary | 23–34 | 23–34 | The fundamental equation of option P/L; hedging frequency vs cost |
| 2. Efficient Market Hypothesis | 35–52 | 35–51 | How to classify an edge (risk premium vs inefficiency) and trade each |
| 3. Forecasting Volatility | 54–65 | 52–62 | GARCH vs implied vol as forecasts; situational forecasting |
| 4. The Variance Premium | 66–86 | 63–82 | The main edge: how big it is, where, and why |
| 5. Finding Trades with Positive EV | 87–114 | 83–109 | Ten rated tradable edges (the intro says eleven), each with a suggested trade |
| 6. Volatility Positions | 116–148 | 110–141 | Straddles, strangles, flies, condors, calendars; strike and expiry choice |
| 7. Directional Option Trading | 149–162 | 142–155 | Pricing options with your own view; choosing strikes |
| 8. Directional Strategy Selection | 164–185 | 156–177 | Calls, spreads, short puts, covered calls, risk reversals, ratios |
| 9. Trade Sizing | 186–216 | 178–206 | Kelly criterion and the safer fractional versions |
| 10. Meta Risks | 217–225 | 207–215 | Non-market risks; mostly historical cases |
| Appendix 1: BSM adjustments | 230–242 | 218–228 | Rates, dividends, taxes, borrow, non-constant vol |
| Appendix 2: Statistical rules of thumb | 243–247 | 229–232 | Turning range guesses into inputs; rules of five and three |
| Appendix 3: Execution | 248–255 | 233–240 | How to work orders in options |

## Fundamentals

Everything in the book rests on one result: a hedged option position earns, on average, its vega times the gap between implied and realized volatility (Eq. 1.7). An edge in options therefore means finding situations where implied volatility is mispriced, and the rest of the book is about finding, structuring and sizing those situations.

### Prerequisites the book assumes \[Added\]

The book skips definitions (p. 20). These are the standard ones you need to follow it.

| Term | Meaning |
| --- | --- |
| Call / put | Right to buy / sell the underlying at strike K until (American) or at (European) expiry T |
| Moneyness | ATM: K ≈ S. OTM call: K > S. OTM put: K < S. ITM is the opposite |
| Delta (Δ) | Change in option price per $1 move in the underlying. Also used to name strikes: a "20-delta call" is an OTM call with Δ = 0.20 |
| Gamma (Γ) | Change in delta per $1 move. Long options = long gamma |
| Vega | Change in option price per 1 vol point. Largest for ATM, long-dated options |
| Theta (θ) | Change in option price per day passing. Long options pay theta |
| Rho | Change in option price per 1% change in rates |
| Implied vol (IV) | The volatility that makes the BSM price equal the market price |
| Realized vol (RV) | The standard deviation of the underlying's returns, annualized, actually observed |
| Straddle | Call + put, same strike (usually ATM) |
| Strangle | OTM call + OTM put |
| Butterfly | Long 1 low strike, short 2 middle, long 1 high (same expiry). Condor: the two short strikes are split |
| Calendar | Short a near expiry, long a far expiry, same strike |
| Risk reversal | Short OTM put + long OTM call (or the reverse) |

Useful rules of thumb \[Added\]: a daily move ≈ annual vol / 16 (√252 ≈ 16), so 16% IV implies about 1% a day. ATM straddle ≈ 0.8 × S × σ × √T. Put-call parity (European, no dividends):

```latex
C - P = S - K e^{-rT}
```

Black-Scholes-Merton call price \[Added\], with N the standard normal CDF:

```latex
C = S\,N(d_1) - K e^{-rT} N(d_2), \quad d_1 = \frac{\ln(S/K) + (r + \sigma^2/2)T}{\sigma\sqrt{T}}, \quad d_2 = d_1 - \sigma\sqrt{T}
```

### What a pricing model is for (Ch. 1, pp. 24–27)

- **Two jobs only.** (1) Convert many fast-moving option prices into one slow-moving number, implied vol, so you analyze and forecast in vol terms. (2) Give a delta to hedge with. Job 2 is the real test of a model: it must let you hedge in a way that captures the variance premium.
- **Use the model backwards.** Compare IV to your volatility forecast. Do not plug your forecast in and compare prices.
- **Required inputs:** underlying price and strike, time to expiry, carry (dividends, borrow, storage, rates), volatility.
- **Not an input: the expected return of the underlying.** If bullishness raised call prices, put-call parity would raise put prices too, which is a contradiction. Dynamic replication enforces the same thing.

### The fundamental equation of option trading (Ch. 1, pp. 27–29)

The BSM PDE with zero rates (Eq. 1.1), and in Greek form (Eq. 1.2):

```latex
\frac{\sigma^2 S^2}{2}\frac{\partial^2 C}{\partial S^2} + \frac{\partial C}{\partial t} = 0 \quad\Longleftrightarrow\quad \frac{\sigma^2 S^2}{2}\,\Gamma + \theta = 0
```

A delta-hedged option over one price step earns its gamma P/L (Eqs. 1.3–1.6). With the move (Sₜ₊₁ − Sₜ)² ≈ σ²Sₜ²:

```latex
P/L = \frac{\Gamma\,(S_{t+1} - S_t)^2}{2} \approx \frac{\Gamma\,\sigma^2 S_t^2}{2}
```

So BSM says rebalancing gains exactly pay for theta when realized vol equals implied vol. A direction-neutral position makes money only when they differ, whatever the structure or hedging scheme (Eq. 1.7):

```latex
E[P/L] = \text{Vega} \times \left| \sigma_{implied} - \sigma_{realized} \right|
```

The book writes the absolute value; the sign is yours to apply. A long option position profits when realized > implied, a short position when implied > realized. This applies to directional trades too: if you overpay in IV, you may still profit, but replicating with stock would have done better (p. 29).

### Hedging: frequency vs cost (Ch. 1, pp. 29–33)

- Structure and hedging scheme change the **spread** of the P/L distribution, not its **mean**.
- The spread shrinks as you hedge more often (Fig. 1.4), but each hedge costs money.
- Short 1-year ATM straddle, S = $100, IV = RV = 30%, hedged daily (Table 1.1):

| Statistic | Costless hedges | $0.10/share hedges |
| --- | --- | --- |
| Average P/L | −$6.10 | −$121.54 |
| Median P/L | −$49.85 | −$111.68 |
| % profitable | 44% | 30% |

- The cost difference is roughly the same as misestimating volatility by 2 points.
- The book assumes **no rehedging** from here on. If you hedge occasionally, treat each hedge as closing the old position and opening a new one: a 1-year position hedged after one month behaves like a fresh 11-month option.

### The implied volatility surface (Ch. 1 p. 29; App. 1 pp. 238–241)

- Options on one underlying trade at different IVs by strike (the **smile/skew**) and by expiry (the **term structure**). Together these make the IV surface.
- Causes: returns are not normal with constant vol, and each option has its own supply and demand. Because of the second, there is often an edge in **selling options whose IV is high relative to others on the same underlying**.
- Non-constant vol creates fat tails. For a mix of two zero-mean normal states (Eq. A1.4):

```latex
\text{kurtosis} = \frac{3(p_1\sigma_1^4 + p_2\sigma_2^4)}{(p_1\sigma_1^2 + p_2\sigma_2^2)^2}
```

- Worked example (p. 239): a $100 stock is 50/50 in a 20% or 80% vol state, giving kurtosis 5.3. The 30-day 100 call is worth $2.29 or $9.13, average $5.71, which is 50% IV. The 120 call is worth $0 or $3.04, average $1.52, which is about 62% IV. That is a smile.
- Tie the high-vol state to a lower price ($98 vs $102) and you get a skew: the 80 strike at 68%, the 100 strike at just over 50%, the 120 strike at 59%.
- Rule: **vol-of-vol creates the smile's curvature; the correlation between price and vol creates its slope.**
- In practice, BSM with a separate vol per strike, updated periodically, hedges as well as "correct" stochastic-vol models. Hedging errors from BSM are economically insignificant (p. 240).

### BSM assumptions and the practical fixes (App. 1, pp. 230–241)

| Assumption | Reality | Fix | Does it matter? |
| --- | --- | --- | --- |
| One constant risk-free rate | Bid-ask on rates, yield curve, rates move | Use the rate matching the option's expiry | Rarely. A 1-point rate error on a 1y 130 call (S=100, 30% vol, 5% rate) moves price $4.67 → $4.44 and delta 0.288 → 0.277, the same as a 1-point vol error. Matters for early exercise of puts |
| No dividends | Stocks pay dividends | Discrete: S → S − D·e^(−rt). Continuous yield q: S → S·e^(−qt) | Yes, always adjust |
| Short proceeds earn the risk-free rate | Hard-to-borrow stocks pay less | Use r − λ, with λ the borrow penalty | Yes for hard-to-borrow names |
| No taxes | Tax rates differ by person | Cannot be modeled. US: SPX options taxed 60% long-term / 40% short-term; SPY options at the short-term rate | Small; SPY options may be slightly cheaper |
| Underlying can be traded and shorted | Sometimes not | Without shorting, F can sit below S·e^(rT): calls ≤ BSM, puts ≥ BSM, parity shifts. Hedge with a correlated product, accept the variance, demand more edge | Yes when it applies |
| Constant volatility | Vol is stochastic | Per-strike IV surface, updated periodically | Handled by the surface |

To cut rho without trading rates, positional traders use a reversal, conversion or box (p. 230). For scale: daily VIX changes have a standard deviation of 1.7 points, against 0.037% for the 1-year rate.

### Where edge comes from (Ch. 2, pp. 35–52)

A market is efficient with respect to some information if you cannot trade profitably on it, risk-adjusted and after all costs. The weak form covers past prices, the semi-strong form all public information, the strong form everything anyone knows. The EMH is a very good approximation but not exactly true.

Options markets break Fama's three sufficient conditions for efficiency: costs are high (especially with hedging), information flow is imperfect, and vol markets react slowly. The variance premium also cannot be traded directly. That makes volatility a good place to look for edges.

|  | Risk premium | Inefficiency |
| --- | --- | --- |
| What it is | Payment for bearing a risk someone wants to shed | The market not noticing something |
| Persistence | Lasts: the counterparty keeps buying insurance | Lasts until others notice. Half-life roughly 6 months to 5 years |
| How to trade | Can be the core of your business | Exploit as aggressively as possible while it lasts |
| Example | Variance premium | Post-earnings drift |

- Publishing an anomaly cuts its returns by up to 58%. Rising liquidity cuts them by about 50% (p. 39).
- Before any trade, ask **"Why is this trade available to me?"** Risk premia can be found in historical data; behavioral finance helps confirm that an inefficiency is real.
- Biases worth knowing: overconfidence (ranges too narrow, size too big), overoptimism, availability (one reason far-OTM options are overpriced), short-term thinking, loss aversion (holding losers), conservatism (slow updating), self-attribution, anchoring. Look for several biases pointing to the same anomaly, plus data.
- Baseline for vol forecasting: for developed stock indices, the correlation of one day's range with the next day's is about 65–70%. "Same as yesterday" is already a strong forecast; beating the market's forecast is the hard part.

**Avoiding data mining (pp. 47–50):**

- The best of many backtested rules is biased upward. The bias shrinks with more data and grows with more rules and parameters. Test the winner out of sample. The ideal is lots of data and few rules.
- **Bonferroni correction:** divide the significance level by the number of rules tested. Note: the book's example has an arithmetic slip. 5% / 100 rules = 0.05%, which needs a t-score of about 3.3 (one-sided), not the 2.916 printed.
- **White's reality check** (bootstrap): resample the returns with replacement, run every rule on the resampled series, subtract each rule's real mean, and record the maximum average. Repeat N times. The p-value is the share of that distribution above your best rule's real return.
- **Better still, start from a robust phenomenon,** not a model. Example: momentum is robust across periods, countries and definitions, so measure it simply (6-month return), sort, and buy the top. Do not take a predefined indicator such as a moving-average crossover and test whether it works.
- Subjective technical analysis (candlesticks, Elliott waves, patterns) cannot be tested. Objective, rule-based technical analysis is just quant work, and single signals are weak.
- Expert macro forecasts are poor. A "fade the experts" strategy across 13 equity markets, 19 currencies and 10 bond markets had a Sharpe of 0.78 from 1989 to 2012. Much fundamental "alpha" is really smart beta.

### Statistical rules of thumb (App. 2, pp. 243–247)

- **Turning an analyst's range into inputs.** First annualize: a $90 low estimate on a $100 stock over 3 months is a −40% annualized return. Then, with low l, median m, high h:

```latex
\text{mean}_{\text{triangular}} = \frac{l + m + h}{3} \qquad \text{mean}_{\text{beta}} = \frac{l + 4m + h}{6}
```

- Use the plain average when you don't know the analyst's track record (and trade smaller). Use the weighted version, or just the median, when you trust them.
- **Rule of five:** the median of a population lies within the range of 5 random samples with probability 1 − 2 × 0.5⁵ ≈ 93.75%. Example: five vol readings of 30, 20, 26, 18 and 23% put the median between 18% and 30%.
- **Rule of three:** if an event has not happened in n independent observations, the 95% upper bound on its per-period probability is about 3/n. Not seen in 30 periods → at most 10%. It comes from (1 − p)ⁿ < 0.05 and ln 0.05 ≈ −3 (the book misprints this as ln 0.5). It needs a constant p and independent observations.

## Chapter 3 — Forecasting Volatility (pp. 54–65)

Volatility is forecastable, which is exactly why a time-series forecast rarely beats the market's. Use forecasts mainly for sizing and as a sanity check; look for edge in specific situations (Chapter 5).

### Forecasting principles (pp. 54–55)

- Pick problems that are solvable but hard. Volatility is the ideal case.
- Look for comparable historical situations, with data. **Short-vol trades can often be found from data alone; long-vol trades usually need a catalyst that isn't priced in.**
- Update like a Bayesian, but not too aggressively. Actively look for counterarguments, especially if you are a habitual vol seller.

### Model-driven vs event-driven trades (pp. 55–58)

|  | Model-driven | Event-driven (situational) |
| --- | --- | --- |
| Idea | A model gives a fair value for every instrument at all times | A specific recurring situation (e.g. IV falls after earnings) |
| Strengths | Always has a trade; scales; edge-based sizing | Easy to find and test (data + spreadsheet); can be very profitable |
| Weaknesses | Models are crude; apparent edge is often just data processing that later becomes free | Must wait for the event; the reason may be unclear; can't rank trades within the class |
| Sizing | Scale with estimated edge | Be very conservative: you only have class-level statistics |

The weaker the causal story, the stronger the statistical evidence must be. A vague reason also makes it hard to tell whether a trade has stopped working or is just in a bad patch.

### Time-series models (pp. 58–62)

Historical (Eq. 3.1), EWMA (Eq. 3.2) and GARCH(1,1) (Eq. 3.3), with r the daily return and V the long-run variance:

```latex
\sigma_t^2 = \sigma_{t-1}^2 \qquad \sigma_t^2 = \lambda\sigma_{t-1}^2 + (1-\lambda)\,r_{t-1}^2 \qquad \sigma_t^2 = \alpha\sigma_{t-1}^2 + \beta r_{t-1}^2 + \gamma V, \;\; \alpha+\beta+\gamma = 1
```

- **Historical vol has a window effect.** One big day sits in the number for N days, then drops out. Example: Maximus (MMS) moved 12% on earnings (normal day ≈ 0.7%); 30-day vol jumped from 17.8% to 39.3%, then fell to 23.3% when the day left the window. Fix: remove known outliers such as earnings days.
- **EWMA** captures clustering. Use λ between 0.9 and 1.
- **GARCH** adds mean reversion to the long-run level. All GARCH variants give nearly the same forecasts and are generally no better than EWMA. MLE fitting is unstable week to week and needs about 1,000 points (4 years of daily data).
- **Practical recipe:** don't fit GARCH. Fix the parameters and use them consistently so you build intuition. For indices, α ≈ 0.9 and β between 0.02 and 0.04.

### Implied vol as a forecast (p. 62)

- Forecast of 30-day S&P 500 realized vol = VIX − the typical variance premium at that VIX level (see the VIX-quintile chart in Chapter 4).
- Products without a VIX: use a weighted average of ATM IVs (the old VXO method). VXO and VIX returns correlate 88%, with an average gap of about 0.5% of the VIX level.

### Ensemble forecasts (pp. 62–64)

Averaging forecasts beats most single models, even when the models are highly correlated. Average many GARCH variants, timescales and parameters. S&P 500 30-day vol forecasts, 1990–2018 (Table 3.1):

| Model | Avg error (vol pts) | SD of error | R² |
| --- | --- | --- | --- |
| Average of all five | 0.27 | 5.2 | 0.65 |
| 30-day historical | −0.10 | 6.0 | 0.62 |
| EWMA λ = 0.90 | −0.92 | 5.8 | 0.62 |
| EWMA λ = 0.95 | −0.76 | 5.9 | 0.60 |
| VIX | 0.30 | 5.2 | 0.64 |
| GARCH(1,1) | 0.44 | 5.9 | 0.60 |

The average has the tightest error spread and the highest R². Even averaging just the two EWMA models helps slightly (Table 3.2).

## Chapter 4 — The Variance Premium (pp. 66–86)

Implied volatility is usually higher than the volatility that follows: from 1990 to 2018 the VIX averaged 4.08 points above the next 30 days' S&P 500 realized vol and was above it 85% of the time. This is the most important empirical fact in the book. It is the tide that every long option position, directional ones included, must overcome.

### Size in equity indices (pp. 69–73)

Premium = IV − subsequent 30-day realized vol, in vol points (Tables 4.1–4.2):

| Index (data from) | Mean | Median | SD | Skew | 10th pct | 90th pct | Worst |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S&P 500 (1990) | 4.08 | 4.63 | 5.96 | −2.33 | −1.45 | 9.62 | −53.34 |
| Dow Jones (1998) | 3.50 | 4.22 | 6.18 | −2.03 | −2.60 | 9.46 | −49.42 |
| NASDAQ 100 (2001) | 3.41 | 3.91 | 6.99 | −2.02 | −3.11 | 10.37 | −53.79 |
| Russell 2000 (2004) | 3.24 | 4.05 | 6.58 | −2.72 | −2.81 | 9.10 | −46.08 |

The premium is strongly negatively skewed: small, steady gains with rare, very large losses. Short delta-neutral index structures and short variance swaps have had Sharpe ratios of 0.4 to 1.0 depending on implementation.

S&P 500 variance premium by VIX quintile, vol points, 1990–2018 (Table 4.3; mean ÷ SD computed). Premium per unit of risk peaks when the VIX is 13 to 19.

| VIX quintile | Mean | Median | SD | 10th pct | 90th pct | Worst | Mean ÷ SD |
| --- | --- | --- | --- | --- | --- | --- | --- |
| < 13.0 | 2.61 | 3.25 | 3.54 | −0.81 | 5.16 | −17.54 | 0.74 |
| 13.0–15.9 | 3.37 | 4.05 | 3.60 | −0.80 | 7.21 | −16.84 | 0.94 |
| 15.9–19.4 | 4.35 | 5.25 | 4.58 | −0.74 | 8.73 | −27.95 | 0.95 |
| 19.4–24.2 | 4.19 | 5.44 | 6.53 | −3.15 | 10.45 | −37.66 | 0.64 |
| > 24.2 | 5.87 | 7.23 | 9.06 | −2.80 | 13.81 | −53.34 | 0.65 |

**Regime rule (p. 72):** the premium grows with the VIX level, but so does its variability. **A mid-level VIX is the best environment for selling.** Low vol gives smaller returns on margin and higher gamma (more hedging, more path risk). High vol gives good average returns but a bad risk profile.

### Why the CBOE short-vol indices struggled after 2008 (pp. 73–75)

- **CNDR:** sells a 1-month SPX iron condor (short the 20-delta strangle, long the 5-delta strangle). **BFLY:** sells an iron butterfly.
- The premium itself didn't change (median 4.63 before end-2008, 4.61 after). Two other things did:
  1. The median VIX fell from 18.3 to 16.3, and to 15.4 after 2009. Lower vol means higher gamma, so path dependency and drift hurt more.
  2. Skew steepened (the CBOE SKEW index averaged 116.2 before, 125.7 after). The 5-delta wings bought as protection got relatively more expensive.
- **Lesson:** the premium is robust, but the capture structure matters (see Chapter 6). Far-OTM ("teeny") puts carry the highest premium of all. Unless you need them as a hedge, buying them is "the ultimate sucker bet."

### Related premia (pp. 66–76)

- **VIX futures (implied variance premium).** Being short the front-month VIX future has been profitable because the curve was in contango 81% of the time from 2006 to 2019 and futures drift toward spot. **Filter: only be short when the previous day's term structure was in contango.** This improves results considerably.
- **Skewness premium.** Much of the index premium comes from overpriced OTM puts. Implied skew predicts far more negative skewness than occurs, and it is steepest just after crashes. About half the excess return from selling S&P OTM puts (1996–2009) is compensation for realized skew.
- **Correlation premium.** Selling index vol and buying single-stock vol (dispersion) is a short-correlation trade. It has a Sharpe similar to selling index variance, with lower return and lower variance, and it loses in the same turmoil.

### Other markets (pp. 76–81)

- **Commodities.** 18 of 21 markets had significant premia in 60-day synthetic variance swaps (1989–2011). Correlations of the premium are low within a sector (5.7% to 33.4%) and across sectors, so commodities diversify a short-vol book. Each commodity needs its own fundamental knowledge.

  60-day variance premium by commodity, % (Table 4.4; t-score in brackets): natural gas 10.2 (9), oats 6.2 (8), lumber 3.5 (10), crude oil 3.4 (6), heating oil 3.0 (7), cocoa 3.0 (8), rice 3.0 (8), sugar 2.6 (6), copper 2.4 (4), corn 2.3 (8), orange juice 2.3 (3), coffee 1.7 (1), hogs 1.2 (3), soybean oil 1.0 (4), cattle 1.0 (11), gold 1.0 (4), soybeans 0.8 (2), wheat 0.7 (3), silver 0.2 (1), soybean meal 0 (0), cotton −0.6 (−11, significantly underpriced).

- **Bonds.** 1-month variance swaps on US 5-, 10- and 30-year bonds were overpriced by 18.7%, 27.6% and 21.2% (1990–2012). Selling all three had a Sharpe of about 2; ATM straddles were profitable but less so. About 90% of Treasury excess returns (1979–1995) came on employment or PPI release days.
- **VIX options.** Premium similar in size to equity indices.
- **Currencies.** Selling straddles on USD vs GBP, JPY, CHF and EUR was profitable for 1-month to 1-year terms, with the premium rising near expiry. AUD and NZD showed large *negative* premia.
- **Single stocks.** Smaller than in indices, because index vol also carries the correlation premium. Options are more expensive on small caps than large caps, on value than growth, and on illiquid stocks. By industry, from a short 1-month variance swap:

  Average return from selling a 1-month variance swap, by industry (Table 4.7; t-stat in brackets): utilities 31.25% (10.39), nondurable consumer goods 17.71% (7.89), other 9.83% (3.71), durable consumer goods 8.56% (3.36), energy 8.56% (3.55), manufacturing 8.05% (3.29), retail 4.68% (1.93), health care 3.27% (1.39), telecommunications −1.40% (−0.48), technology −7.66% (−2.97).

### Why the premium exists, and so why it should persist (pp. 81–86)

| Reason | Mechanism |
| --- | --- |
| Insurance | Hedgers buy puts (and some buy calls against missing rallies). Customer demand sets the price, and sellers demand extra. A mispriced risk premium |
| Jump risk | Jumps can't be hedged dynamically, so options are not redundant and buyers pay for that |
| Trading restrictions | Many retail accounts can't sell naked options, so a whole class of speculators can only be long vol |
| Market-maker inventory | Market makers stay net long teeny options as business insurance, to trade freely in a crash |
| Path preference | People prefer "down then up" paths. A long option keeps the chance to snatch victory late; a short option bleeds then loses |
| Peso problem | Maybe the disaster just hasn't happened yet. Can't be refuted, but history says otherwise |

**Path-preference example (p. 84):** $100 stock, 30% vol, zero rates. The 1-month 100 call and 100 put are each worth $3.43. One trader sells the put, another buys the call. The stock jumps to $106.86 just before expiry, so both make $3.43, but their P/L paths differ by up to $5.09 the day before the jump. This gamma effect explains why the premium is **largest in short-dated options and when vol is low.**

**Floor rules (p. 86):** "If in doubt, hands out." If you're unsure whether to buy or sell an option at a price, sell.

## Chapter 5 — Finding Trades with Positive Expected Value (pp. 87–114)

The book's list of concrete edges, each rated 1–3 for evidence, longevity and P/L stability. Level 3 can carry most of a portfolio; level 1 is for small trades only. Most of them amount to **selling options into uncertainty**, an extra situational variance premium. Long-vol edges are rarer and weaker.

| Edge | Level | Likely type | Suggested trade |
| --- | --- | --- | --- |
| Vol term structure (contango vs backwardation) | 3 | Mispriced risk premium | Contango: sell VIX futures or index options. Backwardation: buy them |
| Fundamental factors in option returns | 3 | Debated | Long straddles on "value" stocks, short straddles on "growth" stocks, rebalanced weekly |
| Post-earnings announcement drift (PEAD) | 3 | Inefficiency | After a beat: short-dated 40Δ/10Δ call spread. After a miss: 50Δ/20Δ put spread. Or a covered call/put |
| Earnings IV run-up and crush | 2 | Inefficiency | Long: buy the shortest straddle spanning earnings 3–10 days before, exit before the release. Short: sell it just before the release |
| Overnight effect | 2 | Risk premium | Sell very short-dated options so the position spans as many nights as possible |
| FOMC | 2 | Attention effect | Buy S&P futures 2 days before; before the release sell them and sell VIX futures; cover 45 min after |
| Weekend effect | 2 | Market-maker mispricing | Friday: sell options expiring Monday |
| Vol-of-vol premium | 2 | Risk premium | VVIX extremely high: sell VIX futures or SPX straddles. Extremely low: buy |
| Earnings-induced reversal | 1 | Unclear | Sell the pre-earnings straddle, delta shaded against the pre-earnings run |
| Pre-earnings announcement drift | 1 | Inefficiency (tentative) | Directional long vol in the direction of earlier industry reporters, e.g. 1-month 50Δ/20Δ call spread |

### Level 3 — Volatility term structure (pp. 91–93)

- In commodities, futures in contango tend to fall toward cash and futures in backwardation tend to rise. Cash predicts futures better than futures predict cash. VIX futures behave the same way.
- The VIX curve is usually in contango when the VIX is low and backwardated when it is high, so this conflicts with VIX mean reversion. **Term structure is usually the stronger predictor, except at very high VIX levels.**
- It does not work across single stocks: long straddles on names with high contango beat those with backwardation.
- **Trade:** sell VIX futures or index options in contango; buy them in backwardation.

### Level 3 — Fundamental factors predict option returns (pp. 93–99)

Sinclair's test: S&P 100 excluding financials, 2000–2012. Every Friday rank by a metric, sell ATM straddles (second monthly expiry) on the top quartile and buy them on the bottom quartile, $10,000 notional per name, hold one week. About $100,000 margin under strategy-based margin.

| Factor | Long vol on | Short vol on | Avg weekly P/L | Best week | Worst week | Sharpe |
| --- | --- | --- | --- | --- | --- | --- |
| Combined (equal-weight rank of the six below) | Value | Growth | $476 | $18,963 | −$9,429 | 1.44 |
| RoE | High | Low | $361 | $16,922 | −$19,102 | 1.20 |
| Market cap | High | Low | $355 | $15,532 | −$23,077 | 1.17 |
| Debt/equity | High | Low | $338 | $25,382 | −$5,292 | 1.16 |
| P/E | Low | High | $294 | $21,111 | −$8,111 | 1.03 |
| RoA | High | Low | $220 | $16,539 | −$21,702 | 0.72 |
| P/CF | Low | High | $198 | $22,235 | −$13,637 | 0.71 |
| P/B (dropped) | High | Low | $48 | $12,094 | −$7,246 | 0.24 |

- **Rule: be long options on low P/E, low P/CF, large-cap, high-RoE, high-RoA, high-D/E stocks; short options on the opposite.** That is "value" apart from high leverage, which is an unexplained anomaly.
- Independent confirmation (Cao et al., 1996–2012): delta-hedged long-vol returns rise with size, momentum and profitability, and fall with cash holdings, analyst forecast dispersion and new share issuance. Long-short decile portfolios returned 3–5% a month on notional, Sharpe 0.6–2.0.
- Better: build a multi-factor portfolio, or use the factors to forecast vol directly.

### Level 3 — Post-earnings announcement drift (pp. 99–102)

- After an earnings surprise, stocks keep drifting in the surprise direction for months: within about 6 months for large firms, 9 months for small. A disproportionate share comes in the first 5 days (20% for large, 18% medium, 13% small). Long-short stock portfolios: 9–27% a year.
- Stronger when: the firm reports on a Friday (9.76% vs 5.14% over 75 days) or a busy news day (5.37% vs 2.81% a quarter), institutional ownership is low, retail trades against the initial spike, transaction costs are high, or the firm reports after its competitors and beats them by a surprising amount.
- IV is relatively cheap after earnings, so trade it from the long side.
- **Trade:** positive surprise → long a short-dated 40-delta/10-delta call spread. Negative surprise → long a 50-delta/20-delta put spread, which also sells one of the most expensive parts of the skew. Alternative: a covered call or covered put, which profits if any drift occurs at all.

### Level 2 — Earnings announcements: IV run-up and crush (pp. 102–106)

Front-month IV rises in the weeks before earnings and collapses after.

| Test | Setup | Result |
| --- | --- | --- |
| Long, Sinclair (73 large caps, 2005–2010) | Buy front ATM straddle 10 trading days before | 43% winners, win/loss size 1.70, skew +5.4, excess kurtosis 76.6 |
| Long, Gao et al. (1996–2013) | Buy delta-neutral straddle 3 days before | Exit day before: +1.9%. Exit on release day: +2.60%. Exit day after: +1.98% (mid prices) |
| Short, Sinclair | Sell front straddle as close to release as possible | 64% winners, win/loss size 0.69, skew −5.4, excess kurtosis 12.2 |

- Holding the long straddle through the release lowers its return, so **be long before, short over the release.**
- Both sides work better when uncertainty is high: wide analyst dispersion, (high − low estimate) / average estimate, high historical vol, large or erratic past surprises, few analysts. Slightly worse for high-P/E stocks. No link to industry or size.
- The short side did poorly in 2016–2018; the author considers it a temporary bad patch.
- **Long trade:** buy the shortest-dated straddle spanning the earnings date. If the smile is flat, a strangle is higher risk, higher reward.
- **Short trade and management:** sell the shortest-dated straddle spanning the date. After the release, buy it back (preferred if winning). If the stock moves a lot, **hedge the losing leg as if it were 100 delta.** Over-hedging tends to work because of PEAD and because short-dated options leave no time to reverse. Stocks that report outside the most extreme estimate are least likely to reverse.

### Level 2 — The overnight effect (pp. 106–107)

- S&P index options lose about 0.7% of premium a day, and all of it comes overnight: delta-hedged returns are −1% overnight and +0.3% intraday. It holds for all maturities and moneyness, and for equity options.
- S&P vol since 2000: 10.4% overnight vs 15.9% intraday. You are paid for holding risk you can't hedge while the market is closed.
- **Trade:** don't sell at night and cover in the morning (costs kill it). Sell very short-dated options to span as many nights as possible, e.g. sell daily options the night before, not the morning of expiry.

### Level 2 — FOMC announcements (pp. 107–109)

- The VIX falls about 3% on announcement days and the front VIX future about 1.4%. The fall starts right after the release and lasts about 45 minutes. Similar drops follow CPI, PPI and payrolls.
- Use VIX futures, not options: they trade the implied drop with no realized-vol exposure.
- Equity returns are about 30 times larger on announcement days, mostly in the day and a half **before** the release, when realized vol is below normal.
- **Trade:** buy S&P 500 futures two days before the FOMC release. Sell them just before the announcement and at the same time sell VIX futures. Cover the VIX futures 45 minutes after.

### Level 2 — The weekend effect (pp. 109–110)

- Long equity option portfolios (1996–2007) returned −0.62% over weekends against +0.18% a day otherwise. Returns are negative whenever the market is closed, and more so over long weekends. Market makers don't lower IV enough on Fridays.
- This is a separate edge: single-stock options otherwise have no general short bias.
- **Trade:** on Friday, sell options that expire the next Monday. Time any short-vol trade to include as many non-trading days as possible.

### Level 2 — Volatility-of-volatility premium (pp. 110–112)

- Options on stocks whose IV is itself volatile are overpriced, driven by the volatility of upward vol moves. High vol-of-vol also predicts falling IV.
- Sinclair's VVIX test (2007–2018, not optimized): when VVIX crosses above its rolling 1-year 90th percentile, "sell" the VIX until VVIX returns to its rolling median: 31 trades, 27 winners, +108 VIX points. Below the 10th percentile, "buy": 35 trades, 26 winners, +62 points. Still profitable with VIX futures.
- High VVIX also raises SPX put and VIX call prices and lowers their returns over the following 3–4 weeks.
- **Trade:** VVIX extremely high → sell VIX futures, or sell and dynamically hedge SPX straddles. Extremely low → buy.

### Level 1 — Earnings-induced reversals (pp. 112–113)

- Stocks that run up (or down) just before earnings tend to reverse when the news breaks. Fading the market-adjusted return from 4 to 2 days before earnings and exiting at the close after earnings made 145 bp, vs 22 bp outside earnings (1996–2011). Fading large moves in the week before earnings averaged 1.3% over 2 days.
- **Trade:** the IV crush is more reliable than the reversal, so sell the straddle and shade its delta against the pre-earnings move.

### Level 1 — Pre-earnings announcement drift (pp. 113–114)

- Later reporters drift in the direction of the abnormal returns of industry peers that reported earlier, beyond normal industry beta. The first reporter predicts peers' surprises and returns.
- **Trade:** any directional long-vol structure, since IV also rises into earnings. Preferred: a 1-month 50-delta/20-delta call spread (put spread if bearish).

### Crowding and the February 2018 lesson (pp. 87–91)

- Crowding helps **convergence** trades (with a target price, e.g. value) and eventually destabilizes **divergence** trades (no anchor, e.g. trend). Heavy leverage can destabilize any trade.
- On 5 Feb 2018 the S&P fell 4.2% and the VIX rose 115.6%, about nine times what the usual regression implied. Short-VIX ETNs were wiped out; volatility funds lost a median of about 30%.
- **Rules:** never be so leveraged that you are forced out. ETNs are riskier than ETFs. Avoid products or strategies that *must* trade without discretion, especially when others know what you have to do.

## Chapter 6 — Volatility Positions (pp. 116–148)

The structure doesn't change your average P/L, which comes from the vol edge (Eq. 6.1). It changes the *shape* of the P/L: how often you win, and how bad the tails are. Straddles have fewer disasters than strangles. Sell the skew premium, but not in the cheapest far-OTM puts. Short-dated options carry the most premium and the most risk.

```latex
P/L = \text{vega}\,(\sigma_i - \sigma_r) \quad \text{(short position; } \sigma_i \text{ sold, } \sigma_r \text{ realized)}
```

All simulations hold to expiry unhedged (10,000 GBM paths unless noted). That is the right baseline: adjusted positions carry the same risk at every instant, very short-dated options can't be adjusted, and adjustment styles differ.

### Adjustments: there is no "repair" (pp. 116–117)

A loss is already in your account. Ask "Given what I know now, what position do I want?" and put that on, independent of the original trade. Do the same with winners. **Adjust when the position no longer matches your forecast, not because of past P/L.**

### Short straddle vs short strangle (pp. 117–128)

Setup: $100 stock, 1-year options, 30% IV, zero rates and drift. One ATM straddle ($2,385 premium; about $2,000 strategy-based margin) vs 1.68 × the 70/130 strangle (9-delta put, 23-delta call; $841 premium), sized to equal vega.

| Scenario | Structure | Average | Median | 10th pct | Worst | % profitable | Skew |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Fair (RV = IV = 30%) | Straddle | $8 | $384 | −$2,274 | −$15,321 | 57% | −1.83 |
| Fair (RV = IV = 30%) | Strangle | −$6 | $841 | −$1,994 | −$27,683 | 78% | −4.8 |
| Vol forecast wrong (RV = 70%) | Straddle | −$3,071 | −$2,143 | −$7,069 | −$94,084 | 25% | −4.31 |
| Vol forecast wrong (RV = 70%) | Strangle | −$3,230 | −$1,650 | −$10,085 | −$197,526 | 36% | −4.2 |
| Unexpected +20% drift | Straddle | −$800 | $12 | −$4,712 | −$28,143 | 50% | −1.62 |
| Unexpected +20% drift | Strangle | −$1,106 | $841 | −$6,127 | −$38,830 | 65% | −4.72 |

With real S&P 500 returns (1990–2018, 17.6% vol, a 10-delta 85/134 strangle): worst case −$9,428 for the straddle vs −$16,522 for the strangle, worst decile −$3,356 vs −$4,211, skew −1.32 vs −3.27.

- **Strangles win more often and have a higher median; straddles have smaller tails.** The trade-off holds for any return distribution.
- **The strangle's high win rate is a trap.** It can make you believe you have an edge you don't. A straddle's P/L tracks whether your vol forecast was right. Selling far-OTM strangles "for income" without a vol edge loses eventually.
- The drift loss gap comes mostly from initial delta (straddle −12, strangle −15 per unit; about $264 of expected P/L at these sizes).
- With a real skew the strangle also collects the skew premium, which raises its average but doesn't change the risk ranking.

**If you hedge daily** (RV = IV = 30%), both become much safer and more alike: straddle average $7, worst −$856, worst decile −$242; strangle average $22, worst −$2,170, worst decile −$450. The strangle stays riskier because its vega grows as the stock moves toward a short strike, while a straddle's vega shrinks as the stock moves away. Dynamic hedging adds heavy costs and monitoring; the author advises most non-dealers not to do it.

### Iron butterflies and iron condors (pp. 128–133)

Capped-risk versions of straddles and strangles. The iron versions (all OTM options) are equivalent to the all-call or all-put versions by put-call parity. Tested: iron fly = short 100 straddle + long 70/130 strangle; iron condor = short 80/120 strangle + long 70/130 strangle, both sized to the straddle's vega.

| Scenario | Structure | Average | Median | Worst (= max loss) | % profitable |
| --- | --- | --- | --- | --- | --- |
| Fair (RV = 30%) | Iron fly | −$25 | −$321 | −$2,756 | 46% |
| Fair (RV = 30%) | Iron condor | −$9 | $1,524 | −$3,032 | 58% |
| Vol wrong (RV = 70%) | Iron fly | −$1,530 | −$2,756 | −$2,756 | 20% |
| Vol wrong (RV = 70%) | Iron condor | −$1,643 | −$3,032 | −$3,032 | 26% |

- The wings tame disasters but **you take the maximum loss often**: 26% of the time for the fly and 30% for the condor, even with fair pricing.
- The condor needs more units for the same vega, so its max loss is larger and its max profit ($1,998) smaller.
- **The fly is to the condor what the straddle is to the strangle:** lower win rate, more upside, less downside.
- Both cost more to trade than straddles and strangles.

### Broken-wing structures and one-sided hedging (pp. 133–134)

- A broken-wing fly has only one long wing (e.g. short straddle + long OTM put, the same payoff as a 1×2 call spread).
- Don't hedge only the downside on the belief that crashes are bigger than rallies. S&P daily moves 1990–2018: average up 0.73% vs down 0.76%, 99th percentile 3.87% vs 3.84%, largest 11.58% vs 9.03%. None of the differences is significant.
- Since 1987 the market has overpriced puts. **If you hedge extremes, hedge both tails.**

### Calendar spreads (pp. 134–137)

Purpose: capture the larger premium in short-dated IV. Example: buy the 60-day ATM straddle at 30% IV, sell the 30-day ATM straddle at 40%, hold until the front expires.

| Realized vol | Structure | Average | Median | 10th pct | Worst | % profitable |
| --- | --- | --- | --- | --- | --- | --- |
| 30% | Short 1-month straddle | $261 | $411 | −$574 | −$3,753 | 72% |
| 30% | Calendar | $265 | $260 | −$18 | −$66 | 87% |
| 20% | Short 1-month straddle | $522 | $630 | −$16 | −$2,141 | 89% |
| 20% | Calendar | $223 | $266 | $10 | −$370 | 91% |

- Same edge, far less dispersion: at front expiry the calendar's payoff looks like a butterfly.
- **The catch: a calendar is long vega.** If all IV falls (which is what "vol is overpriced" implies), it underperforms the short straddle. Fixes: weight the legs to be vega-flat, or weight by a "vol beta" of front-month vs second-month IV. Both give up some variance reduction.
- Best regime: a large variance premium and low IV.

### Using the skew (pp. 137–139)

- ATM IV is the best predictor of realized vol, so OTM puts trading above ATM IV carry extra premium. That makes strangles relatively more attractive.
- Rule of thumb: IV at a given delta ≈ a constant × ATM IV. SPX: **10-delta put ≈ 1.45 × ATM; 25-delta call ≈ 0.88 × ATM.** At 30% ATM, the 70 put ≈ 43.5% and the 130 call ≈ 26.4%.
- Strangle priced with that skew, RV = 30%: average $278 (vs −$6 flat), median $1,123, 10th percentile −$1,765, worst −$37,372, 79% profitable.

### Strike choice (pp. 139–143)

1. Short strikes first. Straddles and flies: ATM forward.
2. Strangles and condors: sell the put with the **largest dollar premium over its value at ATM vol**, not the highest IV.
3. Then choose the call strike for the delta or vega profile you want.

Worked example: SPY at 300.48 on 30 Jul 2019, June 2020 expiry, ATM IV 14%. The 210 put has the highest IV (25.3%). Its $1.68 price is almost all skew premium (it would be worth $0.03 at ATM vol), but it carries very little vega. The 260 put has the largest dollar skew premium: market $6.28 vs $2.52 at ATM vol, $3.76 extra.

| Sell $1,000 of vega | Average | Median | 10th pct | Worst | SD | % profitable |
| --- | --- | --- | --- | --- | --- | --- |
| 210/360 strangle (max IV) | $6,600 | $29,400 | $28,670 | −$1,463,400 | $105,400 | 92% |
| 1.2 × 260/335 strangle (max $ premium) | $3,980 | $20,092 | −$37,100 | −$306,928 | $32,430 | 76% |

The max-IV strike looks better on every "typical" statistic and is catastrophic in the tail. Selling teenies is "far more painful" when things go wrong.

### Choosing the hedge strike (pp. 143–146)

Hedges you buy are overpriced (negative EV): a cost of doing business. Pick the cheapest one that caps the loss at your limit. For a short put hedged with a lower put, per contract:

```latex
\text{Max loss} = (K_{short} - K_{long}) \times 100 - \text{short premium} + \text{hedge premium}
```

Example: short the 260 put at $6.28, maximum loss $5,000. Candidates (Table 6.22): 200 put $1.23 → max loss $5,495; **205 put $1.45 → $5,017 (chosen, $145)**; 210 put $1.68 → $4,540; 215 put $1.95 → $4,067.

**Don't roll cheap short-dated hedges.** With the Brenner–Subrahmanyam ATM approximation (Eq. 6.2), two consecutive half-length options cost √2 times one full-length option (Eq. 6.3):

```latex
P \approx 0.4\,S\sigma\sqrt{T} \qquad 2 \times 0.4\,S\sigma\sqrt{T/2} = P \times \frac{2}{\sqrt{2}} > P
```

Rolling only pays if the term structure is steep enough (Eq. 6.4), with σ₁, σ₂ the two sub-period vols and σ the full-period vol:

```latex
\frac{\sigma_1 + \sigma_2}{\sqrt{2}} < \sigma
```

Example: $100 stock, 100 strike, 30% vol: a 2-year put costs $16.8 vs two 1-year puts at $11.9 each, so buy the 2-year. But with 2-year IV at 40% and 1-year IV at 20% (and staying there), the 2-year costs $22.3 vs $8.0 + $8.0, so roll the 1-years.

### Expiration choice (pp. 146–147)

- Choose the expiry with the **most** variance premium when selling and the **least** when buying.
- Short-dated S&P options have the highest premium (1996–2015). Returns from shorting OTM puts are concentrated in the **last few days before expiry**; back months earn almost nothing. "Vega wounds but gamma kills": more risk, more premium.
- So speculators should sell front-month options late in the cycle; hedgers should buy back-month options.

**Chapter rules (p. 148):** OTM structures give higher medians and win rates, which makes luck harder to tell from edge. The highest premium is in short-dated options and in far-OTM puts. OTM calls carry very little.

## Chapter 7 — Directional Option Trading (pp. 149–162)

To trade a directional view with options, price the options with your own drift, then compare strikes on several statistics, not one. Paying the normal variance premium is enough to turn OTM calls into negative-expectation bets even when your drift forecast is right.

### Why "buy the call that pays most if I'm right" fails (pp. 149–150)

$100 stock. Calls: 95 at $8.70, 100 at $5.60, 105 at $3.20, 110 at $1.50. Put $100 into each:

| Strike | Profit if stock ends at $120 | Profit if stock ends at $106 |
| --- | --- | --- |
| 95 | $187 | $26 |
| 100 | $257 | $7 |
| 105 | $369 | −$68 |
| 110 | $567 | −$100 |

The real problem is controlling the damage when you're partly wrong.

### Subjective option pricing (pp. 150–154)

Take the generalized BSM model (the one with a continuous dividend yield) and reinterpret the yield as **your expected drift μ** (over the risk-free rate). The result is not arbitrage-free, but it gives real-world values and statistics (Eqs. 7.5–7.7):

```latex
C = S e^{\mu T} N(d_3) - e^{-rT} X N(d_4), \quad d_{3,4} = \frac{\ln(S/X) + \left(r + \mu \pm \tfrac{\sigma^2}{2}\right)T}{\sigma\sqrt{T}}
```

Sensitivity of the subjective price to your drift estimate (Eq. 7.8):

```latex
\frac{\partial C}{\partial \mu} = T\,S\,e^{\mu T} N(d_3)
```

Example: 1-year calls, $100 stock, 30% vol, 10% drift, zero rates (Table 7.1):

| Strike | BSM price | Subjective price | Edge ($) | Edge (% of BSM) |
| --- | --- | --- | --- | --- |
| 80 | 23.53 | 32.53 | 8.99 | 38% |
| 90 | 17.01 | 24.88 | 7.86 | 46% |
| 100 | 11.92 | 18.49 | 6.57 | 55% |
| 110 | 8.14 | 13.41 | 5.27 | 65% |
| 120 | 5.44 | 9.51 | 4.07 | 75% |

(The book prints the 80-strike BSM price as 22.53; 23.53 is consistent with its other columns.)

- The largest **dollar** edge is in low strikes, but there you may as well buy the stock.
- The largest **percentage** edge is in high strikes: best for a fixed dollar budget, before considering risk.

### Real-world return statistics (pp. 154–158)

```latex
\text{Avg profit} = \text{subjective value} - \text{cost} \qquad P(\text{ITM}) = N(d_4) \qquad P(\text{profit}) = N(d_5), \; d_5 = \frac{\ln\!\left(\frac{S}{X + \text{cost}}\right) + \left(r + \mu - \frac{\sigma^2}{2}\right)T}{\sigma\sqrt{T}}
```

```latex
\text{Median profit} = \max\!\left(S_0 e^{\mu T} - X, 0\right) - \text{cost} \qquad p\text{-th percentile profit} = \max\!\left(S_0 e^{\mu T + \sigma\sqrt{T} N^{-1}(p)} - X, 0\right) - \text{cost}
```

- **Don't use N(d₂) (risk-neutral) as the probability of finishing ITM.** Example: 1-year 110 call, 30% vol, 10% drift: N(d₂) = 32%, real-world N(d₄) = 45%. Over very short horizons vol swamps drift and the two converge.
- Option returns are strongly **positively skewed** even when the underlying is normal. Skew is intrinsic to options; a skewed underlying magnifies it.

### Comparing strikes: the generalized Sharpe ratio (pp. 158–161)

The Sharpe ratio penalizes upside surprises. Hodges' example: two return distributions identical except the best outcome is +35% in A and +45% in B. B is plainly better, yet its Sharpe is lower (0.493 vs 0.50). Use Pezier's GSR, with λ₃ = skewness and λ₄ = kurtosis (Eq. 7.16):

```latex
GSR = SR\left(1 + \frac{\lambda_3}{6}SR - \frac{\lambda_4 - 3}{24}SR^2\right)
```

Positive skew raises the GSR; negative skew and any excess kurtosis lower it. For normal returns it equals the Sharpe ratio.

3-month calls, $100 stock, 10% drift, 30% IV, zero rates (Tables 7.2–7.3). "Fair" means realized vol = 30%. "Overpaid" means realized vol = 22%, roughly the typical variance premium:

| Strike | Median return | Fair: avg return | Fair: P(profit) | Fair: GSR | Overpaid: avg return | Overpaid: P(profit) | Overpaid: GSR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 80 | +10.4% | +11.8% | 52% | 0.34 | +10.6% | 54% | 0.37 |
| 85 | +9.7% | +14.1% | 50% | 0.33 | +10.8% | 53% | 0.33 |
| 90 | +4.2% | +16.9% | 48% | 0.32 | +9.3% | 50% | 0.24 |
| 95 | −13.1% | +20.2% | 44% | 0.31 | +4.9% | 43% | 0.10 |
| 100 | −57.6% | +23.8% | 37% | 0.27 | −2.6% | 36% | −0.04 |
| 105 | −100% | +27.8% | 31% | 0.25 | −13.3% | 26% | −0.19 |
| 110 | −100% | +32.0% | 24% | 0.23 | −26.0% | 18% | −0.21 |
| 115 | −100% | +36.6% | 17% | 0.20 | −39.8% | 11% | −0.21 |
| 120 | −100% | +41.3% | 12% | 0.16 | −53.1% | 6% | −0.06 |

- With fair IV: higher strikes give a higher **average** return; lower strikes give a higher median, probability of profit and GSR. There is no single "best" strike; pick by your own criterion.
- **Overpaying IV by the usual premium makes every call from ATM upward a losing bet,** even with a correct 10% drift. Only the ITM calls keep a positive expectation. IV matters even for purely directional trades, especially for strikes whose IV is far from ATM.

### Discrete forecasts (p. 162)

If your view is a set of discrete outcomes (e.g. a 40% chance of a 25 bp cut, as Eurodollar traders think), value each strike with its own subjective drift. Beware "opinions in, opinions out": predicting the full distribution is usually overconfidence. Volatility is hard to predict; returns are harder.

## Chapter 8 — Directional Option Strategy Selection (pp. 164–185)

The first decision for a directional trade is whether the variance premium is high or low: that tells you whether to be long or short options. Only then pick the structure (by win rate, max gain, max loss) and the strikes (Chapter 7). The author's favorite bullish trade is a 20-delta risk reversal with a 5-delta put as crash protection.

### The building blocks compared (pp. 164–183)

Common setup: $100 stock, expected return 20%, realized vol 30%, IV 30% (flat skew unless noted), 1-year options, zero rates, 100-share contracts, 10,000 simulated paths.

| Structure | Entry | Average | Median | 10th pct | Worst | Best | % profitable | Skew |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Long 100 shares (baseline) | $10,000 | $2,640 | $2,214 | −$1,660 | −$6,260 | $27,220 | 75% | 1.12 |
| Long ATM call | $1,192 debit | $1,516 | $538 | −$1,192 | −$1,192 | $23,068 | 58% | 1.66 |
| Call spread: long ATM / short 20Δ (135) | $904 debit | $819 | $759 | −$904 | −$904 | $2,596 | 58% | 0.01 |
| Short ATM put | $1,192 credit | $706 | $1,192 | about −$843 | −$5,172 | $1,192 | 78% | −2.22 |
| Short put spread: short ATM / long 20Δ (81), flat skew | $811 credit | $422 | $811 | −$1,072 | −$1,089 | $811 | 78% | −1.42 |
| Same put spread, real skew (20Δ put at 40.8%) | $634 credit | $216 | $634 | −$1,404 | −$1,666 | $634 | 76% | −1.52 |
| Risk reversal: short 20Δ put / long 20Δ call, flat skew | $93 credit | $948 | $79 | −$251 | −$3,802 | $22,680 | 85% | 2.69 |
| Same risk reversal, real skew (put 40.8%, call 23.1%) | $330 credit | $1,430 | $366 | $85 | −$3,205 | $27,262 | 91% | 2.69 |
| 1×2 call ratio: long ATM / short 2 × 20Δ | $749 debit | $381 | $190 | −$749 | −$15,230 | $3,140 | 52% | −1.10 |

(The book prints the short put's 10th percentile as "−$8,43"; about −$843 is the reading consistent with its other figures.)

### When to use each

- **Long call** ≈ long stock with a stop at the strike, except it can't stop you out of a trade that later recovers. That is what the premium pays for. **Single options give the best match between being right and making money** (p. 185).
- **Long call spread** ≈ long stock with a stop and a profit target; extremes and skew disappear. In indices you usually sell the short strike below ATM vol; elsewhere often above it. Psychological benefit: the short strike is a built-in profit target, so you don't need the discipline to hold an OTM call for the big move.
- **Short put** = preferring a high chance of a smaller profit over a larger average profit and positive skew.
- **Short put spread** is the most conservative directional trade: high win rate, high median, capped loss. But the long wing usually has higher IV (S&P 20Δ put ≈ 1.36 × ATM IV), which roughly halves the average profit in the example.
- **Risk reversal:** initial delta about 40, but it behaves like stock in big moves. With a real skew you sell the rich put and buy the cheap call (S&P 20Δ call ≈ 0.77 × ATM IV). **Author's favorite bullish position:** the skewed risk reversal plus a long 5Δ put (IV ≈ 1.7 × ATM, i.e. 51%, costing $1.28), leaving a $202 credit. Limited downside, large upside, and it harvests the skew premium.
- **1×2 ratio (long one, short two): avoid.** It needs a correct forecast of both direction and vol, and "financing" the long option with two shorts buys unlimited risk. "There are no free option positions."

### Covered calls (pp. 169–175)

A covered call (long stock + short call) is synthetically a short put. It is a rare retail strategy that works: equity-like returns with lower risk.

| CBOE index, Jun 1988–2019 | Annual return | Volatility | Max drawdown | Skew |
| --- | --- | --- | --- | --- |
| BXM (SPX + slightly OTM 1-month calls) | 8.5% | 12.6% | 40.1% | −0.67 |
| BXY (2% OTM calls) | 8.6% | 12.6% | 40.1% | −0.67 |
| BXMD (30-delta calls) | 10.3% | 14.7% | 46.9% | −0.46 |
| S&P 500 with dividends | 7.7% | 17.3% | 56.8% | −0.29 |

**Where the profit comes from:** equity exposure (the call's delta × the stock return) plus the variance premium (vega exposure). Example: $100 stock, 10% drift, realized vol 15%; sell a 1-year ATM call at 20% IV for $7.97, which is $2.00 above its value at 15%. Delta at realized vol is 0.47, so about 4.7% comes from the stock and 2.0% from the vol premium: 6.7% expected, with lower volatility than the stock.

- With no variance premium, a covered call just earns delta × stock return. **Selling options only makes sense if a premium exists.**
- Vol-premium capture peaks for strikes **just above spot** (maximum vega); equity capture rises with the strike. More confident in the vol premium → sell just above ATM. More confident in the stock's return → sell further OTM.
- Value, low-beta and small-cap stocks tend to outperform but have the lowest variance premia (momentum stocks are the exception). You trade off delta return against vol premium.
- **Timing signal:** a high variance premium predicts high future stock returns (index and single stocks). Enter covered calls when the premium is high.
- Covered call vs cash-secured short put: same payoff at the same strike, but some accounts can only write calls, typical strikes differ, and OTM puts collect skew premium.

### The risk reversal is not a good skew trade (pp. 180–181)

P/L from a change in skew (Eq. 8.1):

```latex
\text{Profit} = \text{Vega}_{call}(\sigma_{call,new} - \sigma_{call,old}) + \text{Vega}_{put}(\sigma_{put,old} - \sigma_{put,new})
```

1-month 20Δ risk reversal on a $100 stock (91 put at 40.8%, call at 23.1%): skew flattening of 1, 2 or 3 vol points on each side earns $18, $35 or $52. But the stock's normal daily move ($1.50 at 30% vol) makes the position lose $94 or gain $16, about $55 of noise a day. The skew signal is swamped. **To collect skew premium, sell a put spread** (still short skew), not a ratio or a risk reversal.

### Backspread as a crash hedge (pp. 183–185)

The useful ratio is the reverse: **buy two far-OTM puts, sell one closer put** as a cheap catastrophe hedge that leaves you long vega and long options in a crash. A slow decline can leave you short gamma and paying theta, but slow moves give you time to rebalance.

Example: SPY at 299 on 23 Oct 2019 (ATM IV 11.4%). Sell the 15 Nov 266 put at $0.16 and buy two 258 puts at $0.10 each, net $0.04. Compare with one 241 put for the same $0.04. Risk slides with deliberately pessimistic IV assumptions:

| SPY move | Assumed IV | P/L, single 241 put | P/L, 258/266 1×2 put spread |
| --- | --- | --- | --- |
| −10% | 30% | $65 | $42 |
| −20% | 80% | $2,070 | $2,560 |
| −30% | 120% | $4,650 | $5,300 |

The single put is slightly better in a small crash; the backspread protects significantly better in a severe one. Judge a crash hedge by how it does in the crash, not by its overall distribution. Don't use regression-based IV estimates for tail scenarios; assume pessimistic numbers.

**Chapter rules (p. 185):** variance and skew premia matter most even for directional trades. Spreads reduce your dependence on the variance premium and act as stops or targets, but predicting a range consistently is probably too hard.

## Chapter 9 — Trade Sizing (pp. 186–216)

Size with the Kelly criterion, then make three corrections: shrink for negative skew (most short-option trades), shrink much further for estimation error, and control drawdowns by trading full Kelly on only part of the account with a trailing stop on account value. Risk management can't create edge, but bad sizing can destroy it.

### Kelly: what it gives you (pp. 186–187)

- **Good:** maximizes long-run growth; minimizes the expected time to any goal; can't go bankrupt (you bet a fraction); depends only on current bankroll; essentially unbeatable.
- **Bad:** the best bets are uncomfortably large; volatility and drawdowns are big; because of compounding, equal numbers of wins and losses can leave you down.
- Having another goal (e.g. maximizing the chance of reaching a target by a date) is legitimate. Disliking the volatility doesn't make the math wrong.

### Discrete outcomes: a small tail changes everything (pp. 187–190)

Bet a fraction f on outcomes Wᵢ with probabilities pᵢ and maximize the expected log growth (Eqs. 9.1–9.2):

```latex
G = \prod_i (1 + f W_i)^{p_i} \qquad \max_f \; \sum_i p_i \log(1 + f W_i)
```

- **Case 1:** 55% win $1, 45% lose $1 → f\* = 0.10.
- **Case 2:** 55% win $1, 43% lose $1, **2% lose $3** → f\* ≈ 0.05, and growth turns negative above f ≈ 0.10. (The book prints 0.5; its own numbers give 0.05.)
- A 2% event is easy to miss in historical data. Miss it and you bet at Case 1's size, which in reality has zero or negative growth.

### Continuous outcomes and skew (pp. 190–195)

With trade payoff g(X) per unit bet, maximizing E\[ln(1 + f g(X))\] gives E\[g / (1 + f g)\] = 0 (Eq. 9.8). Expanding, with μ the mean payoff, σ² its variance and λ₃ the third raw moment:

```latex
0 = \mu - f(\mu^2 + \sigma^2) + f^2\lambda_3 - \dots
```

First-order (Eq. 9.16) and the usual small-μ approximation (Eq. 9.17):

```latex
f_{max} \approx \frac{\mu}{\mu^2 + \sigma^2} \approx \frac{\mu}{\sigma^2}
```

Keeping the third term and taking the root that reduces to Kelly when skew is zero (Eqs. 9.19 and 9.25; real solutions need (μ² + σ²)² > 4λ₃μ):

```latex
f_{max} = \frac{\mu^2 + \sigma^2 - \sqrt{(\mu^2+\sigma^2)^2 - 4\lambda_3\mu}}{2\lambda_3} \;\approx\; \frac{\mu}{\mu^2+\sigma^2} + \frac{\lambda_3\,\mu^2}{(\mu^2+\sigma^2)^3}
```

**Rule: negative skew lowers the optimal size; positive skew raises it.** Size short-option strategies below the standard Kelly number and long-option strategies above it.

### Estimation error: how sure are you that f > 0? (pp. 195–201)

Your Kelly ratio is an estimate with a sampling distribution. Fractional Kelly cuts variance, but it does not protect you if the true f is negative. By the delta method, with n trades, sample mean μ̂, variance σ² and third central moment λ₃ (Eqs. 9.36–9.38):

```latex
\text{sd}(\hat f) = \sqrt{\frac{\frac{1}{\sigma^2} + \frac{2\hat\mu^2}{\sigma^4} - \frac{2\hat\mu\lambda_3}{\sigma^6}}{n-1}} \qquad P(f < f^*) = \Phi\!\left(\frac{f^* - \hat f}{\text{sd}(\hat f)}\right)
```

Φ is the standard normal CDF. For normal returns drop the λ₃ term; negative skew (λ₃ < 0) widens the uncertainty. (The book prints the probability with the numerator's sign flipped; the form here reproduces its own 7% and 25% results.)

**Worked example (pp. 198–200):** a real short-vol strategy, 1,000 trades, mean $0.059, SD $1.137, strongly negative skew.

- Kelly estimate f = 0.059 / 1.137² = 0.046, with standard deviation 0.031: only 1.4 SD above zero.
- **7% chance the true Kelly ratio is negative.**
- Betting half-Kelly still leaves a **25% chance of over-betting into negative growth** (that happens when the true f is below about half the estimate).

Scale factor on the estimated Kelly ratio needed for a given chance of over-betting (Tables 9.2–9.3):

| Chance of over-betting you accept | Scale factor, actual (skewed) returns | Scale factor if returns were not skewed |
| --- | --- | --- |
| 10% | 0.048 (about 1/20 Kelly) | 0.21 |
| 15% | 0.23 | 0.36 |
| 20% | 0.37 | 0.48 |

Most of the needed shrinkage comes from the negative skew. This matches professional gamblers' practice of betting small fractions of Kelly.

### Fractional Kelly and drawdowns (pp. 201–204)

Growth rate when trading a fraction f of Kelly (Eq. 9.39); full Kelly (f = 1) maximizes it:

```latex
GR(f) = \left(f - \frac{f^2}{2}\right)\frac{\mu^2}{\sigma^2}
```

Probability of reaching target B before stop A (as multiples of starting capital), and the expected time to exit (Eqs. 9.40–9.41). The probability does not depend on μ or σ:

```latex
P(A,B) = \frac{1 - A^{1-2/f}}{B^{1-2/f} - A^{1-2/f}} \qquad E[T] = \frac{1}{GR}\ln\!\left(\frac{B^{P(A,B)}}{A^{P(A,B)-1}}\right)
```

Computed from Eq. 9.40 for A = 50%, B = 200% (the book shows this as Fig. 9.8): full Kelly 67%, ¾ Kelly 76%, ½ Kelly 89%, ¼ Kelly 99%. The price is time: with μ = 5% and σ = 30%, Eq. 9.41 gives an expected exit time of about 17 years at full Kelly against 52 at half Kelly. **If drawdown is your main risk, be very cautious.**

### Stops (pp. 204–212)

Stops don't just truncate losses; they reshape the whole distribution and usually **lower the average**. Trades that would have recovered get stopped out.

Simulation: normal trade returns, mean 10%, SD 15%, checked daily for a year:

| Rule | Mean return | Median return |
| --- | --- | --- |
| No stop | 10.0% | about 10% |
| Fixed stop at −15% | 9.6% | 8.6% |
| Trailing stop 15% below the high | 9.4% | 8.0% |

The common arguments, checked:

- *"Stops limit losses."* True per trade, an illusion in aggregate.
- *"Stops are discipline."* Discipline means applying a sound method consistently. Diligently executing a bad idea loses faster.
- *"Risk the same 1–2% on every trade."* Wrong: trades differ in risk and return. Sizing is a separate decision from the exit.
- *"A predefined exit."* Sensible, but a price-only stop assumes the move will continue, so **a price stop is a trend-following bet**. Fine for momentum trades, harmful for mean-reversion trades.

**Rule: never exit a position that a trader with the same strategy and no position would want to enter.** Exit when you are wrong, which is not the same as losing money. Sometimes losing means you now have more edge.

Placement: avoiding obvious levels (round numbers, prior highs and lows) matters little in electronic markets. Balance too close (costs, whipsaws) against too far (no protection). Theory doesn't help; **test stop levels empirically for each strategy.**

### Combining Kelly with a stop: the subaccount method (pp. 212–215)

Split the account into a cash part and a risky part, and trade the risky part at full Kelly.

- **Fixed:** never move profits to the cash part. You can never lose more than the subaccount.
- **Trailing:** keep the cash part a constant percentage below the account's peak, i.e. a trailing stop on account value.

Example: $100 account, strategy μ = 5%, σ = 30%, 10,000 simulated years. Quarter Kelly on the whole account gives growth 0.0061. A full-Kelly subaccount with the same expected gain must start at $43.70, from Eq. 9.42 (Wᵣ e^(GR) − Wᵣ = $0.61 with full-Kelly GR = 0.0139; the book misprints this as 0.139). The trailing version trades 43.7% of the account at full Kelly.

| Statistic | Quarter Kelly | Subaccount, fixed max loss | Subaccount, trailing % |
| --- | --- | --- | --- |
| Average ending value | $101.70 | $102.20 | $117.13 |
| 10th percentile | $91.70 | $86.30 | $89.30 |
| 90th percentile | $111.10 | $120.90 | $153.40 |
| Worst | $78.30 | $68.75 | $69.36 |
| Best | $129.50 | $187.60 | $305.60 |
| Average max drawdown | 9% | 12% | 12% |
| Worst max drawdown | 26% | 38% | 30% |

**Verdict: full Kelly on a percentage-based (trailing) subaccount is the best of the three by every criterion the book considers.** It keeps Kelly's upside while protecting capital almost as well as the conservative options.

**Chapter rules (p. 215):** adjust Kelly for skew; quantify the uncertainty in your Kelly estimate and scale so the chance of over-betting is acceptable; split the account and apply full Kelly to the risky part.

## Chapter 10 — Meta Risks (pp. 217–225)

Market risk is under your control; the dangerous risks come from outside the market: currency, fraud, rule changes and counterparties. You can't avoid them, so check everything that can be checked and don't depend on any single country, currency or institution. The chapter is mostly historical cases; only the lessons are kept here.

| Risk | Case in the book | Lessons |
| --- | --- | --- |
| Currency and inflation | Hyperinflations (Zimbabwe, Germany 1923, Venezuela 2018); 17% inflation even in New Zealand in the 1970s. Bitcoin's 2018 vol was 68% vs 6–7% for EUR/USD and USD/JPY | Unavoidable, but diversify it. When trading isn't producing real returns, invest elsewhere. Crypto is a speculative instrument, not a currency |
| Rogue trading | Barings (1995): a hidden error account, short Nikkei straddles, the Kobe earthquake, £827m lost | Never let one person be both trader and risk manager. Traders must not be able to create accounts. Don't invest in what you don't understand; the reported profits were impossible for that arbitrage |
| Market manipulation | Sumitomo's "Mr. Copper" (1995): held about 5% of world copper, about $1.8bn lost | Know the margin a position needs. Beware illiquid, opaque instruments. Ask: is it plausible to make this much in this product? |
| Fraud | Madoff: a claimed split-strike conversion (collar) earning 12% a year in all markets; a $50bn Ponzi scheme | Check that returns are plausible for the stated strategy and liquidity. Reputation is no protection. Only invest with a separate third-party administrator and custodian |
| Contract or index changes | EURO STOXX 50 methodology change shifted the dividend yield and forward basis by about 50% (the author's largest one-day loss). UVXY cut leverage from 2× to 1.5× in 2018, a 25% drop in expected future vol | Know which contract specifications can be changed |
| Arbitrage counterparty | Winning arbitrage bets concentrated with one bookmaker who couldn't pay | Keep counterparty exposure flat |

**Summary rules (p. 225):** separate compliance, trading and risk management; never invest in a strategy you don't understand; avoid illiquid products and situations; diversify across institutions, currencies, managers and countries.

## Appendix 3 — Execution (pp. 248–255)

For an active trader the costliest execution mistake is missing a profitable trade to save a little spread. Value the trade at the price you would actually get (the bid when selling, the offer when buying), and be patient only when the market is moving toward you.

### Cost components, from most to least visible (pp. 248–250)

| Cost | Visible? | Notes |
| --- | --- | --- |
| Commissions and fees | Yes, fixed | Part of the strategy; plan for them when testing |
| Bid-ask spread | Partly | Depends on order size; quoted size isn't the true spread |
| Price change (decision to fill) | Yes, variable | Usually favorable on entry, random on exit |
| Market impact | No | Temporary (the book refills) plus permanent (your trade carries information) |
| Opportunity cost | No | Profit lost on trades never filled |

### The spread depends on size (pp. 250–252)

- UVXY order book, 10 Aug 2016: best bid 20.64, best offer 20.65 for 800 shares, so the spread is $0.01 for up to 800 shares. Buying 5,000 averages 20.6692 and selling 5,000 averages 20.608, an effective spread of about $0.061.
- In options the real spread is often **tighter** for small size: a screen of 9.0 bid / 9.5 offer (100 each) may trade 5 lots at 9.2 / 9.3. "Fish" with a small order to find it. But don't expect to sell 1,000 at 9.2.
- Rules: an infinitesimal order fills at the mid; demanding a fill means paying the spread; the bigger the order, the further from the mid you go.
- Slicing an order isn't automatically cheaper because of permanent impact. Above about 1% of volume in the period, use a broker's execution algorithm (e.g. VWAP). Below that, how you split hardly matters.
- VWAP algorithms minimize market impact, but not **timing cost**, which matters most to an active trader.

### Timing: patient or aggressive? (pp. 253–255)

- **Selling into a rising market, or buying into a falling one: be patient** and let the price come to you.
- **Trading with the expected move (buying before an expected rally): be aggressive** and take the offer.
- Example, the FOMC trade from Chapter 5: VIX futures tend to rally in the 15 minutes before the announcement and fall right after. So sell passively on the offer before, and buy back passively on the bid after.

### Worked example: selling a pre-earnings straddle (pp. 254–255)

On the open the day before earnings, the straddle is 2.10 bid / 2.50 offered (100 each); you want to sell 20. Backtests say it will be worth about 1.00 after the release.

1. Offer all 20 at the mid, 2.30. IV usually rises into the release, so you can let the market come to you.
2. If not filled, offer 1 lot and walk the price down until it fills.
3. Offer the other 19 slightly better than that fill.
4. If still not filled, **hit the 2.10 bid**. The expected profit from the bid (1.10) is too large to risk missing over 0.20 of price improvement.

## Strategy comparison

Every structure the book analyzes, side by side. Win rates come from the book's simulations or backtests and assume its stated setup (mostly 1-year options, IV = RV = 30%, held to expiry); treat them as shapes, not forecasts. "Width" = distance between strikes × 100.

| Strategy | Use when | Structure (book's version) | Max profit | Max loss | Book's evidence | Management |
| --- | --- | --- | --- | --- | --- | --- |
| Short straddle | IV above your RV forecast | Sell ATM call + ATM put | Premium | Unlimited | 57% win; smallest tails of the naked shorts | Adjust only when your forecast changes |
| Short strangle | Same, plus skew premium | Sell the put with the largest $ skew premium + an OTM call | Premium | Unlimited | 78% win; much fatter tails | Don't pick the highest-IV put; the high win rate can hide a lack of edge |
| Iron butterfly | Short vol with capped risk | Short ATM straddle + long OTM strangle | Net credit | Width − credit | 46% win; max loss 26% of the time | Costs more to trade |
| Iron condor | Same, wider profit zone | Short OTM strangle + long further-OTM strangle | Net credit | Width − credit | 58% win; max loss 30% of the time | Hedge both tails, not just puts |
| Straddle calendar | Front-month IV rich vs back month | Sell 1-month ATM straddle, buy 2-month ATM straddle | Varies (butterfly-like at front expiry) | Limited if IV holds; long vega | 87% win vs 72% for a naked short straddle | Weight vega-flat or by vol beta; best with a big premium and low IV |
| Pre-earnings long straddle | IV run-up before earnings | Buy shortest straddle spanning earnings 3–10 days before | Unlimited | Premium | 43% win, win/loss 1.70 | Exit before the release |
| Earnings short straddle | IV crush after earnings | Sell shortest straddle spanning earnings, just before release | Premium | Unlimited | 64% win, win/loss 0.69 | Buy back after; if a big move, hedge the losing leg as 100Δ |
| Weekend / overnight short | Options decay most when markets are shut | Friday: sell options expiring Monday; sell dailies the night before | Premium | Unlimited | Weekend −0.62% vs +0.18%/day for long options | Span as many closed periods as possible |
| Vol-factor straddle book | Fundamentals predict vol returns | Long straddles on value names, short on growth names, weekly | Varies (many legs) | Unlimited on the short legs | Combined Sharpe 1.44 (2000–2012) | Rebalance weekly; multi-factor rank |
| VIX futures trades | Contango, FOMC, extreme VVIX | Short in contango; short from just before FOMC to 45 min after; short when VVIX > 90th pct | Varies | Unlimited | VVIX rule: 27 of 31 trades won | Exit FOMC trade 45 min after; VVIX trade at median |
| Long call | Bullish, IV not rich | Buy 1 call | Unlimited | Premium | 58% win (ATM); best link between being right and profiting | If IV is overpaid, only ITM calls stay positive (Table 7.3) |
| Bull call spread | Bullish with a target | Long ATM, short 20Δ (PEAD: short-dated 40Δ/10Δ; pre-EAD: 1-month 50Δ/20Δ) | Width − debit | Debit | 58% win; no skew in P/L | Short strike = profit target |
| Bear put spread | Bearish, e.g. after an earnings miss | Long 50Δ put, short 20Δ put | Width − debit | Debit | Suggested for PEAD; no separate stats | Also sells the expensive skew |
| Short put / covered call | Mildly bullish, IV rich | Sell ATM put, or stock + call just above ATM | Premium (+ upside to strike) | Strike − premium | 78% win; BXM 8.5%/yr at 12.6% vol vs S&P 7.7% at 17.3% | Enter when the variance premium is high |
| Bull put spread | Most conservative bullish trade | Short ATM put, long 20Δ put | Credit | Width − credit | 78% win (76% with real skew) | Sell put spreads to harvest skew |
| Risk reversal + 5Δ put | Bullish and skew is rich (author's favorite) | Short 20Δ put, long 20Δ call, long 5Δ put | Unlimited | Capped by the 5Δ put | 91% win before the 5Δ put, with real skew | Not a way to trade skew changes |
| Put backspread | Cheap crash hedge | Sell 1 OTM put, buy 2 further-OTM puts | Large in a crash | Small debit; worst at the long strike | Beat a single put at −20% and −30% | Rebalance if the decline is slow |
| 1×2 ratio (long 1, short 2) | Avoid | Long ATM call, short 2 × 20Δ | Width − debit | Unlimited | 52% win; worst −$15,230 | "No free option positions" |

## Cheat sheet

The rules and numbers worth memorizing, in the order you use them on a trade.

**1. Edge**

- Expected P/L of any hedged option position = vega × (IV − realized vol). No vol mispricing, no edge, whatever the structure.
- Implied vol is usually too high: VIX ≈ 4 points above the next 30 days' realized vol, 85% of the time. Default to selling; "if in doubt, hands out."
- Before every trade ask: why is this available to me? Risk premia persist; inefficiencies decay (half-life 6 months to 5 years) and should be pressed hard while they last.
- Sell into uncertainty: earnings, weekends, overnight, high vol-of-vol, wide analyst dispersion.
- Best environment to sell: mid-level VIX. Low VIX = high gamma, poor return on margin. High VIX = good average, ugly tails.

**2. Structure**

- Decide long vs short options from the variance premium first; structure second; strike third.
- Straddles: fewer disasters. Strangles: higher win rate, fatter tails, and a win rate that can hide a missing edge.
- Wings (flies, condors) cap the loss but you will take the max loss 25–30% of the time.
- Hedge both tails or neither: daily up and down moves in the S&P are statistically the same size.
- Avoid long 1 / short 2 ratios. For crash protection, the reverse (short 1 / long 2 further out) beats a single far-OTM put in a big crash.
- Directional: single options track your forecast best; spreads reduce dependence on IV and give a built-in target. Favorite bullish trade: short 20Δ put / long 20Δ call / long 5Δ put.

**3. Strikes and expiries**

- Short strike for strangles and condors: the put with the largest dollar premium over its ATM-vol value, not the highest IV. Then pick the call for your delta or vega target.
- SPX skew multiples of ATM IV: 5Δ put ≈ 1.7×, 10Δ put ≈ 1.45×, 20Δ put ≈ 1.36×, 25Δ call ≈ 0.88×, 20Δ call ≈ 0.77×.
- Sell short-dated options, ideally in the last days before expiry; buy hedges in back months. Don't roll short-dated hedges unless (σ₁ + σ₂)/√2 < σ.
- Hedge wing: the cheapest strike that keeps max loss under your limit.
- Probability of finishing ITM is N(d₄) with your drift, not the risk-neutral N(d₂).

**4. Sizing**

- Kelly fraction ≈ μ / σ². Lower it for negative skew (short options), raise it for positive skew.
- Quantify uncertainty. In the book's short-vol example (Kelly estimate 1.4 SD above zero), half-Kelly still had a 25% chance of over-betting; a 10–20% risk of over-betting needed about 1/20 to 1/3 Kelly.
- Best drawdown control in the book: full Kelly on a subaccount (about 44% of capital) with a trailing stop on account value.
- Chance of doubling before halving: full Kelly 67%, half Kelly 89%, quarter Kelly 99%.

**5. Exits and adjustments**

- There is no "repair". Ask what position you want now, ignoring past P/L.
- Never exit a position a trader with your strategy and no position would want to enter.
- Price stops are trend-following bets: fine for momentum trades, harmful for mean reversion. Test stop levels empirically.
- Earnings shorts: buy back after the release; if the stock gaps, hedge the losing leg as 100 delta.

**6. Execution**

- Never miss a good trade to save part of the spread. Value trades at the bid (selling) or offer (buying).
- Patient when the market is coming to you, aggressive when it is moving away.
- Option spreads are often tighter than the screen for small size: fish with one lot, then work the rest.

**7. Quick math**

- Daily move ≈ annual vol / 16. ATM option ≈ 0.4 × S × σ × √T.
- Not seen in n periods → at most 3/n per period (95%). Five samples bracket the median 94% of the time.
- Analyst range to mean: (l + 4m + h)/6 if you trust the analyst, (l + m + h)/3 if not.
