@echo off
title Slate Studio Supervisor
rem Keeps SwarmUI + VoiceStudio + the Slate server alive. Each is started detached;
rem if any dies (crash / OOM) it is restarted within ~25s. Run this OUTSIDE Claude
rem (double-click, or via the "SlateStudio" logon task) so nothing reaps it.

:loop
curl -s -o nul --max-time 3 http://127.0.0.1:7801/
if errorlevel 1 start "SwarmUI Engine" /min cmd /c "cd /d D:\AI-Studio\SwarmUI && launch-windows.bat --launch_mode none"

curl -s -o nul --max-time 3 http://127.0.0.1:3900/.well-known/voicestudio-speech
if errorlevel 1 start "VoiceStudio" /min "D:\AI-Studio\VoiceStudio\VoiceStudio.exe"

curl -s -o nul --max-time 3 http://127.0.0.1:7860/health
if errorlevel 1 start "Slate Server" /min "D:\AI-Studio\ComfyUI\ComfyUI_windows_portable\python_embeded\python.exe" -I -s "D:\AI-Studio\ai-studio-ui\backend\server.py"

timeout /t 25 /nobreak >nul
goto loop
