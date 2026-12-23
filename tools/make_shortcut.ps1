# Puts a "Slate Studio" shortcut on the desktop. Run: powershell -ExecutionPolicy Bypass -File tools\make_shortcut.ps1
$root = Split-Path $PSScriptRoot -Parent
$file = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Slate Studio.lnk'
$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
$lnk.TargetPath       = Join-Path $root 'start-slate.bat'
$lnk.WorkingDirectory = $root
$lnk.IconLocation     = Join-Path $root 'slate.ico'
$lnk.WindowStyle      = 7   # minimized
$lnk.Description      = 'Slate Studio, the local film studio'
$lnk.Save()
Write-Output "created: $file"
