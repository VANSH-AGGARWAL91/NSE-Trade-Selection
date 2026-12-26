# Intraday Screener Implementation Plan

**Goal:** Pick up to two NSE stocks a day by a tested two-part score, or return NO TRADE CANDIDATES.
**Architecture:** Provider -> Parquet store -> one feature function shared by live scan and backtest -> scorer -> selector -> report and dashboard. Sharing the feature function is what keeps backtest and live identical.
**Tech stack:** Python 3.12, pandas, pyarrow, SQLite, scikit-learn, XGBoost, Streamlit.
**Spec:** docs/02-methodology-proposal.md (approved 2026-12-25; Rs 1 lakh per stock, sensitivity at Rs 50,000)

## Global constraints
- No order code anywhere. Token is read from .env only and never logged.
- Upstox limits: 2000 requests per 30 min. We pace at 1 per second.
- Features for a decision at time T use only bars that END at or before T, and daily data before that day.
- Outcomes end at 15:10. 2026 is locked: `panel` refuses 2026 outcomes unless `--open-holdout` is given.
- Stale or missing data blocks a selection.

## Review focus
1. A holiday or half session must not count as a normal day in RVOL.
2. A stock with a missing 09:15 bar must be ineligible, not filled.
3. Bars after the decision time must never change a score.
4. An empty eligible list must give NO TRADE CANDIDATES, not a crash.
5. An expired or missing token must give a clear message.

## Tasks
- [x] 1 Data: provider interface, Upstox client, store, manifest, validation, resumable download
- [x] 2 Universe: point-in-time filters, sectors, surveillance flags
- [x] 3 Features: daily and intraday, look-ahead test
- [x] 4 Regime
- [x] 5 Scoring: two-part, the user's eight-factor score, baselines
- [x] 6 Selection: gate, sector and correlation rule
- [x] 7 Outcomes and costs
- [x] 8 Walk-forward backtest, day-block bootstrap, trial log, ML challenger
- [x] 9 Live scan, news, report, history
- [x] 10 Dashboard, scheduler, README
