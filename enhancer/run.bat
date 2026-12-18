@echo off
cd /d "%~dp0"
if not exist .venv (
  py -3.11 -m venv .venv
  if errorlevel 1 (
    echo Python 3.11 is needed. Install it from python.org and tick "Add to PATH".
    pause
    exit /b 1
  )
)
call .venv\Scripts\activate.bat
set REQ=requirements-web.txt
where nvidia-smi >nul 2>nul
if not errorlevel 1 set REQ=requirements-gpu.txt
if not exist ".venv\installed_%REQ%" (
  echo Installing %REQ% - the first time takes a few minutes...
  pip install -r %REQ%
  if errorlevel 1 (
    pause
    exit /b 1
  )
  echo ok> ".venv\installed_%REQ%"
)
python webui.py
pause
