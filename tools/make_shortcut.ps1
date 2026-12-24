# Puts Slate Studio on the desktop and in the Start menu. The Setup page runs this; by hand: powershell -ExecutionPolicy Bypass -File tools\make_shortcut.ps1
param([string[]]$To = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')))
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
foreach ($folder in $To) {
  $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $folder 'Slate Studio.lnk'))
  $lnk.TargetPath       = Join-Path $root 'start-slate.bat'
  $lnk.WorkingDirectory = $root
  $lnk.IconLocation     = Join-Path $root 'slate.ico'
  $lnk.WindowStyle      = 7   # minimized
  $lnk.Description      = 'Slate Studio, the local film studio'
  $lnk.Save()
}
ie4uinit.exe -show  # Windows keeps showing an old icon otherwise
exit 0
