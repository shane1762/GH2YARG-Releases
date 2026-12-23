# Per-user, opt-in background monitor configuration and control.
param([string]$SuggestedOutput='')
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$sourceApp=$PSScriptRoot
. (Join-Path $sourceApp 'UI.ps1')
$homeDir=Join-Path $env:LOCALAPPDATA 'GH2YARG\Monitor'
$appDir=Join-Path $env:LOCALAPPDATA 'GH2YARG\MonitorApp-v29'
[IO.Directory]::CreateDirectory($homeDir)|Out-Null
$cfgPath=Join-Path $homeDir 'config.json';$statusPath=Join-Path $homeDir 'status.json'
$startupDir=[Environment]::GetFolderPath('Startup');$shortcut=Join-Path $startupDir 'GH2YARG Monitor.lnk'
$exe=Join-Path $appDir 'runtime\pythonw.exe';$cli=Join-Path $appDir 'runtime\python.exe';$worker=Join-Path $appDir 'monitor.py'
$formM=New-Object Windows.Forms.Form;$formM.Icon=New-Object Drawing.Icon((Join-Path $sourceApp 'GH2YARG.ico'))
$formM.Text='GH2YARG v2.9 | Background library monitor';$formM.Size=New-Object Drawing.Size(1010,675);$formM.MinimumSize=New-Object Drawing.Size(1010,675)
$formM.StartPosition='CenterScreen';$formM.AutoScaleMode='Dpi';$formM.Font=New-Object Drawing.Font('Segoe UI',10);$formM.BackColor=$uiBg
$tabsM=New-Object Windows.Forms.TabControl;$tabsM.Dock='Fill';$formM.Controls.Add($tabsM)
$setupM=New-Object Windows.Forms.TabPage;$setupM.Text='Import settings';$setupM.BackColor=$uiBg;$setupM.AutoScroll=$true;$tabsM.TabPages.Add($setupM)
$activityM=New-Object Windows.Forms.TabPage;$activityM.Text='Monitor activity';$activityM.BackColor=$uiBg;$activityM.AutoScroll=$true;$tabsM.TabPages.Add($activityM)
$monitorParent=$setupM
function ML($text,$x,$y,$w,$h){return (UILabel $monitorParent $text $x $y $w $h)}
function MB($text,$x,$y,$w,$h){return (UIButton $monitorParent $text $x $y $w $h)}
function MT($x,$y,$w,$h){return (UIText $monitorParent $x $y $w $h 'Monitor field')}
$heading=ML 'Automatic song imports' 20 12 940 36;$heading.Font=New-Object Drawing.Font('Segoe UI',20,[Drawing.FontStyle]::Bold)
$null=ML 'Watch folders (one per line)' 20 61 210 25
$watch=MT 230 57 628 76;$watch.Multiline=$true;$watch.Height=76;$watch.ScrollBars='Vertical'
$addWatch=MB 'Add folder...' 865 57 110 32
$null=ML 'YARG library output' 20 145 200 25;$out=MT 230 141 628 30;$browseOut=MB 'Browse...' 865 140 110 32
$null=ML 'Optional repair backup' 20 185 200 25;$backup=MT 230 181 628 30;$browseBackup=MB 'Browse...' 865 180 110 32
$null=ML 'Organization' 20 224 130 25
$group=New-Object Windows.Forms.ComboBox;$group.DropDownStyle='DropDownList';$group.SetBounds(150,220,218,30);$null=$group.Items.Add('Artist / Song');$null=$group.Items.Add('Artist / Album / Song');$null=$group.Items.Add('Flat song folders');$group.SelectedIndex=0;$setupM.Controls.Add($group)
$null=ML 'Drum layout' 386 224 115 25
$drums=New-Object Windows.Forms.ComboBox;$drums.DropDownStyle='DropDownList';$drums.SetBounds(500,220,358,30);$null=$drums.Items.Add('Keep original 4 / 5 lane layout');$null=$drums.Items.Add('Four-lane standard');$null=$drums.Items.Add('Five-lane Guitar Hero');$drums.SelectedIndex=0;$setupM.Controls.Add($drums)
$null=ML 'Check every (seconds)' 20 264 195 25
$interval=New-Object Windows.Forms.NumericUpDown;$interval.SetBounds(230,260,90,30);$interval.Minimum=2;$interval.Maximum=300;$interval.Value=5;$setupM.Controls.Add($interval)
$null=ML 'Wait for stable files (seconds)' 350 264 260 25
$settle=New-Object Windows.Forms.NumericUpDown;$settle.SetBounds(610,260,100,30);$settle.Minimum=5;$settle.Maximum=3600;$settle.Value=30;$setupM.Controls.Add($settle)
$initial=New-Object Windows.Forms.CheckBox;$initial.Text='Import existing files on first scan';$initial.SetBounds(20,299,330,30);$setupM.Controls.Add($initial)
$login=New-Object Windows.Forms.CheckBox;$login.Text='Start monitor automatically when I sign in';$login.SetBounds(360,299,455,30);$setupM.Controls.Add($login);$login.Checked=Test-Path $shortcut
$health=New-Object Windows.Forms.CheckBox;$health.Text='Scheduled health checks';$health.SetBounds(20,335,220,30);$health.Checked=$true;$setupM.Controls.Add($health)
$days=New-Object Windows.Forms.NumericUpDown;$days.SetBounds(242,335,55,30);$days.Minimum=1;$days.Maximum=90;$days.Value=7;$setupM.Controls.Add($days)
$null=ML 'days' 301 338 52 25
$refresh=New-Object Windows.Forms.CheckBox;$refresh.Text='Refresh YARG automatically on next launch';$refresh.SetBounds(360,335,520,30);$setupM.Controls.Add($refresh)
$autoRepair=New-Object Windows.Forms.CheckBox;$autoRepair.Text='Auto-repair verified backup matches (YARG closed)';$autoRepair.SetBounds(20,370,490,32);$setupM.Controls.Add($autoRepair)
$deepAudio=New-Object Windows.Forms.CheckBox;$deepAudio.Text='Deep audio checks if FFmpeg is installed';$deepAudio.SetBounds(520,370,460,32);$setupM.Controls.Add($deepAudio)
$start=UIButton $setupM 'Save & start monitor' 20 425 210 42 $true
$saveOnly=UIButton $setupM 'Save settings only' 240 425 210 42
$null=UILabel $setupM 'Monitoring is optional. Save settings only leaves the monitor stopped. Sign-in startup is off unless selected.' 464 425 500 65 10 $false $uiMuted
$monitorParent=$activityM
$headingA=ML 'Monitor activity' 20 12 940 36;$headingA.Font=New-Object Drawing.Font('Segoe UI',20,[Drawing.FontStyle]::Bold)
$pause=MB 'Pause / resume' 20 58 150 36;$stop=MB 'Stop & disable' 180 58 140 36;$retry=MB 'Retry failed' 330 58 120 36;$include=MB 'Queue existing' 460 58 142 36;$logs=MB 'Open logs' 612 58 126 36;$openOut=MB 'Open library' 748 58 154 36
$status=ML 'Monitor stopped. Configure folders and select Save & start.' 20 110 950 30
$counts=ML '' 20 145 950 28;$counts.Font=New-Object Drawing.Font('Segoe UI',11,[Drawing.FontStyle]::Bold)
$active=ML '' 20 180 950 45
$gridM=New-Object Windows.Forms.ListView;UIStyleList $gridM;$gridM.SetBounds(20,230,950,205)
$null=$gridM.Columns.Add('State',110);$null=$gridM.Columns.Add('Source',340);$null=$gridM.Columns.Add('Attempts',80);$null=$gridM.Columns.Add('Details',400);$activityM.Controls.Add($gridM)
$detail=MT 20 449 950 105;$detail.Multiline=$true;$detail.Height=105;$detail.ReadOnly=$true;$detail.ScrollBars='Vertical'
$script:monitorProcess=$null;$script:lastStatusStamp=''
function PickFolderM($box,$append){$f=New-Object Windows.Forms.FolderBrowserDialog;if($f.ShowDialog() -eq 'OK'){if($append -and $box.Text.Trim()){$box.AppendText([Environment]::NewLine+$f.SelectedPath)}else{$box.Text=$f.SelectedPath}};$f.Dispose()}
$addWatch.Add_Click({PickFolderM $watch $true});$browseOut.Add_Click({PickFolderM $out $false});$browseBackup.Add_Click({PickFolderM $backup $false})
if(Test-Path $cfgPath){
 try{$c=Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8|ConvertFrom-Json;$watch.Text=($c.watch_folders -join [Environment]::NewLine);$out.Text=$c.output;$backup.Text=$c.backup;$group.SelectedIndex=[Math]::Max(0,[Array]::IndexOf(@('artist','album','flat'),$c.group));$drums.SelectedIndex=[Math]::Max(0,[Array]::IndexOf(@('keep','four','five'),$c.drums));$interval.Value=[Math]::Min(300,[Math]::Max(2,[int]$c.interval_seconds));$settle.Value=[Math]::Min(3600,[Math]::Max(5,[int]$c.settle_seconds));$initial.Checked=[bool]$c.include_existing;$health.Checked=if($null -eq $c.health_enabled){$true}else{[bool]$c.health_enabled};$days.Value=if($c.health_days){[Math]::Max(1,[Math]::Min(90,[int]$c.health_days))}else{7};$refresh.Checked=[bool]$c.auto_refresh;$autoRepair.Checked=[bool]$c.auto_repair;$deepAudio.Checked=[bool]$c.deep_audio}catch{}
}else{
 $default=Join-Path $env:USERPROFILE 'Downloads';if(Test-Path $default){$watch.Text=$default};if($SuggestedOutput){$out.Text=$SuggestedOutput}
}
function Install-Monitor {
 $marker=Join-Path $appDir 'installed-v29.ok'
 if((Test-Path $marker) -and (Test-Path $exe) -and (Test-Path $worker)){return}
 if(Test-Path $appDir){throw 'Incomplete monitor installation exists. Stop the monitor and remove the incomplete MonitorApp-v29 folder under LocalAppData\GH2YARG before retrying.'}
 $staging=$appDir+'-'+[Guid]::NewGuid().ToString('N')+'.tmp';[IO.Directory]::CreateDirectory($staging)|Out-Null
 try{
  Copy-Item -Path (Join-Path $sourceApp '*') -Destination $staging -Recurse -Force
  if(!(Test-Path (Join-Path $staging 'runtime\pythonw.exe')) -or !(Test-Path (Join-Path $staging 'monitor.py'))){throw 'Bundled monitor files missing'}
  [IO.File]::WriteAllText((Join-Path $staging 'installed-v29.ok'),'2.9')
  Move-Item -LiteralPath $staging -Destination $appDir
 }finally{if(Test-Path $staging){Remove-Item -LiteralPath $staging -Recurse -Force}}
}
function Upgrade-BusyM {
 try{$u=Get-Content -LiteralPath (Join-Path $homeDir 'upgrade.json') -Raw -Encoding UTF8|ConvertFrom-Json;if($u.state -in @('checking','waiting')){$p=Get-Process -Id ([int]$u.pid) -ErrorAction Stop;return ($p.Path -eq (Join-Path $appDir 'runtime\pythonw.exe'))}}catch{};return $false
}
function Monitor-Running($s) {
 try{if($script:monitorProcess -and !$script:monitorProcess.HasExited){return $true}}catch{}
 if(!$s -or $s.phase -in @('stopped','fatal')){return $false}
 try{$p=Get-Process -Id ([int]$s.pid) -ErrorAction Stop;return ($p.Path -like '*\GH2YARG\MonitorApp-v*\runtime\pythonw.exe')}catch{return $false}
}
function Read-StatusM {if(Test-Path $statusPath){try{return (Get-Content -LiteralPath $statusPath -Raw -Encoding UTF8|ConvertFrom-Json)}catch{}};return $null}
function Save-ShortcutM {
 if($login.Checked){
  if([string]::IsNullOrWhiteSpace($startupDir)){throw 'Windows Startup folder is unavailable'}
  [IO.Directory]::CreateDirectory($startupDir)|Out-Null
  $shell=New-Object -ComObject WScript.Shell;$lnk=$shell.CreateShortcut($shortcut);$lnk.TargetPath=Join-Path $PSHOME 'powershell.exe';$lnk.Arguments='-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $appDir 'Tray.ps1')+'" -StartWorker';$lnk.WorkingDirectory=$appDir;$lnk.Description='GH2YARG library monitor (current user)';$lnk.WindowStyle=7;$lnk.IconLocation=(Join-Path $appDir 'GH2YARG.ico')+',0';$lnk.Save()
 }elseif(Test-Path $shortcut){Remove-Item -LiteralPath $shortcut -Force}
}
function Save-MonitorM([bool]$startNow){
 try{
  if((Monitor-Running (Read-StatusM)) -or (Upgrade-BusyM)){return}
  $roots=@($watch.Lines|ForEach-Object{$_.Trim()}|Where-Object{$_})
  if(!$roots.Count){throw 'Add at least one watch folder'}
  foreach($r in $roots){if(![IO.Directory]::Exists($r)){throw 'Watch folder not found: '+$r}}
  if([string]::IsNullOrWhiteSpace($out.Text)){throw 'Choose the YARG library folder'}
  if($autoRepair.Checked -and [string]::IsNullOrWhiteSpace($backup.Text)){throw 'Choose a verified backup folder before enabling automatic repair'}
  Install-Monitor
  $data=@{watch_folders=$roots;output=$out.Text.Trim();backup=$backup.Text.Trim();group=@('artist','album','flat')[$group.SelectedIndex];drums=@('keep','four','five')[$drums.SelectedIndex];interval_seconds=[int]$interval.Value;settle_seconds=[int]$settle.Value;include_existing=[bool]$initial.Checked;health_enabled=[bool]$health.Checked;health_days=[int]$days.Value;auto_refresh=[bool]$refresh.Checked;auto_repair=[bool]$autoRepair.Checked;deep_audio=[bool]$deepAudio.Checked}
  $tempCfg=$cfgPath+'.tmp';$data|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $tempCfg -Encoding UTF8
  $check=& $cli $worker --config $tempCfg --validate-config 2>&1
  if($LASTEXITCODE -ne 0){Remove-Item -LiteralPath $tempCfg -Force;throw ('Invalid settings: '+($check -join ' '))}
  if (Test-Path -LiteralPath $cfgPath) { [IO.File]::Replace($tempCfg,$cfgPath,$null) } else { [IO.File]::Move($tempCfg,$cfgPath) }
  Save-ShortcutM
  if(!$startNow){[Windows.Forms.MessageBox]::Show('Settings saved. Monitor remains stopped.','GH2YARG')|Out-Null;return}
  foreach($n in @('stop.request','pause.request')){$q=Join-Path $homeDir $n;if(Test-Path $q){Remove-Item -LiteralPath $q -Force}}
  $script:monitorProcess=Start-Process -FilePath $exe -ArgumentList ('"'+$worker+'" --config "'+$cfgPath+'" --clear-stop') -WorkingDirectory $appDir -WindowStyle Hidden -PassThru
  Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList ('-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $appDir 'Tray.ps1')+'"') -WindowStyle Hidden
  $status.Text='Starting background monitor...';$tabsM.SelectedTab=$activityM 
 }catch{[Windows.Forms.MessageBox]::Show($_.Exception.Message,'Unable to save or start monitor')|Out-Null}
}
$start.Add_Click({Save-MonitorM $true});$saveOnly.Add_Click({Save-MonitorM $false})
$pause.Add_Click({$p=Join-Path $homeDir 'pause.request';if(Test-Path $p){Remove-Item -LiteralPath $p -Force}else{[IO.File]::WriteAllText($p,'pause')}})
$stop.Add_Click({try{$login.Checked=$false;Save-ShortcutM;[IO.File]::WriteAllText((Join-Path $homeDir 'stop.request'),'stop');$status.Text='Stopping after the active song finishes; sign-in startup disabled.'}catch{[Windows.Forms.MessageBox]::Show($_.Exception.Message,'Unable to stop monitor')|Out-Null}})
$retry.Add_Click({[IO.File]::WriteAllText((Join-Path $homeDir 'retry.request'),'retry')})
$include.Add_Click({if([Windows.Forms.MessageBox]::Show('Queue existing downloads that were ignored on the first scan?','Import existing files',[Windows.Forms.MessageBoxButtons]::YesNo) -eq [Windows.Forms.DialogResult]::Yes){[IO.File]::WriteAllText((Join-Path $homeDir 'include.request'),'include')}})
$logs.Add_Click({Start-Process explorer.exe -ArgumentList ('"'+$homeDir+'"')})
$openOut.Add_Click({if(Test-Path $out.Text){Start-Process explorer.exe -ArgumentList ('"'+$out.Text+'"')}})
$gridM.Add_SelectedIndexChanged({
 if(!$gridM.SelectedItems.Count){return}
 $r=$gridM.SelectedItems[0].Tag;$lines=@($r.path,$r.message)
 foreach($song in @($r.results)){if($song){$lines+=($song.song+' | '+$song.status+' | '+$song.route+' | '+$song.output+' '+$song.reason);if($song.warnings){$lines+=($song.warnings -join '; ')}}}
 $detail.Text=$lines -join [Environment]::NewLine
})
$timerM=New-Object Windows.Forms.Timer;$timerM.Interval=1500
function Update-MonitorM {
 $s=Read-StatusM;$running=Monitor-Running $s;$upgrading=Upgrade-BusyM
 foreach($ctrl in @($watch,$out,$backup,$addWatch,$browseOut,$browseBackup,$group,$drums,$interval,$settle,$initial,$login,$health,$days,$refresh,$autoRepair,$deepAudio,$start,$saveOnly)){$ctrl.Enabled=(!$running -and !$upgrading)}
 foreach($ctrl in @($pause,$stop,$retry,$include)){$ctrl.Enabled=($running -and !$upgrading)}
 if($upgrading){$status.Text='Automatic monitor update in progress. Existing conversion will finish first.';return};if(!$s){return}
 if($running){$status.Text='Background monitor: '+$s.phase+' | Close this window to keep it running'}elseif($s.phase -eq 'fatal'){$status.Text='Monitor error: '+$s.message}else{$status.Text='Monitor stopped | Previous state: '+$s.phase}
 $c=$s.counts;$counts.Text=('Imported {0}   Duplicate {1}   Waiting {2}   Queued {3}   Retrying {4}   Failed {5}   Ignored {6}   Skipped {7}   Held {8}   Excluded {9}' -f [int]$c.imported,[int]$c.duplicate,[int]$c.waiting,[int]$c.queued,[int]$c.retry,[int]$c.failed,[int]$c.ignored,[int]$c.skipped,[int]$c.held,[int]$c.excluded)
 $active.Text=if($s.active){'Active: '+$s.active}else{($s.problems -join '; ')+' | Health: '+[int]$s.health.counts.healthy+' healthy, '+[int]$s.health.counts.failed+' failed, '+[int]$s.health.pending+' pending | Refresh: '+$s.refresh.state}
 if([string]$s.updated -ne $script:lastStatusStamp){
  $selected='';if($gridM.SelectedItems.Count){$selected=$gridM.SelectedItems[0].Tag.path}
  $gridM.BeginUpdate();$gridM.Items.Clear()
  foreach($r in @($s.recent)){if(!$r){continue};$row=New-Object Windows.Forms.ListViewItem([string]$r.state);$null=$row.SubItems.Add([string]$r.path);$null=$row.SubItems.Add([string]$r.attempts);$null=$row.SubItems.Add([string]$r.message);$row.Tag=$r;if($r.state -eq 'failed'){$row.ForeColor=[Drawing.Color]::Firebrick};if($r.state -eq 'imported'){$row.ForeColor=[Drawing.Color]::DarkGreen};$null=$gridM.Items.Add($row);if($r.path -eq $selected){$row.Selected=$true}}
  $gridM.EndUpdate();$script:lastStatusStamp=[string]$s.updated
 }
}
$timerM.Add_Tick({try{Update-MonitorM}catch{}})
try{Update-MonitorM;if(Monitor-Running (Read-StatusM)){$tabsM.SelectedTab=$activityM}}catch{}
SetUITheme $formM (SavedDarkTheme);$timerM.Start();[void]$formM.ShowDialog();$timerM.Stop();$timerM.Dispose();$formM.Dispose()

