# GH2YARG v2.9 persistent notification-area controls.
param([switch]$StartWorker)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$root=$PSScriptRoot;$homeDir=Join-Path $env:LOCALAPPDATA 'GH2YARG\Monitor'
$exe=Join-Path $root 'runtime\pythonw.exe';$worker=Join-Path $root 'monitor.py';$config=Join-Path $homeDir 'config.json';$statusPath=Join-Path $homeDir 'status.json'
$mutex=New-Object Threading.Mutex($false,'Local\GH2YARG-Tray-v29')
try{$owned=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$owned=$true}
if(!$owned){$mutex.Dispose();exit}
function Flag($name){[IO.File]::WriteAllText((Join-Path $homeDir $name),'1')}
function StartWorkerT {
 if(!(Test-Path $config)){return}
 $p=Join-Path $homeDir 'stop.request';if(Test-Path $p){Remove-Item -LiteralPath $p -Force}
 Start-Process -FilePath $exe -ArgumentList ('"'+$worker+'" --config "'+$config+'" --clear-stop') -WorkingDirectory $root -WindowStyle Hidden
}
function OpenFolderT($p){if(Test-Path -LiteralPath $p){Start-Process explorer.exe -ArgumentList ('"'+$p+'"')}}
function ReadStatusT{try{return Get-Content -LiteralPath $statusPath -Raw -Encoding UTF8|ConvertFrom-Json}catch{return $null}}
function OpenPanelT{Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList ('-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $root 'Monitor.ps1')+'"') -WindowStyle Hidden}
function OpenLibraryT($page){Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList ('-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $root 'Launcher.ps1')+'" -InitialPage "'+$page+'"') -WindowStyle Hidden}
try{
 if($StartWorker){StartWorkerT}
 $tray=New-Object Windows.Forms.NotifyIcon;$tray.Icon=New-Object Drawing.Icon((Join-Path $root 'GH2YARG.ico'));$tray.Text='GH2YARG monitor';$tray.Visible=$true
 $menu=New-Object Windows.Forms.ContextMenuStrip
 function ItemT($name,$action){$item=$menu.Items.Add($name);$item.Add_Click($action);return $item}
 $statusItem=$menu.Items.Add('Monitor status');$statusItem.Enabled=$false;$refreshItem=$menu.Items.Add('YARG refresh: not requested');$refreshItem.Enabled=$false
 $null=ItemT 'Open monitor settings' {OpenPanelT}
 $null=ItemT 'Start monitoring' {StartWorkerT}
 $null=ItemT 'Pause / resume' {$p=Join-Path $homeDir 'pause.request';if(Test-Path $p){Remove-Item -LiteralPath $p -Force}else{Flag 'pause.request'}}
 $null=ItemT 'Check library health now' {Flag 'health.request'}
 $null=ItemT 'Song browser' {OpenLibraryT 'Song browser'}
 $null=ItemT 'Manage duplicates' {OpenLibraryT 'Duplicate management'}
 $null=ItemT 'Library analytics' {OpenLibraryT 'Analytics'}
 $null=ItemT 'Library maintenance / undo' {Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList ('-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $root 'Maintenance.ps1')+'"') -WindowStyle Hidden}
 $null=ItemT 'Open detailed health report'  {$p=Join-Path $homeDir 'health\library.html';if(Test-Path $p){Start-Process $p}else{[Windows.Forms.MessageBox]::Show('Run a health check first.','GH2YARG')|Out-Null}}
 $null=ItemT 'Refresh YARG on next launch' {Flag 'refresh.request'}
 $null=ItemT 'Retry failed downloads' {Flag 'retry.request'}
 $null=ItemT 'Open YARG library folder' {$s=ReadStatusT;if($s.output){OpenFolderT $s.output}}
 $null=ItemT 'Open logs' {OpenFolderT $homeDir}
 $null=ItemT 'Stop monitor' {Flag 'stop.request'}
 $null=ItemT 'Exit tray and stop monitor' {Flag 'stop.request';[Windows.Forms.Application]::ExitThread()}
 $tray.ContextMenuStrip=$menu;$tray.Add_DoubleClick({OpenPanelT})
 $timer=New-Object Windows.Forms.Timer;$timer.Interval=2000;$script:previousCount=-1;$script:previousFailures=-1
 $timer.Add_Tick({
  try{
   $s=ReadStatusT;if(!$s){return}
   $running=$false;try{$p=Get-Process -Id ([int]$s.pid) -ErrorAction Stop;$running=($p.Path -like '*\GH2YARG\MonitorApp-v*\runtime\pythonw.exe' -and $s.phase -notin @('stopped','fatal'))}catch{}
   $phase=if($running){$s.phase}else{'stopped'};if($s.refresh.state){$refreshItem.Text='YARG refresh: '+$s.refresh.state}
   $c=$s.counts;$statusItem.Text=('Status: '+$phase+' | '+[int]$c.imported+' imported | '+[int]$c.failed+' failed')
   $tray.Text=('GH2YARG: '+$phase+' | '+[int]$c.imported+' imported').Substring(0,[Math]::Min(63,('GH2YARG: '+$phase+' | '+[int]$c.imported+' imported').Length))
   if($script:previousCount -ge 0 -and [int]$c.imported -gt $script:previousCount){$tray.ShowBalloonTip(4000,'GH2YARG','New songs added to your library',[Windows.Forms.ToolTipIcon]::Info)}
   if($script:previousFailures -ge 0 -and [int]$c.failed -gt $script:previousFailures){$tray.ShowBalloonTip(4000,'GH2YARG','An import needs attention. Open the monitor for details.',[Windows.Forms.ToolTipIcon]::Warning)}
   $script:previousCount=[int]$c.imported;$script:previousFailures=[int]$c.failed
  }catch{}
 })
 $timer.Start();[Windows.Forms.Application]::Run()
}finally{
 if($timer){$timer.Stop();$timer.Dispose()};if($tray){$tray.Visible=$false;$tray.Dispose()};if($menu){$menu.Dispose()};$mutex.ReleaseMutex();$mutex.Dispose()
}

