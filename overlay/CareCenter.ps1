# Integrated maintenance and update controls.
$p=$pages['Maintenance'];$null=UILabel $p 'Backup, recovery and updates' 24 572 872 34 15 $true
$ccBackup=UIText $p 24 614 670 30 'Separate backup folder';$ccPick=UIButton $p 'Choose backup folder' 706 611 190 36
$ccSave=UIButton $p 'Create backup' 24 660 180 40 $true;$ccRestore=UIButton $p 'Restore missing songs' 215 660 208 40;$ccInspect=UIButton $p 'Health history & matches' 434 660 225 40;$ccRetry=UIButton $p 'Retry failed downloads' 670 660 226 40
$ccText=NLText $p 24 713 872 210 'Maintenance output'
$null=UILabel $p 'Application updates' 24 947 872 32 15 $true
$null=UILabel $p 'Enable the GitHub release channel or select a trusted local folder. New verified releases activate on the next Start menu launch. GitHub channel: shane1762/GH2YARG-Releases.' 24 985 872 64 10 $false $uiMuted
$ccChannel=UIText $p 24 1054 670 30 'Trusted release folder';$ccUpdatePick=UIButton $p 'Choose trusted folder' 706 1051 190 36
$ccEnable=UIButton $p 'Enable local updates' 24 1097 208 38;$ccDisable=UIButton $p 'Disable updates' 244 1097 170 38;$ccCheck=UIButton $p 'Check for updates' 426 1097 195 38
$ccStatus=UILabel $p '' 24 1148 872 68 10 $false $uiMuted
$ccGithub=UIButton $p 'Enable GitHub updates' 635 1097 261 38
$null=UILabel $p 'Scheduled library care' 24 1230 872 32 15 $true
$null=UILabel $p 'Uses the backup folder above and your selected library. The running monitor performs small backup batches when idle.' 24 1270 872 44 10 $false $uiMuted
$ccDays=New-Object Windows.Forms.NumericUpDown;$ccDays.Minimum=1;$ccDays.Maximum=30;$ccDays.Value=1;$ccDays.SetBounds(24,1326,70,30);$p.Controls.Add($ccDays)
$null=UILabel $p 'days between backups' 104 1326 185 30
$ccRepair=New-Object Windows.Forms.CheckBox;$ccRepair.Text='Repair verified damaged files from backups';$ccRepair.SetBounds(305,1326,425,30);$p.Controls.Add($ccRepair)
$ccKeep=New-Object Windows.Forms.NumericUpDown;$ccKeep.Minimum=0;$ccKeep.Maximum=365;$ccKeep.Value=0;$ccKeep.SetBounds(24,1366,70,30);$p.Controls.Add($ccKeep)
$null=UILabel $p 'Keep snapshots (0 = unlimited)' 104 1366 250 30
$ccReserve=New-Object Windows.Forms.NumericUpDown;$ccReserve.Minimum=0;$ccReserve.Maximum=10000;$ccReserve.Value=5;$ccReserve.SetBounds(390,1366,80,30);$p.Controls.Add($ccReserve)
$null=UILabel $p 'Minimum free GB' 480 1366 300 30
$ccSchedule=UIButton $p 'Enable scheduled care' 24 1410 220 38 $true;$ccScheduleOff=UIButton $p 'Disable schedule' 258 1410 180 38
$null=UILabel $p 'Background task center' 24 1470 872 32 15 $true
$ccTasks=NLText $p 24 1510 872 245 'Current and recent background tasks'
$p.AutoScrollMinSize=New-Object Drawing.Size(920,1790)
$ccSched=ReadJsonUI (Join-Path $homeDir 'schedule-settings.json');if($ccSched){$ccDays.Value=[Math]::Max(1,[Math]::Min(30,[int]$ccSched.days));$ccRepair.Checked=[bool]$ccSched.repair;$ccKeep.Value=[Math]::Max(0,[Math]::Min(365,[int]$ccSched.keep));if($null -ne $ccSched.min_free_gb){$ccReserve.Value=[Math]::Max(0,[Math]::Min(10000,[int]$ccSched.min_free_gb))};if($ccSched.backup){$ccBackup.Text=[string]$ccSched.backup}}
$script:ccJob=$null;$script:ccUpdateJob=$null;$script:ccLastCheck=[DateTime]::MinValue
$ccConfig=ReadJsonUI (Join-Path $homeDir 'update-settings.json');if($ccConfig){$ccChannel.Text=[string]$ccConfig.folder}
$ccPrefs=ReadJsonUI (Join-Path $homeDir 'care-settings.json');if($ccPrefs -and !$ccSched){$ccBackup.Text=[string]$ccPrefs.backup}
function CCStart($action){
 if($script:ccJob){return};$lib=NLActualLibrary;if(!$lib -or !(Test-Path -LiteralPath $lib -PathType Container)){InfoUI 'Choose a YARG library in Song browser first.';return}
 if($action -ne 'summary' -and !(Test-Path -LiteralPath $ccBackup.Text -PathType Container)){InfoUI 'Choose an existing separate backup folder.';return}
 $script:ccResult=Join-Path $homeDir ('care-'+[Guid]::NewGuid().ToString('N')+'.json')
 $arg='"'+(Join-Path $root 'care_center.py')+'" --base "'+$homeDir+'" --root "'+$lib.TrimEnd([char[]]@('\','/'))+'" --action '+$action+' --out "'+$script:ccResult+'"'
 if($action -ne 'summary'){$arg+=' --backup "'+$ccBackup.Text.TrimEnd([char[]]@('\','/'))+'"';@{backup=$ccBackup.Text}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $homeDir 'care-settings.json') -Encoding UTF8}
 if($action -eq 'restore' -and $script:ccSnapshot){$arg+=' --snapshot "'+$script:ccSnapshot+'"'}
 $ccText.Text='Working: '+$action+' (large libraries may take time)';foreach($b in @($ccSave,$ccRestore,$ccInspect)){$b.Enabled=$false}
 try{$script:ccJob=Start-Process -FilePath (Join-Path $root 'runtime\pythonw.exe') -ArgumentList $arg -WorkingDirectory $root -WindowStyle Hidden -PassThru}catch{$ccText.Text=$_.Exception.Message;foreach($b in @($ccSave,$ccRestore,$ccInspect)){$b.Enabled=$true}}
}
function CCUpdateCheck {
 if($script:ccUpdateJob){return}
 $script:ccLastCheck=[DateTime]::UtcNow
 $script:ccUpdateJob=Start-Process -FilePath (Join-Path $root 'runtime\pythonw.exe') -ArgumentList ('"'+(Join-Path $root 'app_update.py')+'" --check --base "'+$homeDir+'"') -WorkingDirectory $root -WindowStyle Hidden -PassThru
}
function CCTick {
 if($script:ccJob -and $script:ccJob.HasExited){
  $d=ReadJsonUI $script:ccResult;$script:ccJob.Dispose();$script:ccJob=$null;foreach($b in @($ccSave,$ccRestore,$ccInspect)){$b.Enabled=$true}
  if(!$d){$ccText.Text='Operation returned no report.'}elseif($d.error){$ccText.Text=$d.error}else{$lines=@($d.message);foreach($r in @($d.history)){if($r){$lines+=('{0}: {1} songs, {2} checked, {3} warnings, {4} failed, {5} duplicate groups' -f $r.day,$r.total,$r.checked,$r.warnings,$r.failed,$r.groups)}};foreach($g in @($d.cross_title)){if($g){$lines+='Possible cross-title match:';foreach($r in $g.songs){$lines+=($r.artist+' - '+$r.title+' | '+$r.path)}}};foreach($g in @($d.encoding_variants)){if($g){$lines+=('Possible encoding variant: '+$g.evidence+' score '+$g.score);foreach($r in $g.songs){$lines+=($r.artist+' - '+$r.title+' | '+$r.path)}}};foreach($r in @($d.results)){if($r){$lines+=($r.status+' | '+$r.path+' | '+$r.reason)}};$ccText.Text=$lines -join "`r`n"}
 }
 if($script:ccUpdateJob -and $script:ccUpdateJob.HasExited){$script:ccUpdateJob.Dispose();$script:ccUpdateJob=$null}
 $u=ReadJsonCachedUI (Join-Path $homeDir 'update-status.json');if($u){$ccStatus.Text=$u.message}
 $b=ReadJsonCachedUI (Join-Path $homeDir 'Monitor\scheduled-status.json');$m=ReadJsonCachedUI (Join-Path $homeDir 'Monitor\status.json');$h=ReadJsonCachedUI (Join-Path $homeDir 'Monitor\health\summary.json');$lines=@()
 if($b){$lines+=('Scheduled backup: '+$b.state+' | '+$b.message)}
 if($m){$lines+=('Monitor: '+$m.phase+' | '+$m.active);foreach($k in @('waiting','queued','retry','failed','imported')){$lines+=($k+': '+$m.counts.$k)};if($m.refresh){$lines+=('YARG refresh: '+$m.refresh.message)};foreach($r in @($m.recent|Select-Object -First 6)){if($r){$lines+=('Recent: '+$r.state+' | '+$r.path)}}};if($h){$lines+=('Health checks remaining: '+$h.pending)}
 if($u){$lines+=('Application updates: '+$u.state+' | '+$u.message)}
 if($script:ccJob){$lines+='Manual maintenance: running'}
 $joined=$lines -join "`r`n";if($ccTasks.Text -ne $joined){$ccTasks.Text=$joined}
 $cfgU=ReadJsonCachedUI (Join-Path $homeDir 'update-settings.json');if($cfgU.enabled -and ([DateTime]::UtcNow-$script:ccLastCheck).TotalMinutes -ge 10){CCUpdateCheck}
}
$ccPick.Add_Click({PickFolderUI $ccBackup});$ccSave.Add_Click({CCStart 'backup'});$ccRestore.Add_Click({
 if(!(ConfirmUI 'Restore missing songs from a verified backup? Existing files will not be overwritten. Close YARG first.')){return}
 $script:ccSnapshot='latest.json'
 if(ConfirmUI 'Use the latest backup? Choose No to select a historical snapshot.'){CCStart 'restore';return}
 $d=New-Object Windows.Forms.OpenFileDialog;$d.Filter='Backup snapshot (*.json)|*.json';$d.InitialDirectory=$ccBackup.Text
 if($d.ShowDialog() -eq 'OK'){$script:ccSnapshot=[IO.Path]::GetFileName($d.FileName);CCStart 'restore'};$d.Dispose()
});$ccInspect.Add_Click({CCStart 'summary'});$ccRetry.Add_Click({SendMonitorFlag 'retry.request'})
$ccUpdatePick.Add_Click({PickFolderUI $ccChannel})
$ccEnable.Add_Click({if(!(Test-Path -LiteralPath $ccChannel.Text -PathType Container)){InfoUI 'Choose a dedicated release folder first.';return};if(ConfirmUI 'Trust this folder to supply future executable updates? Only place releases you obtained from a trusted source here. Do not use your general Downloads folder.'){@{enabled=$true;folder=$ccChannel.Text}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $homeDir 'update-settings.json') -Encoding UTF8;CCUpdateCheck}})
$ccDisable.Add_Click({@{enabled=$false;folder=''}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $homeDir 'update-settings.json') -Encoding UTF8;$ccStatus.Text='Automatic updates disabled.'});$ccCheck.Add_Click({CCUpdateCheck})

$ccGithub.Add_Click({if(ConfirmUI 'Trust releases published by shane1762/GH2YARG-Releases on GitHub? Updates require a valid digital signature and matching SHA-256 checksum; unsigned packages are rejected.'){@{enabled=$true;channel='github'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $homeDir 'update-settings.json') -Encoding UTF8;CCUpdateCheck}})
$ccSchedule.Add_Click({
 $lib=NLActualLibrary
 if(!$lib -or !(Test-Path -LiteralPath $lib -PathType Container) -or !(Test-Path -LiteralPath $ccBackup.Text -PathType Container)){InfoUI 'Select the library and a separate existing backup folder first.';return}
 if($ccRepair.Checked -and !(ConfirmUI 'Allow verified repair from backups while YARG is closed? Original files remain in the recovery vault.')){return}
 if($ccKeep.Value -gt 0 -and !(ConfirmUI ('Keep only the latest '+$ccKeep.Value+' backup snapshots? Older backup versions and their unreferenced backup objects may be permanently deleted. Your active song library is never deleted.'))){return}
 @{enabled=$true;root=$lib;backup=$ccBackup.Text;days=[int]$ccDays.Value;repair=$ccRepair.Checked;keep=[int]$ccKeep.Value;min_free_gb=[int]$ccReserve.Value}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $homeDir 'schedule-settings.json') -Encoding UTF8
 InfoUI 'Scheduled care enabled. Keep the background monitor running for this library.'
})
$ccScheduleOff.Add_Click({@{enabled=$false}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $homeDir 'schedule-settings.json') -Encoding UTF8;InfoUI 'Scheduled care disabled. Existing backups retained.'})
