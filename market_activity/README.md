# Market activity

An interactive view of the stored NSE data. It only reads `store/`; it never changes it, places no orders and shows no live prices.

**Open it:** double-click `start.bat`. It opens in your browser, on this PC only. To stop it, close the black window.

| View | What it answers |
|---|---|
| Whole market | Which stocks and sectors stood out on a day? Click a dot or tick a row to open that stock |
| One stock | How did it trade that day, minute by minute, and how does that compare with usual? |
| Busiest times of day | When is it traded most, and when does its price move most? |

- **Times usual:** the day's volume divided by the average of the 20 trading days before it. 1x is normal.
- **Day's swing:** from the lowest to the highest price, as a % of the previous close.
- **Average price paid (VWAP):** the average price of all shares traded so far that day.

To add newer days, run `.venv\Scripts\python -m intraday_screener prepare` from the main folder, then refresh the page.

`data.py` does the sums, `app.py` draws the page, and `cache/` can be deleted safely (it is rebuilt).
