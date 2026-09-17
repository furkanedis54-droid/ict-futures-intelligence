@echo off
setlocal
if not defined TELEGRAM_BOT_TOKEN set "TELEGRAM_BOT_TOKEN="
if not defined TELEGRAM_CHAT_ID set "TELEGRAM_CHAT_ID="
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
start "ICT Dashboard" http://localhost:8000
python -m src.cli.web_runner %*
endlocal
