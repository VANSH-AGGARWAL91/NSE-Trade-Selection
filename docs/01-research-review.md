# Phase 1: Research Review

Date: 25 December 2026. Status: complete, for review. No code has been written.

## How far to trust this review

Most papers were read as abstracts and extracted excerpts, not cover to cover. The opening-range paper, the Indian index-rules paper, the NSE rule pages and the Upstox documentation were read as longer excerpts from the source itself. Items marked † come from general knowledge and have not been checked against a source.

**Evidence grades**

| Grade | Meaning |
|---|---|
| A | Credible research, and directly relevant to choosing stocks within a day |
| B | Credible research, but from another market, horizon or asset |
| C | Only practitioner, vendor or conflicted-author evidence |
| D | Credible evidence against it, at least as a stand-alone rule |
| N | No credible evidence found in this review |

No grade means "profitable on NSE". I found no peer-reviewed study testing intraday stock selection on NSE stocks. That gap is why our own backtest matters.

## 1. Main findings

1. **Choosing the stock matters more than the chart pattern.** In a study of 7,000+ US stocks (2016 to 2023), a 5-minute opening range breakout on all stocks returned 29% in total. The same rule restricted to the 20 stocks with the highest opening relative volume returned 1,637%, with a Sharpe ratio of 2.81 [1]. Two of the authors run trading-education or research businesses, and a trader running it live reported worse results because of slippage at the open [2].
2. **How much a stock will move is far more predictable than which way.** Volatility clusters, and models built on past daily, weekly and monthly ranges forecast it well [3]. Direction is weakly predictable at best.
3. **Popular indicators fail as stand-alone signals.** Of 7,846 intraday rules tested on 5-minute US index-ETF data, none stayed profitable after correcting for the number of rules tried [4]. Across 23 developed and 18 emerging markets, low transaction costs quickly removed the value of many rules [5].
4. **Indian evidence points the same way.** On Nifty Bank, the best of 74 rules fell from a Sharpe ratio of 1.08 in-sample to 0.37 out-of-sample, and only 7 of 74 beat buy and hold. RSI rules were the weakest family on both indices [6]. That journal's peer-review standard is unverified. An earlier Indian study found moving-average returns could not be fully exploited after costs [7].
5. **Waiting for confirmation has a price.** In the US study, the Sharpe ratio fell from 2.81 with a 5-minute range to 1.43 at 15 minutes and 0.21 at 30 minutes [1]. The decision time must be tested, not assumed.
6. **News changes what a price move means.** Moves driven by news tend to continue, and moves without news tend to reverse [8].
7. **Most people lose at this.** SEBI found 71% of individual intraday traders in the equity cash segment lost money in FY23, rising to 80% among those making more than 500 trades a year [9]. In Taiwan, fewer than 1% of day traders were reliably profitable [10].

## 2. Method by method

Each table gives the formula, why it might help, its limits, what it overlaps with, how we would test it, and a grade.

Notation: C, H, L, V are close, high, low and volume. ATR is the 14-day average true range.

"IC test" means: each day, rank all eligible stocks by the feature, then measure the rank correlation with what happened after the decision time. "Bucket test" means: compare outcomes across five groups sorted by the feature.

### A. Trend and momentum

