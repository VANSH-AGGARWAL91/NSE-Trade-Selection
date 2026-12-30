# Intraday Stock Selection (NSE)

Names up to two NSE stocks each trading day, with a direction, reasons and risks, or says NO TRADE CANDIDATES.
It cannot place orders: there is no order code and the Upstox Analytics Token is read-only.

Method: `docs/02-methodology-proposal.md`. Evidence: `docs/01-research-review.md`.

## One-time setup (PowerShell, in the project folder)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r intraday_screener\requirements.txt
copy .env.example .env      # then open .env and paste your Analytics Token
.venv\Scripts\python -m intraday_screener check
.venv\Scripts\python -m intraday_screener sectors
```

Get the token at account.upstox.com/developer/apps, under Analytics Token. It lasts one year.

Optional but recommended: NSE does not serve automated programs, so save these two files from your **browser** into `store\manual\`,
and refresh `sec_list.csv` about once a week:

- https://nsearchives.nseindia.com/content/equities/sec_list.csv (price bands, GSM/ESM/ASM)
- https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv (industries)

## Every day

| When | Command (after `.venv\Scripts\python -m intraday_screener`) | What it does |
|---|---|---|
| 09:09 | `premarket` | Global cues and watchlist (hypothesis only) |
| 09:16 | `today` | Fetches the last session if missing, waits for 09:30, then picks the top two, saved in `reports_out\` |
| 09:45, 10:15 | `recheck --at 09:45` | Still valid, weakened or invalidated |
| Weekend | `prepare` | Updates every active stock (about 25 minutes) |

Or double-click `today_picks.bat` in the project folder from 09:16: it runs `today` and opens the picks.
Upstox does not publish a day's history that same evening (checked at 23:37), so an evening update would miss that day. `today` fetches it in the morning.
The market activity app shows history only. It never shows today's picks.

**To run it by itself**, run `powershell -ExecutionPolicy Bypass -File schedule_tasks.ps1` once. It schedules `today` on weekdays at 09:16
and `prepare` on Saturdays at 10:00. Keep the PC on, or asleep and plugged in, and signed in. A missed run starts when the PC is available again,
and the Telegram message says so if it is late. The command to remove the schedule is at the top of that file.

Dashboard: `.venv\Scripts\python -m streamlit run intraday_screener\reports\dashboard.py`

## Picks on Telegram (optional)

1. In Telegram, open **@BotFather**, send `/newbot` and follow the steps. It gives you a bot token.
2. Put it in `.env` as `TELEGRAM_BOT_TOKEN=...`. Never share it.
3. Open your new bot, press **Start** and send `hi`.
4. Run `.venv\Scripts\python -m intraday_screener telegram`. It finds your chat and sends a test message.

`today` then sends the picks, or says that there are none or that the run failed. Keep the bot to yourself: Upstox data may not be shared.

## Backtest

```powershell
powershell -ExecutionPolicy Bypass -File build_history.ps1   # runs all four steps below

.venv\Scripts\python -m intraday_screener download-daily
.venv\Scripts\python -m intraday_screener download-minutes   # hours; safe to stop and restart
.venv\Scripts\python -m intraday_screener panel
.venv\Scripts\python -m intraday_screener backtest
.venv\Scripts\python -m intraday_screener scan --replay 2024-03-14
```

2026 results stay hidden. `panel --open-holdout` reveals them and should be used once, at the very end.

## Known limits

- Delisted and merged companies are not available from Upstox, so backtest results lean optimistic.
- Past surveillance, price-band and intraday-allowed lists are not available, so the backtest cannot apply them.
- Sectors are today's classification applied to the past.
- Historical spreads are an estimate (0.03% a side). Real spreads are recorded with each live scan.
- News is shown and archived but carries no weight.
- For private use only: Upstox does not allow its data to be shown to others.

## Where things are

`data` provider, storage, universe | `indicators` daily and intraday | `market_analysis` regime, pre-market |
`stock_scanner` features and scan | `news_analysis` | `scoring` score and selection | `backtesting` | `reports` report and dashboard |
`config/settings.yaml` every threshold | `config/events.csv` event days (add RBI policy dates here)

To use another broker, implement `DataProvider` in `data/provider.py`.
Tests: `.venv\Scripts\python -m pytest tests`
