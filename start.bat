@echo off
cd /d "%~dp0"
if not defined TELEGRAM_BOT_TOKEN echo WARNING: TELEGRAM_BOT_TOKEN is not set.
set TELEGRAM_CHAT_ID=-1004305547559

echo Starting ICT Intelligence Engine...
timeout /t 2 /nobreak >nul
start "" http://localhost:8000

"%~dp0.venv\Scripts\python.exe" -m src.cli.web_runner
pause
