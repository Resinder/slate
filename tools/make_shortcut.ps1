# Create/refresh the "Slate Studio" desktop shortcut (supervisor launcher + Slate icon),
# and remove the old AI-Studio shortcut.
$desk = [Environment]::GetFolderPath('Desktop')
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $desk 'Slate Studio.lnk'))
$lnk.TargetPath       = 'D:\AI-Studio\ai-studio-ui\start-slate.bat'
$lnk.WorkingDirectory = 'D:\AI-Studio\ai-studio-ui'
$lnk.IconLocation     = 'D:\AI-Studio\ai-studio-ui\slate.ico'
$lnk.WindowStyle      = 7   # minimized
$lnk.Description      = 'Slate Studio — local AI film studio'
$lnk.Save()
Remove-Item (Join-Path $desk 'AI-Studio.lnk') -ErrorAction SilentlyContinue
Write-Output ('created: ' + (Join-Path $desk 'Slate Studio.lnk'))
