# Trade selection (NSE)

Two local apps for Indian stocks, built on price data from Upstox. Neither can place orders.

| Folder | What it does | Guide |
|---|---|---|
| `intraday_screener/` | Names up to two stocks each trading day, with reasons and risks, and backtests the method | [Guide](intraday_screener/README.md) |
| `market_activity/` | Interactive charts: which stocks were busy, one stock's day, and the busiest times | [Guide](market_activity/README.md) |

## Status: not proven, do not trade on it

Walk-forward test, July 2023 to December 2025, 1,234 picks per method, after a 0.143% cost per round trip:

| Method | Average day's range | Right direction | Average result per pick |
|---|---|---|---|
| Rules (used by the scan) | 5.03% | 43.7% | -0.33% |
| XGBoost | 3.93% | 56.4% | about +0.1%, not distinguishable from zero |
| Random stocks | 2.68% | 50.6% | about -0.2% |

The rules find stocks that move a lot. They do not predict which way. The 2026 results have not been opened: they are kept for one final check.

## Setup

Windows, Python 3.12, and an Upstox account. In PowerShell, from this folder:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r intraday_screener\requirements.txt
copy .env.example .env      # then paste your Upstox Analytics Token into .env
.venv\Scripts\python -m intraday_screener check
powershell -ExecutionPolicy Bypass -File build_history.ps1
```

The last step downloads the price history. It takes about 8 hours and needs about 4 GB. It can be stopped and restarted.

Run the tests with `.venv\Scripts\python -m pytest -q tests`.

## Not in this repository

- `.env`: holds the private Upstox token.
- `store/`, `market_activity/cache/`, `reports_out/`: price data and reports. Upstox data is for personal use and may not be shared.
