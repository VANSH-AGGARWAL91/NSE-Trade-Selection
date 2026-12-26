@echo off
cd /d "%~dp0.."
.venv\Scripts\python -m streamlit run market_activity\app.py --server.address localhost
pause