| Method | Formula and mechanism | Why it might help | Limits | Overlap | Test | Grade |
|---|---|---|---|---|---|---|
| RSI | 100 − 100/(1+avg gain/avg loss). Bounded measure of recent gains against losses | Flags strong or stretched moves | Same reading can mean "strong" or "overbought" | ROC, MACD | IC test, both signs | D [4][6] |
| MACD | EMA12 − EMA26, with an EMA9 signal line | Shows trend acceleration | Lags; not comparable across prices unless divided by ATR | EMA, ROC | IC test after ATR scaling | D [4] |
| ADX/DMI | Smoothed directional movement / ATR; ADX averages \|+DI − −DI\|/(+DI + −DI) | Separates trending from choppy stocks | Slow; no direction in ADX itself | ATR, EMA slope | Bucket test on trend persistence | N |
| EMA 9/15/20/50/200 | EMAₜ = αCₜ + (1−α)EMAₜ₋₁, α = 2/(n+1) | Longer-term context | Five EMAs are nearly one signal | Each other, MACD | One combined trend feature, IC test | D alone [6][7] |
| ROC | Cₜ/Cₜ₋ₙ − 1 | Simplest momentum measure, no tuning | Noisy over short windows | All of the above | IC test at several windows | B |
| Intraday momentum | First half-hour return predicts the last half-hour | Direct intraday evidence | R² only 1.6%; index-level; US ETF. Significant in 12 of 16 developed markets; I found no Indian test | Opening range | Repeat the regression on NIFTY | B [11][12] |
| Same-time-of-day pattern | A stock's return in a half-hour slot repeats at daily multiples for up to 40 days | Cross-sectional and intraday | Effect is small; authors caution retail investors against trading it | Little | IC test per slot | B [13] |
| Multi-timeframe agreement | Sign agreement of trend at 5m, 15m, daily | Filters trades against the larger trend | Timeframes share the same data, so agreement is partly automatic | EMA, ROC | Added value over daily trend alone | N |

### B. Volume and institutional activity

| Method | Formula and mechanism | Why it might help | Limits | Overlap | Test | Grade |
|---|---|---|---|---|---|---|
| RVOL (time-of-day) | Volume so far today / average volume by the same minute over the past 14 to 20 days | Best single evidence for finding stocks "in play" | Block trades and index rebalancing distort it; no direction | Volume spikes, news | Bucket test on later range and hit rate | A [1] |
| Volume spike | Volume z-score against the same time slot | Same idea on a single bar | One print can trigger it | RVOL | Added value over RVOL | B |
| High-volume premium | Stocks with extreme daily volume later earn higher returns | Supports volume as information | Days to weeks, not intraday; Indian result not confirmed | RVOL | Lagged daily-volume IC | B [14] |
| VWAP | Σ(price×V)/ΣV from the open | Shows whether the average buyer today is in profit | Main supportive study is by the same conflicted authors, on QQQ | Opening return | IC of (C−VWAP)/ATR beyond opening return | C [15] |
| Anchored VWAP | VWAP from a chosen event | Holder cost basis since results | Anchor choice invites hindsight | VWAP | Earnings-day anchors only | N |
| Price-volume divergence | Price makes a new high, volume does not | May flag weak moves | Many definitions, easy to overfit | RVOL | One fixed definition | N |
| OBV, A/D line, Chaikin Money Flow | Volume signed by close direction (OBV) or by close location in the range (A/D, CMF) | Rough proxy for buying pressure | Guess trade direction from bars | Each other, ROC | Only CMF, added value | N |
| Order-flow imbalance | Change in bid size less change in ask size | Strongly tied to price changes at the same time | Needs order-book history, which we lack | Spread, depth | Collect live, study later | B [16] |
| Volume Profile | Volume by price level | Shows prices where trading concentrated | Exact version needs ticks; from 1-minute bars it is approximate | VWAP, support/resistance | Distance to the high-volume price | N |

### C. Breakouts

| Method | Formula and mechanism | Why it might help | Limits | Overlap | Test | Grade |
|---|---|---|---|---|---|---|
| ORB 5/15/30 | Price leaves the first n-minute high-low range | Ties to the overnight information release | US edge came from the RVOL filter. A vendor test of a 15-minute ORB on Nifty lost money in all nine versions (search summary only; page could not be opened) | RVOL, opening return | Each n, with and without RVOL | A with RVOL, D alone [1][17] |
| Previous day high/low | C against H or L of day t−1 | Widely watched level | Watched does not mean predictive | 52-week high, ORB | Outcome after break vs matched non-break | N |
| Previous week high/low | Same, weekly | As above | Fewer events | Previous day level | As above | N |
| Nearness to 52-week high | C / 52-week high | Beat past returns as a momentum predictor in US stocks | Monthly horizon | Daily trend | IC test | B [18] |
| Bollinger squeeze | Bandwidth 4σ₂₀/SMA₂₀ at a low percentile | Low volatility tends to be followed by higher | Gives no direction; no peer-reviewed support found | ATR contraction | Later range by bandwidth bucket | N for direction |
| Contraction then expansion | Short ATR / long ATR; today's range so far / ATR | Early range expansion tends to persist | Part of the day's range is already used | ATR, RVOL | IC with remaining range | B [3] |

