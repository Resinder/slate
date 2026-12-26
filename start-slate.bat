@echo off
rem Starts Slate, which starts its engines itself, and starts it again after a crash. Close the window to end everything.
rem start-slate.bat quiet: without opening the browser, for example at every login.
rem Another port than 7860: setx SLATE_PORT 7980, once, then start Slate again.
title Slate Studio
cd /d "%~dp0"
if not exist backend\server.py (
  echo Unpack the whole ZIP file first: right-click it, choose Extract All, and start start-slate.bat in the new folder.
  pause
  exit /b 1
)
set "OPEN=--open"
if /i "%~1"=="quiet" set "OPEN="
if not defined SLATE_PORT set "SLATE_PORT=7860"

curl -s -f -o nul --max-time 3 "http://127.0.0.1:%SLATE_PORT%/health"
if not errorlevel 1 (
  if defined OPEN start "" "http://127.0.0.1:%SLATE_PORT%"
  exit /b 0
)

if not exist data mkdir data 2>nul
copy /y nul data\write.tmp >nul 2>nul
if errorlevel 1 (
  echo Slate Studio cannot write in its folder. Move the folder to a place that belongs to you, for example D:\Slate Studio, and start it there.
  pause
  exit /b 1
)
del data\write.tmp

rem its own Python, or the one that came with a portable ComfyUI next to this folder
set "PY="
call :own
for %%P in (.venv\Scripts\python.exe python_embeded\python.exe ComfyUI_windows_portable\python_embeded\python.exe ..\python_embeded\python.exe ..\ComfyUI_windows_portable\python_embeded\python.exe ..\ComfyUI\ComfyUI_windows_portable\python_embeded\python.exe) do if not defined PY if exist "%%P" set "PY=%%P"
if not defined PY (
  echo Preparing Slate Studio for its first start. This takes a few minutes...
  curl -s -f -L -o data\uv.zip https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip
  certutil -hashfile data\uv.zip SHA256 2>nul | "%SystemRoot%\System32\find.exe" "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f" >nul && "%SystemRoot%\System32\tar.exe" -xf data\uv.zip -C data uv.exe && data\uv.exe python install 3.13 --install-dir data\python --no-bin --no-registry --no-cache --no-config
  del data\uv.zip data\uv.exe 2>nul
  call :own
)
if not defined PY (
  echo Slate Studio could not download Python. Check your internet connection and start Slate Studio again.
  pause
  exit /b 1
)
:packages
rem for the Python in data\python, which belongs to Slate alone
set "PIP_BREAK_SYSTEM_PACKAGES=1"
"%PY%" -I -c "import cv2,fastapi,imageio_ffmpeg,multipart,numpy,psutil,pypdf,uharfbuzz,uvicorn,vtracer" 2>nul || "%PY%" -I -m pip install --no-warn-script-location -r requirements.txt
if errorlevel 1 (
  echo The packages that Slate Studio needs could not be installed. Check your internet connection and start Slate Studio again.
  pause
  exit /b 1
)

:run
"%PY%" -I -s -X utf8 backend\server.py %OPEN% && exit /b 0 || goto again
:again
rem one line and then a label: cmd reads on at the same place of the file, and an update may have replaced it in the meantime
set "OPEN="
echo Slate Studio ended with an error and starts again in 5 seconds. The end of data\slate.log says why. Close this window to end it.
rem not timeout.exe: it does not wait without a console
ping -n 6 127.0.0.1 >nul
goto packages

:own
for /d %%D in (data\python\cpython-3*) do if exist "%%D\python.exe" set "PY=%%D\python.exe"
exit /b
