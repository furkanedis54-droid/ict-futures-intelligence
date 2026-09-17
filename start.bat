@echo off
set TELEGRAM_CHAT_ID=-1004305547559
if not defined TELEGRAM_BOT_TOKEN echo WARNING: TELEGRAM_BOT_TOKEN is not set.

echo Starting ICT Intelligence Engine using local venv...
timeout /t 2 /nobreak >nul
start "" http://localhost:8000
.venv\Scripts\python.exe -m src.cli.web_runner
if not exist .venv\Scripts\python.exe python -m src.cli.web_runner
pause
