@echo off
rem Run after 18:00: updates prices for tomorrow and scores past picks. Takes about 25 minutes.
cd /d "%~dp0"
.venv\Scripts\python -m intraday_screener prepare
pause
