# Run only after worker handover. No conversion worker is terminated here.
$ErrorActionPreference='Stop'
$base=Split-Path -Parent $PSScriptRoot;$homeDir=Join-Path $base 'Monitor'
$old=@('MonitorApp-v08','MonitorApp-v09','MonitorApp-v10','MonitorApp-v11','MonitorApp-v12','MonitorApp-v13','MonitorApp-v14','MonitorApp-v15','MonitorApp-v16','MonitorApp-v17','MonitorApp-v18','MonitorApp-v19','MonitorApp-v20','MonitorApp-v21','MonitorApp-v22','MonitorApp-v23','MonitorApp-v24','MonitorApp-v25','MonitorApp-v26','MonitorApp-v27','MonitorApp-v28')|ForEach-Object{Join-Path (Join-Path $base $_) 'Tray.ps1'}
$startup=Join-Path ([Environment]::GetFolderPath('Startup')) 'GH2YARG Monitor.lnk'
if(Test-Path -LiteralPath $startup){$shell=New-Object -ComObject WScript.Shell;$lnk=$shell.CreateShortcut($startup);$lnk.TargetPath=Join-Path $PSHOME 'powershell.exe';$lnk.Arguments='-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $PSScriptRoot 'Tray.ps1')+'" -StartWorker';$lnk.WorkingDirectory=$PSScriptRoot;$lnk.WindowStyle=7;$lnk.IconLocation=(Join-Path $PSScriptRoot 'GH2YARG.ico')+',0';$lnk.Save()}
foreach($p in @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'")){
 foreach($path in $old){if($p.CommandLine -and ($p.CommandLine -match ('(?i)\s-File\s+"?'+[regex]::Escape($path)+'"?(?:\s|$)'))){Stop-Process -Id $p.ProcessId -ErrorAction SilentlyContinue;break}}
}
# An intentionally stopped monitor stays stopped. Show updated tray controls only.
Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList ('-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $PSScriptRoot 'Tray.ps1')+'"') -WindowStyle Hidden