### D. Volatility and suitability

| Method | Formula and mechanism | Why it might help | Limits | Overlap | Test | Grade |
|---|---|---|---|---|---|---|
| ATR | Mean of max(H−L, \|H−C₋₁\|, \|L−C₋₁\|) | Common yardstick across stocks | Backward-looking | Daily range, volatility | Forecast error for next range | A as a scale |
| Historical volatility | Standard deviation of log returns | Same information as ATR | Misses intraday range | ATR | Compare with ATR | A |
| Range forecast (HAR) | Next range regressed on 1-, 5- and 22-day averages | Standard volatility benchmark | Misses scheduled events | ATR | Out-of-sample error vs ATR | A [3] |
| Gap | (Open − C₋₁)/ATR | Marks overnight information | Meaning depends on news. US momentum profits arise overnight, not intraday [19] | Opening return, RVOL | Continuation by gap size and news | B [8] |
| Spread and liquidity | (Ask − Bid)/Mid; median traded value | Direct cost | NSE studies agree spreads are wide early; they disagree on the later shape [20] | Traded value | Measure live; proxy in history | A as a filter |

### E. Relative strength

| Method | Formula and mechanism | Why it might help | Limits | Overlap | Test | Grade |
|---|---|---|---|---|---|---|
| Against NIFTY 50 / 500 | rᵢ − β·r_index | Removes the market, leaving the stock's own move | Beta is estimated; NIFTY 50 and 500 are nearly the same | Raw return | IC of residual vs raw | B |
| Against sector | rᵢ − r_sector | Isolates company-specific demand | Large stocks are a big part of their own sector index | Market residual | Added value over market residual | B |
| Sector rotation | Rank sectors by return | Industry returns explain part of US stock momentum [18] | Monthly evidence; no NSE sector study found | Sector-relative strength | Lead-lag, sector to stock | B |
| Momentum ranking | Percentile of past return | NSE 500 momentum portfolios beat NIFTY 50 in one preprint [21] | Daily to yearly rebalancing, not intraday | 52-week high | IC test | B |

### F. Market structure

| Method | Formula and mechanism | Why it might help | Limits | Overlap | Test | Grade |
|---|---|---|---|---|---|---|
| Breadth, advance/decline | Advancers / decliners; % above VWAP | Shows whether a move is broad | Correlates with the index itself | NIFTY return | Hit rate by breadth bucket | N |
| India VIX | Implied 30-day volatility from NIFTY options | Several Indian studies find it forecasts realised volatility | 30-day horizon; not a direction signal | Realised volatility | Forecast error for NIFTY range | B [22] |
| FII/DII flows | Net daily buying | Context | Published after the close, so usable only next day | Index return | Next-day IC | N |
| Regime labels | Rules on trend and volatility | Hit rates may differ by regime | Six labels over about five years leaves small samples | VIX, trend | Stability across regimes | N |
| Support/resistance | Published price levels | Predicted intraday trend interruptions in currencies | FX, and strength varied by currency and firm | Previous day levels | Bounce rate vs random levels | B [23] |
| Pivot points | P = (H+L+C)/3 | Common reference | Arbitrary formula | Previous day levels | Against random levels | N |

### G. News and catalysts

