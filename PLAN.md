# Plan

Open work only. Each step says when it is done; write its result here, then move what was learned to `docs/EXPERIMENTS.md`.

1. **Decide whether to trade real money at all with 1,000 $.** PPI's answer (David, 2026-12-22): calls, puts, long straddles, long strangles, puts sold against cash and covered calls. No spreads. What that means is in section 9 of the experiments log.
   Done when: the paper account has shown a profit after step 3, or David decides otherwise.
2. **Rerun `trading_system.py replay` once the missing prices are in**, and update sections 5 and 9 of the experiments log.
   Done when: about 36 sessions have a forecast instead of 12.
3. **Run the paper account every trading day** until it has at least 30 closed trades.
   Done when: the closed trades' total P/L can be compared with their total EV. Until then the results say nothing about skill.
4. **Compare the forecast with implied volatility on more data.** `trading_system.py replay` prints it.
   Done when: 60 sessions after the earnings of January 2027 are in. If the options' own volatility is as close as the model's, there is no edge to trade and the selection has to change.
5. **Earnings.** Trades never span a report, and the earnings date comes from Finviz, whose cache is only as new as the last click on "Fetch Finviz".
   Done when: the confirmed January dates are in the cache (one click in early January).
6. **Judge the news step.** Its ratings are stored only for the current day.
   Done when: after about 60 days of saved ratings, realized volatility after "medium" and "high" days is compared with "low" days. Needs a dated log of the ratings first.

Not planned, on purpose: a broker connection, calendars (they need a model of how implied volatility moves), directional trades from the pasted CNN-LSTM notebooks (see the experiments log).
