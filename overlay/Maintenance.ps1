# GH2YARG v1.0 maintenance; explicit operations only.
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$root=$PSScriptRoot;. (Join-Path $root 'UI.ps1');$homeDir=Join-Path $env:LOCALAPPDATA 'GH2YARG\Monitor';$cfg=Join-Path $homeDir 'config.json'
if(!(Test-Path $cfg)){[Windows.Forms.MessageBox]::Show('Configure and start the background monitor first.','GH2YARG')|Out-Null;return}
$form=New-Object Windows.Forms.Form;$form.Icon=New-Object Drawing.Icon((Join-Path $root 'GH2YARG.ico'));$form.Text='GH2YARG 2.9 | Library maintenance and undo';$form.Size=New-Object Drawing.Size(940,720);$form.StartPosition='CenterScreen';$form.BackColor=$uiBg;$form.AutoScaleMode='Dpi';$form.AutoScroll=$true;$form.Font=New-Object Drawing.Font('Segoe UI',10)
function ButtonM($t,$x,$y,$w){return (UIButton $form $t $x $y $w 35)}
$intro=New-Object Windows.Forms.Label;$intro.Text='Close YARG before applying repairs, archiving alternatives, or undoing operations. Originals are preserved in the recovery vault.';$intro.SetBounds(18,15,880,50);$form.Controls.Add($intro)
$dashboard=ButtonM 'Manage duplicates' 18 72 150;$repair=ButtonM 'Batch verified repair' 178 72 175;$archive=ButtonM 'Apply archive plan' 363 72 175;$undo=ButtonM 'Undo selected operation' 548 72 190;$reload=ButtonM 'Refresh history' 748 72 150
$history=New-Object Windows.Forms.ListView;UIStyleList $history;$history.SetBounds(18,120,880,280);$null=$history.Columns.Add('Operation',110);$null=$history.Columns.Add('State',100);$null=$history.Columns.Add('Original path',470);$null=$history.Columns.Add('ID',190);$form.Controls.Add($history)
$recover=ButtonM 'Recover interrupted transactions' 18 605 265
$details=New-Object Windows.Forms.TextBox;$details.Multiline=$true;$details.ReadOnly=$true;$details.ScrollBars='Vertical';$details.SetBounds(18,415,880,180);$form.Controls.Add($details)
$script:job=$null;$script:result=$null;$script:timer=New-Object Windows.Forms.Timer;$script:timer.Interval=500
function RunM($action,$plan,$id){
 if($script:job -and !$script:job.HasExited){return}
 $script:result=Join-Path $homeDir ('maintenance-'+[Guid]::NewGuid().ToString('N')+'.json')
 $argsM='"'+(Join-Path $root 'maintenance.py')+'" --config "'+$cfg+'" --action '+$action+' --result "'+$script:result+'"'
 if($plan){$argsM+=' --plan "'+$plan+'"'};if($id){$argsM+=' --id "'+$id+'"'}
 $details.Text='Working: '+$action;foreach($b in @($repair,$archive,$undo,$reload,$recover)){$b.Enabled=$false}
 $script:job=Start-Process -FilePath (Join-Path $root 'runtime\pythonw.exe') -ArgumentList $argsM -WorkingDirectory $root -WindowStyle Hidden -PassThru
 $script:timer.Start()
}
$script:timer.Add_Tick({
 if(!$script:job -or !$script:job.HasExited){return}
 $script:timer.Stop();foreach($b in @($repair,$archive,$undo,$reload,$recover)){$b.Enabled=$true}
 try{$d=Get-Content -LiteralPath $script:result -Raw -Encoding UTF8|ConvertFrom-Json
 if($d.error){$details.Text=$d.error;return}
 $history.Items.Clear();foreach($r in @($d.history)){if(!$r){continue};$item=New-Object Windows.Forms.ListViewItem([string]$r.kind);$null=$item.SubItems.Add([string]$r.state);$null=$item.SubItems.Add([string]$r.path);$null=$item.SubItems.Add([string]$r.id);$item.Tag=$r;$null=$history.Items.Add($item)}
 $lines=@('Recovery vault: '+$d.vault);foreach($r in @($d.results)){if($r){$lines+=($r.status+' | '+$r.path+' | '+$r.reason);foreach($f in @($r.repairs)){$lines+=$f}}};$details.Text=$lines -join [Environment]::NewLine
 }catch{$details.Text='Could not read maintenance results: '+$_.Exception.Message}
})
$dashboard.Add_Click({$p=Join-Path $homeDir 'health\dashboard.html';if(Test-Path $p){Start-Process $p}else{[Windows.Forms.MessageBox]::Show('Run a library health check first.','GH2YARG')|Out-Null}})
$repair.Add_Click({if([Windows.Forms.MessageBox]::Show('Repair all corrupt loose song folders in the last health report using exact matching backup bytes? Originals are preserved.','Confirm repair',[Windows.Forms.MessageBoxButtons]::YesNo) -eq 'Yes'){RunM 'repair' '' ''}})
$archive.Add_Click({$d=New-Object Windows.Forms.OpenFileDialog;$d.Filter='Archive plan (*.json)|*.json';if($d.ShowDialog() -eq 'OK'){if([Windows.Forms.MessageBox]::Show('Archive explicitly selected alternatives from this plan? Preferred versions stay in the library. Every move is reversible.','Confirm archive',[Windows.Forms.MessageBoxButtons]::YesNo) -eq 'Yes'){RunM 'archive' $d.FileName ''}};$d.Dispose()})
$undo.Add_Click({if($history.SelectedItems.Count){$r=$history.SelectedItems[0].Tag;if($r.state -ne 'committed'){return};if([Windows.Forms.MessageBox]::Show(('Restore original version at '+$r.path+'? Changed songs will never be overwritten.'),'Confirm undo',[Windows.Forms.MessageBoxButtons]::YesNo) -eq 'Yes'){RunM 'undo' '' $r.id}}})
$reload.Add_Click({RunM 'history' '' ''});$recover.Add_Click({if([Windows.Forms.MessageBox]::Show('Recover incomplete transactions? YARG must be closed.','Confirm recovery',[Windows.Forms.MessageBoxButtons]::YesNo) -eq 'Yes'){RunM 'recover' '' ''}})
$form.Add_FormClosing({param($s,$e) if($script:job -and !$script:job.HasExited){$e.Cancel=$true;[Windows.Forms.MessageBox]::Show('Wait for the maintenance operation to finish.','GH2YARG')|Out-Null}})
SetUITheme $form (SavedDarkTheme);RunM 'history' '' '';[void]$form.ShowDialog();$script:timer.Dispose();$form.Dispose()