| Method | Mechanism | Limits | Test | Grade |
|---|---|---|---|---|
| Results | Indian studies report drift after earnings [24] | Days, not hours | Event study on RVOL days | B |
| Bulk and block deals | Evidence of returns and front-running before bulk deals; block-sale impact reverses quickly [25] | Often disclosed after the move | Next-day event study | B, mainly as a warning |
| Orders, M&A, regulation, promoter activity | News-driven moves tend to continue [8] | No timestamped history available to us | Forward collection only | B |
| Global and macro events | Intraday momentum was stronger on US macro-release days [11] | Few events | Event-day split | B |

## 3. Which indicators are really the same thing

| Group | Members | How many to keep |
|---|---|---|
| Opening drive | Opening return, distance from VWAP, position in opening range, intraday RSI/MACD/ROC | One averaged feature |
| Daily trend | EMAs, daily MACD/RSI, ADX sign, 52-week high | One |
| Activity | RVOL, volume spikes, OBV, CMF | RVOL |
| Range | ATR, historical volatility, bandwidth, daily range | One forecast |
| Relative strength | Against NIFTY 50, NIFTY 500, sector | One or two residuals |

These groupings follow from the formulas. Phase 5 will check them with measured correlations.

## 4. Machine learning

Ensembles did best in a study of 5-minute index-constituent returns, with a Sharpe ratio of 0.98 after costs, and the authors found predictability has declined over time [26]. That supports testing it, not assuming it. With two picks a day we have few labelled outcomes, so complex models will overfit easily.

## 5. Avoiding false discoveries

- Testing many ideas makes a lucky winner likely. In the Indian study, the best of 1,000 random rules had an in-sample Sharpe ratio of 1.17, above all 74 real rules, then fell to 0.29 [6].
- The Deflated Sharpe Ratio corrects for the number of trials and for non-normal returns [27]. Harvey and Liu give related adjustments [28].

## 6. NSE rules that affect the design

| Rule | Effect on us |
|---|---|
| Trade-for-Trade (BE series) allows no netting [29] | Cannot be traded intraday. Exclude |
| GSM: Stage I has 100% margin and a price band of 5% or lower; Stage II and above are Trade-for-Trade [30] | Exclude |
| ESM (companies under ₹1,000 crore): Trade-for-Trade with 5% or 2% bands [31] | Exclude |
| ASM: margins of 50% to 100%, tighter bands in later stages [32] | Exclude long-term ASM; flag short-term ASM |
| Stocks with derivatives have flexing bands, not a hard limit [33] | Others can lock at a circuit, trapping a position. Exclude bands of 10% or less |
| Closing auction: continuous trading in derivative stocks ended at 15:15 from August 2026, then moved back to 15:30 from 7 December 2026 [34] | Measure all outcomes at 15:10 so history stays comparable |

## 7. Data sources

| Source | History | Cost | Fit |
|---|---|---|---|
| **Upstox** [35] | 1-minute from January 2022; daily from January 2000 | Free | **Recommended** |
| Dhan [36] | Intraday, last 5 years | ₹499/month plus tax | Backup or cross-check |
| Zerodha Kite Connect [37] | Depth not confirmed | ₹500/month | Backup |
| NSE daily files | Daily prices, including names since delisted † | Free | Universe history, surveillance lists |

**Upstox details that matter**

- The free **Analytics Token** is read-only, lasts one year, and cannot place orders. It covers quotes, history, websocket, news and fundamentals without a static IP.
- Limits are 50 requests a second, 500 a minute and 2,000 per 30 minutes. One request returns at most one month of 1- to 15-minute candles.
- 500 stocks × 60 months is about 30,000 requests, so the first download takes about **7.5 hours** at the limit. After that it is incremental.
- The websocket allows up to 2,000 instruments in full mode, enough for the whole filtered universe.
- Upstox publishes lists of suspended stocks and of stocks allowed for intraday (MIS).

**Known data gaps**

