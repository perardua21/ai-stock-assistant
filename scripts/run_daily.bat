@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

rem Runs the daily pipeline: yesterday's close -> today's prediction.
rem Register once for every day at 06:00 (run in cmd from the repo folder):
rem   schtasks /create /tn "AI Stock Daily" /tr "%CD%\scripts\run_daily.bat" /sc daily /st 06:00
rem Logs go to logs\run_daily_YYYYMMDD.log

if not exist logs mkdir logs
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd"') do set TODAY=%%i

call .venv\Scripts\activate.bat
python -m ai.pipeline.run_daily %* > "logs\run_daily_%TODAY%.log" 2>&1
echo exit code %ERRORLEVEL% >> "logs\run_daily_%TODAY%.log"
