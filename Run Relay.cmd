@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto failure
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import playwright, vosk, sounddevice, httpx, PIL" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 goto failure
)
if not exist "models\vosk-model-small-en-us-0.15\am\final.mdl" (
  "%PY%" setup_voice.py
  if errorlevel 1 goto failure
)
"%PY%" app.py %*
if errorlevel 1 goto failure
exit /b 0
:failure
echo Relay could not start. Check the message above and the setup section in README.md.
pause
exit /b 1
