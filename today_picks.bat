@echo off
rem Same-day selection: run from 09:16 on a trading day. Places no orders.
cd /d "%~dp0"
echo Getting today's picks. This can take up to ten minutes...
.venv\Scripts\python -m intraday_screener today
echo.
echo Opening the picks screen. Close this window to stop it.
.venv\Scripts\python -m streamlit run intraday_screener\reports\dashboard.py --server.address localhost --server.port 8510
pause
