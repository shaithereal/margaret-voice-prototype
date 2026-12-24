@echo off
setlocal
title Margaret demo
cd /d "%~dp0"
set "SITE=http://localhost:8000"
set "VOICE_URL=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"

rem Already running? Just open it.
curl.exe -fs -m 5 "%SITE%/api/health" >nul 2>&1 && (start "" "%SITE%" & exit /b 0)

set "PY=py -3.12"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1 || (
  echo Python 3.12 is needed. A newer version will not work.
  echo Install it from https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe and open this file again.
  goto failed
)
where ollama >nul 2>&1 || (
  echo Ollama is needed. Install it from https://ollama.com/download and open this file again.
  goto failed
)
ollama list >nul 2>&1 || (
  echo Ollama is installed but not running. Start Ollama and open this file again.
  goto failed
)

echo Checking Margaret's parts. The first time downloads about 4 GB, so it can take a while.
if not exist ".venv\Scripts\python.exe" (%PY% -m venv .venv || goto failed)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto failed
ollama show qwen3.5:4b >nul 2>&1 || ollama pull qwen3.5:4b || goto failed

if not exist voice_model mkdir voice_model
call :voice kokoro-v1.0.onnx
call :voice voices-v1.0.bin

echo.
echo Starting Margaret. Your browser will open by itself.
echo Keep this window open while you use the demo. Close it to stop.
start "" /b powershell -NoProfile -Command "foreach ($i in 1..60) { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 '%SITE%/api/health' | Out-Null; Start-Process '%SITE%'; break } catch { Start-Sleep 1 } }"
".venv\Scripts\python.exe" -m uvicorn backend.main:app --port 8000

:failed
echo.
echo Margaret has stopped. If that was unexpected, the reason is shown above.
pause
exit /b 1

:voice
if exist "voice_model\%1" exit /b 0
echo Downloading Margaret's voice: %1
rem Saved under another name first, so a broken download is never mistaken for a finished one.
curl.exe -fL -o "voice_model\%1.part" "%VOICE_URL%/%1" && move /y "voice_model\%1.part" "voice_model\%1" >nul && exit /b 0
echo That download failed. Margaret will use the browser's voice instead.
exit /b 0
