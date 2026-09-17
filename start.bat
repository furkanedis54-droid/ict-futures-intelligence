@echo off
cd /d "%~dp0"
if exist ".env" (
    for /f "usebackq tokens=1,* delims==" %%A in (".env") do set "%%A=%%B"
)
if not defined TELEGRAM_BOT_TOKEN echo WARNING: TELEGRAM_BOT_TOKEN is not set.

echo Starting ICT Intelligence Engine...
timeout /t 2 /nobreak >nul
start "" http://localhost:8000

"%~dp0.venv\Scripts\python.exe" -m src.cli.web_runner
pause