1. **Survivorship.** Upstox's instrument list is current. I could not confirm that candles exist for delisted stocks, and found no free archive of past NIFTY 500 membership. Leaving out failed companies flatters results.
2. **No bid-ask history.** Candles have no quotes. We estimate spreads in the backtest and record real ones from day one.
3. **No news archive.** The Upstox News API launched in April 2026 and I found no stated history depth. News cannot be honestly backtested yet.
4. **NSE terms.** NSE's data-portal terms ban systematic scraping without written consent [38]. I could not confirm the main site's position. We should use published daily files, kept to light use.
5. **No 2020 crash** in the intraday sample, because it begins in January 2022.

## 8. Trading costs

Rates from Upstox's pricing page [39]: brokerage ₹20 or 0.1% per order, whichever is lower; STT 0.025% on the sell side; NSE charge 0.00307% each side; stamp duty 0.003% on the buy side; SEBI ₹10 per crore; GST 18% on brokerage and exchange charges.

| Position size | Round-trip charges | As % of position |
|---|---|---|
| ₹25,000 | about ₹56 | 0.22% |
| ₹50,000 | about ₹65 | 0.13% |
| ₹1,00,000 | about ₹83 | 0.08% |

Spread and slippage come on top. Small positions carry a much higher hurdle because brokerage is close to fixed.

## Sources

