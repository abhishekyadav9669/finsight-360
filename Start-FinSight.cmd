@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || goto failed
)
if not exist ".venv\finsight-0.14.flag" (
  ".venv\Scripts\python.exe" -m pip install -c backend\constraints-windows-py312.txt -r backend\requirements.txt -r requirements-audit.txt || goto failed
  echo OK > .venv\finsight-0.14.flag
)
if not exist "frontend\dist\index.html" goto build
if exist "frontend\dist\0.16-logins.flag" goto run
:build
(
  pushd frontend
  call npm.cmd ci --no-fund --no-audit || goto failed
  call npm.cmd run build || goto failed
  echo OK > dist\0.16-logins.flag
  popd
)
:run
echo When the server is ready, open http://127.0.0.1:3000
echo For demo sign-in, open artifacts\local\demo-logins.json after startup.
call Start-Offline.cmd
if errorlevel 1 goto failed
exit /b 0
:failed
echo Setup stopped. Check the message above.
pause
exit /b 1
