@echo off
setlocal
cd /d "%~dp0"
set "POWERSHELL_TELEMETRY_OPTOUT=1"
set "DOTNET_CLI_TELEMETRY_OPTOUT=1"
set "OTEL_SDK_DISABLED=true"
set "NO_PROXY=127.0.0.1,localhost,::1"
set "HTTP_PROXY=http://127.0.0.1:0"
set "HTTPS_PROXY=http://127.0.0.1:0"
set "ALL_PROXY=http://127.0.0.1:0"
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "frontend\dist\index.html" goto missing
echo Starting the installed demo on http://127.0.0.1:3000
".venv\Scripts\python.exe" -I scripts\run_demo.py
exit /b %errorlevel%
:missing
echo Setup files missing. Run Start-FinSight.cmd once before using offline mode.
exit /b 1
