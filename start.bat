@echo off
if not defined TELEGRAM_BOT_TOKEN echo WARNING: TELEGRAM_BOT_TOKEN is not set.
set TELEGRAM_CHAT_ID=-1004305547559

echo Starting ICT Intelligence Engine using local venv...
timeout /t 2 /nobreak >nul
start "" http://localhost:8000
if exist .venv\Scripts\python.exe (
    .venv\Scripts\python.exe -m src.cli.web_runner
) else (
    echo [.venv] bulunamadi, sistem Python'i deneniyor...
    python -m src.cli.web_runner
)
pause
