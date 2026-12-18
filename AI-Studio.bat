@echo off
title Slate Studio
echo Starting SwarmUI engine (background, ~30-60s)...
start "SwarmUI Engine" /min cmd /c "cd /d D:\AI-Studio\SwarmUI && launch-windows.bat --launch_mode none"

echo Starting VoiceStudio (voice API :3900)...
start "VoiceStudio" /min "D:\AI-Studio\VoiceStudio\VoiceStudio.exe"

echo Starting Slate Studio UI...
cd /d "D:\AI-Studio\ComfyUI\ComfyUI_windows_portable"
start "Slate Studio UI" /min .\python_embeded\python.exe -I -s "D:\AI-Studio\ai-studio-ui\backend\server.py"

echo Opening browser...
timeout /t 8 >nul
start "" http://127.0.0.1:7860

echo.
echo Slate Studio: http://127.0.0.1:7860
echo Ready when the health lights turn green (the engine takes a moment on first launch).
echo Keep this window open; closing it stops the engines.
pause >nul
