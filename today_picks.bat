@echo off
rem Same-day selection: run after 09:30 on a trading day. Places no orders.
cd /d "%~dp0"
echo Scanning today's market. This takes about two minutes...
.venv\Scripts\python -m intraday_screener scan
echo.
echo Opening the picks screen. Close this window to stop it.
.venv\Scripts\python -m streamlit run intraday_screener\reports\dashboard.py --server.address localhost --server.port 8510
pause
