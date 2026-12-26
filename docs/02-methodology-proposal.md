# Proposed Methodology (for approval)

Date: 25 December 2026. Evidence and sources are in [01-research-review.md](01-research-review.md).

Every number below is a starting value kept in a config file. None has been validated yet.

## 1. Goal

Each trading day, name up to two NSE stocks worth attention, with a direction, reasons and risks, or return NO TRADE CANDIDATES. The system never places orders. It will use a read-only token that cannot place them.

## 2. Approaches considered

| Approach | For | Against |
|---|---|---|
| 1. Your eight-factor weighted score | Simple, easy to explain | Counts the same price move several times. Mixes "will it move" with "which way". Gives 10% to news we cannot backtest |
| **2. Two-part score: movement, then direction (recommended)** | Matches the evidence. Each part is tested separately. Still transparent | Slightly harder to explain |
| 3. Machine learning ranker | May find interactions | Easy to overfit; hard to explain |

Build 2. Run 1 as a rival in the same backtest, so your weights get a fair test. Add 3 only if it clears the bar in section 8.

## 3. Universe

A stock is eligible on a given day only if it passes every filter, using data known before that day.

| Filter | Start value | Reason |
|---|---|---|
| Series | EQ only | Excludes Trade-for-Trade and SME |
| Median 20-day traded value | ≥ ₹25 crore | A ₹5 lakh position is 0.2% of a day's trading |
| Price | ≥ ₹50 | Removes penny stocks, where one tick is a large % |
| ATR | 1.5% to 8% of price | Must move enough to cover costs, without being disorderly |
| Spread (live) | ≤ 0.15% | Keeps cost small against the expected move |
| Price band | None, or above 10% | Avoids being locked at a circuit |
| Surveillance | No GSM, ESM or long-term ASM | Margin and settlement limits |
| Intraday allowed | On the Upstox MIS list | Must be tradable intraday |
| History | ≥ 60 clean sessions | Needed for the averages |
| Corporate action | None that day | Avoids false gaps |

The volume floor you asked for is available in config but off by default, because traded value covers it. I expect several hundred stocks to pass; Phase 4 will give the real count.

Past surveillance, MIS and price-band lists may not be available. Where they are missing, the backtest will say so rather than assume a stock passed.

## 4. Daily timeline

| Time (IST) | Step | Output |
|---|---|---|
| 08:30 | Prior session, global cues, events, news | Watchlist, labelled **hypothesis** |
| 09:08 onwards | Pre-open prices and gaps | Updated watchlist |
| 09:20 | First 5-minute check | Early ranking |
| **09:30** | **Main decision, on the 15-minute range** | **Top two, labelled confirmed** |
| 09:45, 10:15 | Re-check | Still valid, weakened or invalidated |
| 15:10 | Measure the outcome | Logged to history |

09:30 is a compromise. US evidence favours 5 minutes, but NSE spreads are wide early. We will test 09:20, 09:30 and 09:45.

## 5. Scoring

Each feature becomes a percentile from 0 to 1 among that day's eligible stocks. A missing required feature makes the stock ineligible. Nothing is filled in silently.

**Movement score (M): will it move enough?**

| Feature | Weight |
|---|---|
| Relative volume, adjusted for time of day | 40% |
| Forecast daily range as % of price (1-, 5- and 22-day averages) | 30% |
| Early expansion: average of \|gap\| / ATR and opening range / ATR | 30% |

**Direction score (D): which way? Runs from −1 to +1**

| Feature | Weight |
|---|---|
| Opening drive: average of opening return, distance from VWAP, position in the opening range | 40% |
| Strength after removing market and sector moves | 30% |
| Market and sector alignment | 15% |
| Daily trend: 20/50-day slope and nearness to the 52-week high | 15% |

**Composite = 100 × √(M × |D|)**. A stock needs both parts; a big mover with no clear direction scores low.

**What changed from your weights**

| Your factor | Now |
|---|---|
| Momentum 20%, VWAP 15%, multi-timeframe 5% | Merged into opening drive and daily trend, since they measure nearly the same thing |
| Relative strength 15% | 30% of direction |
| Relative volume and liquidity 15% | Volume is 40% of movement. Liquidity is a pass/fail filter |
| Volatility 10% | 30% of movement, plus a filter |
| Market and sector alignment 10% | 15% of direction |
| News 10% | **0% for now.** Shown as a flag and used to veto event risk. Archived daily so it can be tested and earn a weight later |