1. Zarattini, Barbon, Aziz (2024), [A Profitable Day Trading Strategy for the U.S. Equity Market](https://www.alexandria.unisg.ch/server/api/core/bitstreams/3c2989c4-688d-4d78-8a71-f02690990d51/content)
2. [QuantConnect replication and discussion](https://www.quantconnect.com/research/18444/opening-range-breakout-for-stocks-in-play/)
3. Corsi, Audrino, Renò, [HAR modelling for realized volatility](https://openaccess.city.ac.uk/id/eprint/4438/5/CorsiAudrinoReno_Handbook_sub2011.pdf)
4. Marshall, Cahan, Cahan (2008), [Does intraday technical analysis in the U.S. equity market have value?](https://ideas.repec.org/a/eee/empfin/v15y2008i2p199-210.html)
5. [Technical rules in 23 developed and 18 emerging markets (2023)](https://link.springer.com/10.1007/s11408-023-00433-2)
6. [Do Simple Trading Rules Survive Out of Sample? Indian indices (2026)](https://www.irejournals.com/formatedpaper/1725814.pdf)
7. Mitra (2011), [moving-average rules on Indian indices](https://econpapers.repec.org/RePEc:taf:quantf:v:11:y:2011:i:2:p:287-297)
8. [News- and non-news-driven returns](https://www1.villanova.edu/dam/villanova/VSB/assets/marc/marc2018/SSRN-id2667658.pdf)
9. [Business Standard on SEBI's FY23 intraday study](https://www.business-standard.com/markets/news/7-in-10-intraday-traders-in-equity-cash-suffered-losses-in-fy23-sebi-study-124072400975_1.html) (press coverage; original not opened)
10. Barber, Lee, Liu, Odean, [Day trading skill](https://faculty.haas.berkeley.edu/odean/papers/day%20traders/Day%20Trading%20Skill%20110523.pdf)
11. Gao, Han, Li, Zhou (2018), [Market intraday momentum](https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414)
12. Li et al., [Intraday time series momentum: international evidence](http://wp.lancs.ac.uk/fofi2020/files/2020/04/FoFI-2020-092-Zeming-Li.pdf)
13. Heston, Korajczyk, Sadka (2010), [Intraday patterns in the cross-section](https://arxiv.org/pdf/1005.3535.pdf); [Kellogg summary](https://insight.kellogg.northwestern.edu/article/picking_up_pennies_for_profit)
14. Gervais, Kaniel, Mingelgrin (2001), [The high-volume return premium](https://econpapers.repec.org/RePEc:bla:jfinan:v:56:y:2001:i:3:p:877-919)
15. Zarattini, Aziz (2023), [VWAP: the holy grail for day trading systems](https://concretumgroup.com/volume-weighted-average-price-vwap-the-holy-grail-for-day-trading-systems/)
16. Cont, Kukanov, Stoikov, [The price impact of order book events](https://ar5iv.labs.arxiv.org/html/1011.6402)
17. [StrikeATM: Nifty opening range breakout backtest](https://strikeatm.com/backtest-lab/nifty-opening-range-breakout)
18. George, Hwang, [The 52-week high and momentum investing](https://typeset.io/pdf/the-52-week-high-and-momentum-investing-4u9j16d52p.pdf). Industry momentum: Moskowitz and Grinblatt (1999), seen only through secondary references
19. Lou, Polk, Skouras (2019), [A tug of war: overnight versus intraday expected returns](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf)
20. NSE spreads: [U-shaped, NSE paper 128](https://nsearchives.nseindia.com/content/research/comppaper128.pdf); [L-shaped, mid-cap study](https://pdfs.semanticscholar.org/8233/274234f40f30b1da4fcd22f8c6fd7ad4116e.pdf)
21. [Momentum portfolios from the NSE 500](https://www.arxiv.org/pdf/2302.13245)
22. [India VIX and realised volatility](https://link.springer.com/content/pdf/10.1007/s40196-013-0025-4.pdf); [NSE working paper 9](https://nsearchives.nseindia.com/research/content/res_WorkingPaper9.pdf)
23. Osler (2000), [Support for resistance](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html)
24. [Earnings drift and insider trading, NSE-hosted paper](https://nsearchives.nseindia.com/research/content/1516_BS3.pdf)
25. [Bulk deals, IIM Calcutta](https://studentlive.iimcal.ac.in/sites/all/files/pdfs/wp_863.pdf); [Block trades, NSE paper 216](https://nsearchives.nseindia.com/content/research/NSE_Proposal_216_Final_Paper.pdf)
26. Huddleston, Liu, Stentoft (2023), [Intraday market predictability: a machine learning approach](https://ideas.repec.org/a/oup/jfinec/v21y2023i2p485-527..html)
27. Bailey, López de Prado, [The Deflated Sharpe Ratio](https://papers.ssrn.com/abstract=2460551)
28. Harvey, Liu, [Backtesting](https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF)
29. NSE, [Market segments](https://www.nseindia.com/static/products-services/equity-market-segment)
30. NSE, [Graded Surveillance Measure](https://www.nseindia.com/static/regulations/graded-surveillance-measure)
31. NSE, [ESM FAQ](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/FAQs%20-%20Enhanced%20Surveillance%20Measure%20%28ESM%29_25.7.2025.pdf)
32. NSE, [ASM FAQ, August 2026](https://nsearchives.nseindia.com//web/mediaattachment/2026-08/FAQs_-_Additional_Surveillance_Measure_ASM_20260812103311.pdf)
33. NSE, [Price band flexing FAQ](https://www.nseindia.com/static/trade/price-band-operating-range-flex-faqs)
34. [Kotak Neo on the 7 December rules](https://www.kotakneo.com/news/regulations/nse-new-closing-auction-and-f-and-o-trading-rules-from-7-december/); [August rules, Axis Direct](https://www.axisdirect.in/blogs/nse-closing-auction-session-cas-why-fando-halts-at-315-pm) (NSE circular itself not opened)
35. Upstox: [historical candles](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data), [rate limits](https://upstox.com/developer/api-documentation/rate-limiting), [Analytics Token](https://upstox.com/developer/api-documentation/analytics-token), [market feed](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/), [instruments](https://upstox.com/developer/api-documentation/instruments), [News API](https://upstox.com/developer/api-documentation/announcements/news-api)
36. Dhan: [subscription](https://dhan.co/support/platforms/dhanhq-api/how-does-the-dhanhq-data-api-subscription-work/), [timeframes](https://dhan.co/support/platforms/dhanhq-api/what-timeframe-data-is-available-through-dhan-s-historical-data-apis/)
37. Zerodha, [historical and live data](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/historical-data-and-live-market-data-payment-plan)
38. NSE Data, [Terms of use](https://dotexdata.nseindia.com/TermsAndConditions/TermsofUse.pdf)
39. Upstox, [Brokerage charges](https://upstox.com/brokerage-charges/)
