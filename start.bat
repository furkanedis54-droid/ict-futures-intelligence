@echo off
setlocal
rem Keep bot token in the user's environment; never commit secrets.
if not defined TELEGRAM_BOT_TOKEN echo WARNING: TELEGRAM_BOT_TOKEN is not set.
set "TELEGRAM_CHAT_ID=-1004305547559"

if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
)

echo Starting ICT Intelligence Engine...
timeout /t 2 /nobreak >nul
start "" http://localhost:8000
python -m src.cli.web_runner %*
pause
endlocal
