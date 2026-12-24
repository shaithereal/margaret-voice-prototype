@echo off
setlocal
title Margaret online demo
cd /d "%~dp0"
set "DOMAIN=stumble-alias-untreated.ngrok-free.dev"
rem Not 8000: the tunnel must never reach the version that has no limits.
set "PORT=8010"

where ngrok >nul 2>&1 || (echo ngrok is needed. See the README. & goto failed)
ollama list >nul 2>&1 || (echo Start Ollama and open this file again. & goto failed)
if not exist ".venv\Scripts\python.exe" (py -3.12 -m venv .venv || goto failed)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto failed
rem Turns on the limits for each visitor.
set "MARGARET_ONLINE=1"

start "Margaret tunnel" ngrok http --url=%DOMAIN% --host-header=rewrite %PORT%
echo Margaret is going online. Keep this window and the tunnel window open.

:run
".venv\Scripts\python.exe" -m uvicorn backend.main:app --port %PORT%
echo Margaret stopped. Starting again in 5 seconds. Close this window to stop for good.
ping -n 6 127.0.0.1 >nul
goto run

:failed
pause
exit /b 1