RSI, MACD, ADX, OBV, CMF and pivots will be calculated, displayed and tested. They enter the score only if they add out-of-sample value.

## 6. Market regime

Six labels over about five years would leave too few days in each. Instead:

- **Trend:** up, sideways or down, from the NIFTY and BANK NIFTY daily trend plus breadth.
- **Volatility:** normal or high, from the India VIX percentile and NIFTY range.
- **Event day flag:** Budget, RBI policy, election results, major global releases.

The report still shows your six names, mapped from these. Regime raises the direction score needed for picks against the market trend. It does not get separate weights per regime, because that would overfit.

## 7. Picking the final two

1. Rank by composite.
2. Drop anything below the minimum score.
3. Drop stocks with results due during the session, stale data or a wide spread.
4. Take the top stock.
5. Take the next stock from a different sector whose 60-day market-adjusted correlation with the first is below 0.6.
6. If only one passes, return one. If none passes, return NO TRADE CANDIDATES.

The minimum score is set from training data only, at the level where the average move in the chosen direction exceeds estimated costs.

## 8. Backtest

**Setup**

- 1-minute candles from January 2022, combined into 5, 15 and 30 minutes.
- Reference price is the open of the second 1-minute bar after the decision, to allow for delay.
- All outcomes measured to 15:10.
- Your charges in full, plus estimated spread and slippage, repeated at double slippage.

**Splits**

| Period | Use |
|---|---|
| Jan 2022 to Jun 2023 | First training window |
| Jul 2023 to Dec 2025 | Walk-forward, 10 quarterly test steps |
| Jan to Dec 2026 | Locked. Opened once, at the end |

**Selection quality (separate from profit)**

- **Clean Move Rate, the main metric.** The stock moves 0.5 ATR in the chosen direction before moving 0.25 ATR against it. A directionless random walk scores at most 33%, so 33% means no skill.
- **Movement ratio.** Range after the decision / ATR, against same-day eligible stocks.
- **Also reported.** Directional accuracy, best and worst excursion, realised volatility, net move after costs, rank 1 against rank 2, and results by regime.

**Baselines to beat:** random eligible stocks, highest relative volume, biggest gap, strongest opening return, and your eight-factor score.

**Guards against fooling ourselves**

- Every variant tried is logged and counted.
- Confidence intervals resample whole days, because two picks on one day are related.
- The Deflated Sharpe Ratio is reported for any profit figure.
- An automated test confirms that changing future data never changes a past score.

**What the sample can show.** The walk-forward period has about 620 days, or 1,240 picks. That can reliably detect a directional edge of about 4 percentage points, such as 54% against 50%. The 2026 holdout alone can detect only about 6. Smaller edges may exist, but we could not prove them.

**Pass or fail, agreed in advance**

| Result | What we do |
|---|---|
| Movement and direction both beat baselines (95% interval excludes zero) | Ship as designed |
| Only movement passes | Ship as a "stocks in play" finder, with direction marked **unproven** |
| Neither passes | Say so and do not present it as working |
| Machine learning beats the rules in at least 7 of 10 quarters, and overall | Adopt it; otherwise keep the rules |

The middle outcome is the one I consider most likely.

## 9. Software

- Your folder structure, with small modules behind interfaces. Upstox is the first data provider and can be swapped.
- **Parquet files queried with DuckDB** for candles, since 1-minute data may exceed 200 million rows. **SQLite** for selections, outcomes and logs.
- Indicators written in-house and tested, because the final set is small.
- Every record carries source, timestamp, timezone, frequency and validation status. Stale data blocks a selection.
- Streamlit dashboard, downloadable daily report, Windows Task Scheduler.
- Python 3.12. This PC has 3.10, which has reached end of life.

## 10. Known limits

- Delisted stocks may be missing, which flatters results. Phase 4 will count them.
- Historical spreads are estimates until we have recorded enough live ones.
- News is not backtested.
- Backtests are not live results. I recommend at least 60 trading days of live logging before relying on it.
- This is designed for your personal use. Sharing picks publicly may need SEBI Research Analyst registration; please check before doing so.
