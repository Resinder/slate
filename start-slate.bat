@echo off
rem Starts Slate, which starts its engines itself, and starts it again after a crash. Close the window to end everything.
rem start-slate.bat quiet: without opening the browser, for example at every login.
title Slate Studio
cd /d "%~dp0"
set "OPEN=--open"
if /i "%~1"=="quiet" set "OPEN="

curl -s -f -o nul --max-time 3 http://127.0.0.1:7860/health
if not errorlevel 1 (
  if defined OPEN start "" http://127.0.0.1:7860
  exit /b 0
)

rem its own Python, or the one that came with a portable ComfyUI next to this folder
set "PY="
for %%P in (.venv\Scripts\python.exe python_embeded\python.exe ComfyUI_windows_portable\python_embeded\python.exe ..\python_embeded\python.exe ..\ComfyUI_windows_portable\python_embeded\python.exe ..\ComfyUI\ComfyUI_windows_portable\python_embeded\python.exe) do if not defined PY if exist "%%P" set "PY=%%P"
if not defined PY (
  echo Preparing Slate for its first start...
  py -3 -m venv .venv || python -m venv .venv
  if exist .venv\Scripts\python.exe set "PY=.venv\Scripts\python.exe"
)
if not defined PY (
  echo Slate needs Python 3.11 or newer. Install it from https://www.python.org/downloads/ and start Slate again.
  pause
  exit /b 1
)
"%PY%" -I -c "import cv2,fastapi,imageio_ffmpeg,multipart,numpy,psutil,uvicorn" 2>nul || "%PY%" -I -m pip install -r requirements.txt
if errorlevel 1 (
  echo The packages that Slate needs could not be installed. Check your internet connection and start Slate again.
  pause
  exit /b 1
)

:run
"%PY%" -I -s -X utf8 backend\server.py %OPEN%
if not errorlevel 1 exit /b 0
set "OPEN="
echo Slate ended with an error and starts again in 5 seconds. Close this window to end it.
rem not timeout.exe: it does not wait without a console
ping -n 6 127.0.0.1 >nul
goto run
