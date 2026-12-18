@echo off
title AI-Studio
echo SwarmUI motoru baslatiliyor (arka planda, ~30-60 sn)...
start "SwarmUI Engine" /min cmd /c "cd /d D:\AI-Studio\SwarmUI && launch-windows.bat --launch_mode none"

echo VoiceStudio baslatiliyor (seslendirme API :3900)...
start "VoiceStudio" /min "D:\AI-Studio\VoiceStudio\VoiceStudio.exe"

echo AI-Studio arayuzu baslatiliyor...
cd /d "D:\AI-Studio\ComfyUI\ComfyUI_windows_portable"
start "AI-Studio UI" /min .\python_embeded\python.exe -I -s "D:\AI-Studio\ai-studio-ui\server.py"

echo Tarayici aciliyor...
timeout /t 8 >nul
start "" http://127.0.0.1:7860

echo.
echo AI-Studio: http://127.0.0.1:7860
echo Saglik isiklari yesile donunce hazir (motor ilk acilista biraz surer).
echo Bu pencereyi kapatma; kapatirsan motorlar da durur.
pause >nul
