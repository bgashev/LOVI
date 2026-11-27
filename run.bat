@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First start: installing components, this takes a few minutes...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist .venv\Scripts\python.exe goto nopython
if not exist .venv\ready.flag (
  .venv\Scripts\python -m pip install -U pip
  .venv\Scripts\python -m pip install -r requirements.txt || goto fail
  echo ok> .venv\ready.flag
)
start "" .venv\Scripts\pythonw.exe main.py
exit /b 0
:nopython
echo Python not found. Install Python 3.12 or newer from python.org (tick "Add python.exe to PATH").
pause
exit /b 1
:fail
echo Something went wrong. Take a photo of this window and send it to Claude.
pause
exit /b 1
