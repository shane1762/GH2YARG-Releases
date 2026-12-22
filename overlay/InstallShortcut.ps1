param([string]$App)
$ErrorActionPreference='Stop'
$base=Split-Path -Parent $App
$shell=New-Object -ComObject WScript.Shell
$link=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Programs')) 'GH2YARG.lnk'))
$link.TargetPath=Join-Path $App 'runtime\pythonw.exe'
$link.Arguments='"'+(Join-Path $App 'app_update.py')+'" --launch --base "'+$base+'"'
$link.WorkingDirectory=$App
$link.IconLocation=(Join-Path $App 'GH2YARG.ico')+',0'
$link.Description='GH2YARG song library manager'
$link.Save()
