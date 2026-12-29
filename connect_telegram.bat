@echo off
rem Connects your own Telegram bot. Put TELEGRAM_BOT_TOKEN in .env first, then send your bot a message.
cd /d "%~dp0"
.venv\Scripts\python -m intraday_screener telegram
pause
