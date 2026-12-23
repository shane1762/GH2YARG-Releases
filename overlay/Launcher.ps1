# GH2YARG v2.9 | Unified desktop workspace
param([string]$InitialPage='Overview')
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$root=$PSScriptRoot
. (Join-Path $root 'UI.ps1')
$python=Join-Path $root 'runtime\python.exe'
if(!(Test-Path $python)){[Windows.Forms.MessageBox]::Show('Bundled runtime missing.','GH2YARG')|Out-Null;exit 1}
$homeDir=Join-Path $env:LOCALAPPDATA 'GH2YARG'
[IO.Directory]::CreateDirectory($homeDir)|Out-Null
$monitorDir=Join-Path $homeDir 'Monitor';$configPath=Join-Path $monitorDir 'config.json'
$prefPath=Join-Path $homeDir 'ui-settings.json'
function ReadJsonUI($p){if(!$p){return $null};if(Test-Path -LiteralPath $p){try{return Get-Content -LiteralPath $p -Raw -Encoding UTF8|ConvertFrom-Json}catch{}};return $null}
$script:uiJsonCache=@{}
function ReadJsonCachedUI($p){if(!$p){return $null};try{$f=Get-Item -LiteralPath $p -ErrorAction Stop;$key=$f.FullName;$stamp=$f.LastWriteTimeUtc.Ticks.ToString()+'|'+$f.Length;$old=$script:uiJsonCache[$key];if($old -and $old.stamp -eq $stamp){return $old.data};$d=ReadJsonUI $p;if($d){$script:uiJsonCache[$key]=@{stamp=$stamp;data=$d}};return $d}catch{return $null}}
function InfoUI($s,$title='GH2YARG'){[Windows.Forms.MessageBox]::Show($s,$title)|Out-Null}
function ConfirmUI($s,$title='Confirm'){return ([Windows.Forms.MessageBox]::Show($s,$title,[Windows.Forms.MessageBoxButtons]::YesNo,[Windows.Forms.MessageBoxIcon]::Question) -eq 'Yes')}
function PickFolderUI($box){$d=New-Object Windows.Forms.FolderBrowserDialog;if(Test-Path -LiteralPath $box.Text -PathType Container){$d.SelectedPath=$box.Text};if($d.ShowDialog() -eq 'OK'){$box.Text=$d.SelectedPath};$d.Dispose()}
function OpenFolderUI($p){if($p -and (Test-Path -LiteralPath $p -PathType Container)){Start-Process explorer.exe -ArgumentList ('"'+$p+'"')}else{InfoUI 'Choose an existing folder first.'}}
function OpenFileUI($p,$missing){if($p -and (Test-Path -LiteralPath $p -PathType Leaf)){Start-Process -FilePath $p}else{InfoUI $missing}}
$form=New-Object Windows.Forms.Form;$form.Icon=New-Object Drawing.Icon((Join-Path $root 'GH2YARG.ico'));$form.Text='GH2YARG 2.9 | Your song library';$form.StartPosition='CenterScreen';$form.Size=New-Object Drawing.Size(1180,790);$form.MinimumSize=New-Object Drawing.Size(820,650);$form.BackColor=$uiBg;$form.Font=New-Object Drawing.Font('Segoe UI',10);$form.AutoScaleMode='Dpi'
$side=New-Object Windows.Forms.Panel;$side.Dock='Left';$side.Width=208;$side.BackColor=$uiNav
$body=New-Object Windows.Forms.Panel;$body.Dock='Fill';$body.BackColor=$uiBg
$form.Controls.Add($body);$form.Controls.Add($side)
$null=UILabel $side 'GH2YARG' 18 22 180 36 20 $true $uiWhite
$null=UILabel $side 'Library manager' 20 64 175 24 10 $false ([Drawing.Color]::LightSteelBlue)
$pages=@{};$nav=@{};$pageNames=@('Overview','Import songs','Import results','Song browser','Duplicate management','Analytics','Automation','Library health','Notifications','Maintenance','Help')
$y=96
foreach($name in $pageNames){
 $p=New-Object Windows.Forms.Panel;$p.Dock='Fill';$p.AutoScroll=$true;$p.AutoScrollMinSize=New-Object Drawing.Size(920,660);$p.BackColor=$uiBg;$p.Visible=$false;$body.Controls.Add($p);$pages[$name]=$p
 $b=UIButton $side $name 12 $y 184 36;$b.TextAlign='MiddleLeft';$b.Padding=New-Object Windows.Forms.Padding(10,0,0,0);$b.FlatAppearance.BorderSize=0;$b.ForeColor=$uiWhite;$b.BackColor=$uiNav;$b.Tag=$name;$nav[$name]=$b;$y+=40
 $b.Add_Click({param($sender,$e) ShowPage ([string]$sender.Tag)})
}
$navFooter=UILabel $side 'v2.9  |  Offline' 18 690 180 28 10 $false ([Drawing.Color]::LightSteelBlue);$navFooter.Dock='Bottom';$navFooter.Padding=New-Object Windows.Forms.Padding(18,0,0,0)
function ShowPage($name){foreach($k in $pages.Keys){$pages[$k].Visible=($k -eq $name);$nav[$k].BackColor=if($k -eq $name){$uiAccent}else{$uiNav}};$pages[$name].BringToFront();$script:currentPage=$name;if($name -eq 'Notifications'){RefreshNotes};if($name -in @('Song browser','Duplicate management','Analytics')){NLEnter}}
$script:currentPage='Overview'
# OVERVIEW
$p=$pages['Overview'];UIHeader $p 'Your song library' 'Import music, automate downloads, and keep your YARG library healthy.'
$homeLibrary=UIPanel $p 24 101 872 106
$null=UILabel $homeLibrary 'YARG library folder' 16 11 750 26 12 $true
$homePath=UILabel $homeLibrary 'No library selected' 16 42 624 52 10 $false $uiMuted
$homeOpen=UIButton $homeLibrary 'Open folder' 654 42 200 36
$homeImported=UIMetric $p 24 223 208 'Imported downloads';$homeHealthy=UIMetric $p 245 223 208 'Healthy songs';$homeIssues=UIMetric $p 466 223 208 'Needs attention';$homeDups=UIMetric $p 687 223 209 'Duplicate groups'
$homeStatus=UIPanel $p 24 330 872 86
$homeMonitor=UILabel $homeStatus 'Background monitor is stopped' 16 12 615 30 15 $true
$homeMonitorText=UILabel $homeStatus 'Automatic imports are off unless you start monitoring.' 16 46 620 29 10 $false $uiMuted
$homeConfigure=UIButton $homeStatus 'Monitor settings' 654 22 200 40 $true
$null=UILabel $p 'What would you like to do?' 24 435 860 30 15 $true
$homeImport=UIButton $p 'Import songs' 24 476 278 59 $true
$homeCheck=UIButton $p 'Check library health' 321 476 278 59
$homeReview=UIButton $p 'Review duplicates' 618 476 278 59
$null=UILabel $p 'Convert or organize a folder or archive.' 24 543 270 45 10 $false $uiMuted
$null=UILabel $p 'Find missing charts, damaged files, and warnings.' 321 543 270 45 10 $false $uiMuted
$null=UILabel $p 'Compare alternate versions before archiving.' 618 543 270 45 10 $false $uiMuted
$homeSetup=UIButton $p 'Guided setup' 24 605 270 38
$homeBrowse=UIButton $p 'Browse my songs' 321 605 278 38
$homeTheme=UIButton $p 'Toggle light / dark theme' 618 605 278 38
# IMPORT
$p=$pages['Import songs'];UIHeader $p 'Import songs' 'Choose your source and output. Your original files are always preserved.'
$card=UIPanel $p 24 99 872 255
$null=UILabel $card 'Import type' 16 14 150 28 11 $true
$mode=New-Object Windows.Forms.ComboBox;$mode.DropDownStyle='DropDownList';$mode.SetBounds(170,12,678,30);$mode.AccessibleName='Import type';$null=$mode.Items.Add('Guitar Hero World Tour / GHWTDE - convert to YARG');$null=$mode.Items.Add('YARG / Clone Hero / SNG - organize and validate');$mode.SelectedIndex=0;$card.Controls.Add($mode)
$null=UILabel $card 'Source' 16 58 150 26 11 $true
$source=UIText $card 170 56 471 30 'Source folder or archive'
$sourceFolder=UIButton $card 'Folder...' 651 54 92 32
$sourceZip=UIButton $card 'Archive...' 752 54 96 32
$null=UILabel $card 'Output folder' 16 104 150 26 11 $true
$output=UIText $card 170 102 573 30 'YARG output folder'
$outputFolder=UIButton $card 'Browse...' 752 100 96 32
$null=UILabel $card 'Drop a single folder or archive into Source. ZIP, RAR, 7z and SNG supported.' 170 140 678 28 9 $false $uiMuted
$scan=New-Object Windows.Forms.CheckBox;$scan.Text='Scan only (preview without importing songs)';$scan.SetBounds(16,176,450,30);$card.Controls.Add($scan)
$options=UIButton $card 'Advanced options' 658 173 190 35
$planLabel=UILabel $card 'GH import: exclude existing artist/title; hold incomplete instruments.' 16 220 832 27 10 $false $uiMuted
$start=UIButton $p 'Start import' 24 368 190 42 $true
$goResults=UIButton $p 'View import results' 224 368 200 42
$retryImport=UIButton $p 'Retry failed / held' 434 368 210 42
$script:retryReport=$null
$null=UILabel $p 'For mixed download folders, use Automation to identify and route both song types automatically.' 24 427 872 44 10 $false $uiMuted
$null=UILabel $p 'Scan only checks the source and reports issues without adding songs to your library.' 24 475 872 46 10 $false $uiMuted
# IMPORT RESULTS
$p=$pages['Import results'];UIHeader $p 'Import results' 'Follow progress, search results, and inspect errors without losing your import settings.'
$state=UILabel $p 'No import has started.' 24 100 872 31 12 $true
$bar=New-Object Windows.Forms.ProgressBar;$bar.SetBounds(24,136,872,18);$p.Controls.Add($bar)
$counts=UILabel $p '' 24 162 872 35 10 $true
$active=UILabel $p '' 24 198 872 42 10 $false $uiMuted
$stop=UIButton $p 'Stop safely' 24 244 155 38;$stop.Enabled=$false
$backImport=UIButton $p 'Import settings' 189 244 165 38
$report=UIButton $p 'Open report folder' 536 244 170 38;$report.Enabled=$false
$previous=UIButton $p 'Previous report' 364 244 162 38
$review=UIButton $p 'Review results' 716 244 180 38;$review.Enabled=$false
$filter=New-Object Windows.Forms.ComboBox;$filter.DropDownStyle='DropDownList';$filter.SetBounds(24,296,200,30);foreach($x in @('All results','Failed','Warnings','Successful','Duplicates','Skipped / excluded','Held for review','Already in library')){$null=$filter.Items.Add($x)};$filter.SelectedIndex=0;$p.Controls.Add($filter)
$null=UILabel $p 'Search:' 241 300 62 25 10 $false $uiMuted
$search=UIText $p 307 296 392 30 'Search result songs'
$rowCount=UILabel $p '0 results' 710 299 186 25 10 $false $uiMuted
$grid=New-Object Windows.Forms.ListView;UIStyleList $grid;$grid.SetBounds(24,337,872,205);$null=$grid.Columns.Add('Status',118);$null=$grid.Columns.Add('Song',290);$null=$grid.Columns.Add('Details',445);$p.Controls.Add($grid)
$detail=UIText $p 24 553 872 84 'Selected song details';$detail.Multiline=$true;$detail.Height=84;$detail.ReadOnly=$true;$detail.ScrollBars='Vertical'
$openSong=UIButton $p 'Open selected output' 24 648 205 38;$openSong.Enabled=$false
$copyDetails=UIButton $p 'Copy details' 243 648 140 38;$copyDetails.Enabled=$false
$p.AutoScrollMinSize=New-Object Drawing.Size(920,700)
# hidden compatibility options; advanced conversion dialog below exposes workers and plan
$workers=New-Object Windows.Forms.NumericUpDown;$workers.Minimum=0;$workers.Maximum=4;$workers.Value=0
$script:orgGroup='artist';$script:orgDrums='keep';$script:backupFolder='';$script:orgEdits=@{};$script:planFile='';$script:replaceIncomplete=$false;$script:setupDone=$false;$script:dark=$false
$script:proc=$null;$script:statusFile=$null;$script:stopFile=$null;$script:reportDir=$null;$script:requestDir=$null;$script:lastSeen=@{};$script:rows=New-Object 'System.Collections.Generic.List[object]';$script:logOffset=0L
# Native library pages and handlers
. (Join-Path $root 'NativeLibrary.ps1')
. (Join-Path $root 'NativeAnalytics.ps1')
# AUTOMATION
$p=$pages['Automation'];UIHeader $p 'Automatic imports' 'Watch download folders and import new songs in the background.'
$autoCard=UIPanel $p 24 102 872 144
$autoState=UILabel $autoCard 'Monitor stopped' 16 12 620 36 18 $true
$autoPath=UILabel $autoCard 'No watch folders configured.' 16 54 620 75 10 $false $uiMuted
$autoSettings=UIButton $autoCard 'Set up / settings' 654 22 200 42 $true
$autoPause=UIButton $autoCard 'Pause / resume' 654 77 200 38
$autoQueued=UIMetric $p 24 261 208 'Waiting / queued';$autoImported=UIMetric $p 245 261 208 'Imported';$autoRetry=UIMetric $p 466 261 208 'Retrying';$autoFailed=UIMetric $p 687 261 209 'Failed downloads'
$autoRetryBtn=UIButton $p 'Retry failed' 24 368 170 40
$autoExisting=UIButton $p 'Import existing downloads' 204 368 230 40
$autoStop=UIButton $p 'Stop & disable auto-start' 444 368 264 40
$autoLogs=UIButton $p 'Open logs' 726 368 170 40
$null=UILabel $p 'Recent activity' 24 430 872 28 15 $true
$autoGrid=New-Object Windows.Forms.ListView;UIStyleList $autoGrid;$autoGrid.SetBounds(24,467,872,205);$null=$autoGrid.Columns.Add('Status',110);$null=$autoGrid.Columns.Add('Download',275);$null=$autoGrid.Columns.Add('Details',475);$p.Controls.Add($autoGrid)
$autoDetail=UIText $p 24 684 872 90 'Selected download details';$autoDetail.Multiline=$true;$autoDetail.Height=90;$autoDetail.ReadOnly=$true;$autoDetail.ScrollBars='Vertical';$p.AutoScrollMinSize=New-Object Drawing.Size(920,790)
$upgradeNote=UILabel $p '' 24 782 872 60 10 $false $uiMuted
$p.AutoScrollMinSize=New-Object Drawing.Size(920,853)
# LIBRARY HEALTH
$p=$pages['Library health'];UIHeader $p 'Library health' 'Review detected issues, instrument coverage, and alternate song versions.'
$healthTotal=UIMetric $p 24 102 208 'Songs checked';$healthGood=UIMetric $p 245 102 208 'Healthy';$healthWarn=UIMetric $p 466 102 208 'Warnings';$healthBad=UIMetric $p 687 102 209 'Corrupt'
$healthCard=UIPanel $p 24 214 872 126
$healthStatus=UILabel $healthCard 'No health scan available.' 16 12 832 32 15 $true
$healthDetail=UILabel $healthCard 'Set up the monitor to check your selected YARG library.' 16 52 832 66 10 $false $uiMuted
$healthNow=UIButton $p 'Run health check' 24 358 200 42 $true
$healthDash=UIButton $p 'Open analytics' 234 358 210 42
$healthReview=UIButton $p 'Detailed song review' 454 358 210 42
$healthCsv=UIButton $p 'Duplicate comparison' 674 358 222 42
$null=UILabel $p 'Refresh YARG' 24 425 872 33 16 $true
$refreshText=UILabel $p 'Refresh on next launch is optional; an active game will not be interrupted.' 24 465 872 50 10 $false $uiMuted
$refreshBtn=UIButton $p 'Request refresh on next launch' 24 524 290 42
# NOTIFICATIONS
$p=$pages['Notifications'];UIHeader $p 'Notifications' 'Recent import successes, warnings, repairs and monitor updates.'
$noteFilter=New-Object Windows.Forms.ComboBox;$noteFilter.DropDownStyle='DropDownList';$noteFilter.SetBounds(24,105,225,32);foreach($v in @('All activity','Needs attention','Imports and repairs')){$null=$noteFilter.Items.Add($v)};$noteFilter.SelectedIndex=0;$p.Controls.Add($noteFilter)
$noteRefresh=UIButton $p 'Refresh activity' 260 105 170 34
$noteLogs=UIButton $p 'Open monitor logs' 440 105 180 34
$noteGrid=New-Object Windows.Forms.ListView;UIStyleList $noteGrid;$noteGrid.SetBounds(24,155,872,315);$null=$noteGrid.Columns.Add('Time',150);$null=$noteGrid.Columns.Add('Event',165);$null=$noteGrid.Columns.Add('Message',535);$p.Controls.Add($noteGrid)
$noteDetails=UIText $p 24 488 872 137 'Notification details';$noteDetails.Multiline=$true;$noteDetails.Height=137;$noteDetails.ReadOnly=$true;$noteDetails.ScrollBars='Vertical'
$noteCopy=UIButton $p 'Copy details' 24 637 150 35
$p.AutoScrollMinSize=New-Object Drawing.Size(920,695)
# MAINTENANCE
$p=$pages['Maintenance'];UIHeader $p 'Safe library maintenance' 'Repair using verified backups, archive explicit duplicate selections, or undo changes.'
$maintCard=UIPanel $p 24 101 872 196
$null=UILabel $maintCard 'Repair, archive and undo' 16 15 830 32 16 $true
$null=UILabel $maintCard 'Repairs require exact matching backup files. Duplicate archives retain the original version in a separate recovery vault. Changes are blocked while YARG is running.' 16 55 830 67 11 $false $uiMuted
$maintOpen=UIButton $maintCard 'Open maintenance and history' 16 136 306 42 $true
$maintDash=UIButton $maintCard 'Choose duplicate versions' 334 136 285 42
$null=UILabel $p 'Before making changes' 24 321 872 33 15 $true
$null=UILabel $p ('1. Run a library health check.\r\n2. Review corrupt songs or choose preferred duplicates.\r\n3. Close YARG, then apply verified repair or an archive plan.\r\n4. Use maintenance history to undo a completed operation.'.Replace('\r\n',"`r`n")) 24 365 872 128 11 $false $uiMuted
$maintHealth=UIButton $p 'Go to library health' 24 509 230 42
. (Join-Path $root 'CareCenter.ps1')
# HELP
$p=$pages['Help'];UIHeader $p 'Getting started' 'GH2YARG runs offline and never requires a first-launch download.'
$helpText=UILabel $p ('Convert GHWTDE: choose Import songs, select the Guitar Hero import type, choose your source and YARG song folder, then Start import.'+"`r`n`r`n"+'Existing YARG / Clone Hero / SNG: select the organize and validate import type. Use Scan only to inspect files without publishing output.'+"`r`n`r`n"+'Automatic imports: select Automation, configure a download folder and YARG library, and Save & start. Closing the main window does not stop the background monitor.'+"`r`n`r`n"+'Repairs and duplicates: start with Library health. Use Duplicate management to verify candidates, compare versions, archive approved alternatives, or undo a prior operation.'+"`r`n`r`n"+'Four- and five-lane drums: keep original by default. Drum conversion is available in native organizer advanced options and monitor settings.'+"`r`n`r`n"+'YARG refresh: the monitor can prepare a next-launch refresh. Live in-game rescan is not supported.') 24 104 872 430 12 $false $uiMuted
$readmeBtn=UIButton $p 'Open full guide' 24 550 190 42
$helpLogs=UIButton $p 'Open application logs' 224 550 230 42
$options.Add_Click({
    if($mode.SelectedIndex -eq 0){ShowConversionOptions;return}
    $d=New-Object Windows.Forms.Form;$d.Text='Organizer settings | GH2YARG';$d.Size=New-Object Drawing.Size(620,610);$d.BackColor=$uiBg;$d.StartPosition='CenterParent';$d.FormBorderStyle='FixedDialog';$d.MaximizeBox=$false;$d.MinimizeBox=$false;$d.Font=$form.Font
    function DL($text,$x,$y,$w){$l=New-Object Windows.Forms.Label;$l.Text=$text;$l.SetBounds($x,$y,$w,28);$d.Controls.Add($l)}
    function DT($x,$y,$w,$value){$t=New-Object Windows.Forms.TextBox;$t.Text=$value;$t.SetBounds($x,$y,$w,30);$d.Controls.Add($t);return $t}
    DL 'Folder layout' 20 22 135
    $g=New-Object Windows.Forms.ComboBox;$g.DropDownStyle='DropDownList';$g.SetBounds(160,20,405,30);$null=$g.Items.Add('Artist / Song');$null=$g.Items.Add('Artist / Album / Song');$null=$g.Items.Add('Flat song folders');$g.SelectedIndex=[Array]::IndexOf(@('artist','album','flat'),$script:orgGroup);$d.Controls.Add($g)
    DL 'Drum chart' 20 62 135
    $dr=New-Object Windows.Forms.ComboBox;$dr.DropDownStyle='DropDownList';$dr.SetBounds(160,60,405,30);$null=$dr.Items.Add('Keep original');$null=$dr.Items.Add('Four-lane standard (no pro markers)');$null=$dr.Items.Add('Five-lane Guitar Hero');$dr.SelectedIndex=[Array]::IndexOf(@('keep','four','five'),$script:orgDrums);$d.Controls.Add($dr)
    DL 'Repair backup' 20 102 135
    $backupBox=DT 160 100 325 $script:backupFolder
    $browse=New-Object Windows.Forms.Button;$browse.Text='Browse...';$browse.SetBounds(490,98,75,31);$d.Controls.Add($browse)
    $browse.Add_Click({$fd=New-Object Windows.Forms.FolderBrowserDialog;if($fd.ShowDialog() -eq 'OK'){$backupBox.Text=$fd.SelectedPath};$fd.Dispose()}.GetNewClosure())
    DL 'Leave fields blank to keep existing metadata. Nonblank fields apply to every song.' 20 148 565
    $boxes=@{};$y=187
    foreach($field in @('artist','album','genre','year','charter','icon')){
        DL ($field.Substring(0,1).ToUpper()+$field.Substring(1)) 20 $y 135
        $value='';if($script:orgEdits.ContainsKey($field)){$value=$script:orgEdits[$field]}
        $boxes[$field]=DT 160 ($y-2) 405 $value;$y+=42
    }
    DL 'Only copies are edited. Exact-hash repairs require an unmodified backup or duplicate.' 20 446 565
    $ok=New-Object Windows.Forms.Button;$ok.Text='Apply settings';$ok.DialogResult='OK';$ok.SetBounds(335,490,145,37);$d.Controls.Add($ok);$d.AcceptButton=$ok
    $cancel=New-Object Windows.Forms.Button;$cancel.Text='Cancel';$cancel.DialogResult='Cancel';$cancel.SetBounds(490,490,75,37);$d.Controls.Add($cancel);$d.CancelButton=$cancel
    if($d.ShowDialog($form) -eq 'OK'){
        $script:orgGroup=@('artist','album','flat')[$g.SelectedIndex];$script:orgDrums=@('keep','four','five')[$dr.SelectedIndex];$script:backupFolder=$backupBox.Text
        $script:orgEdits=@{};foreach($k in $boxes.Keys){if(![string]::IsNullOrWhiteSpace($boxes[$k].Text)){$script:orgEdits[$k]=$boxes[$k].Text.Trim()}}
        $planLabel.Text='Organizer: '+$script:orgGroup+' grouping | drums: '+$script:orgDrums+' | '+$script:orgEdits.Count+' metadata overrides'
    }
    $d.Dispose()
})
function ShowConversionOptions {
 $d=New-Object Windows.Forms.Form;$d.Text='Conversion options';$d.Size=New-Object Drawing.Size(590,382);$d.StartPosition='CenterParent';$d.FormBorderStyle='FixedDialog';$d.BackColor=$uiBg;$d.Font=$form.Font;$d.MaximizeBox=$false;$d.MinimizeBox=$false
 $null=UILabel $d 'Workers (0 = automatic)' 20 20 190 30 11 $true
 $n=New-Object Windows.Forms.NumericUpDown;$n.Minimum=0;$n.Maximum=4;$n.Value=$workers.Value;$n.SetBounds(230,20,75,30);$d.Controls.Add($n)
 $null=UILabel $d '2 is recommended for normal use.' 20 57 520 28 10 $false $uiMuted
 $null=UILabel $d 'Optional preferred-version plan' 20 100 530 28 11 $true
 $plan=UIText $d 20 132 342 30 'Preferred-version plan';$plan.Text=$script:planFile
 $pick=UIButton $d 'Browse...' 371 130 90 32;$clear=UIButton $d 'Clear' 470 130 80 32
 $pick.Add_Click({$od=New-Object Windows.Forms.OpenFileDialog;$od.Filter='Conversion plan (*.json)|*.json';if($od.ShowDialog() -eq 'OK'){$plan.Text=$od.FileName};$od.Dispose()}.GetNewClosure())
 $clear.Add_Click({$plan.Text=''}.GetNewClosure())
 $replace=New-Object Windows.Forms.CheckBox;$replace.Text='Replace incomplete versions (verified improvements only)';$replace.SetBounds(20,180,540,30);$replace.Checked=$script:replaceIncomplete;$d.Controls.Add($replace)
 $null=UILabel $d 'Original songs are backed up for undo; requires YARG closed. Different drum layouts are never replaced automatically.' 20 215 530 48 10 $false $uiMuted
 $ok=UIButton $d 'Apply settings' 360 272 190 38 $true;$ok.DialogResult='OK';$d.AcceptButton=$ok
 if($d.ShowDialog($form) -eq 'OK'){$workers.Value=$n.Value;$script:planFile=$plan.Text.Trim();$script:replaceIncomplete=$replace.Checked;UpdateImportMode}
 $d.Dispose()
}
function UpdateImportMode {
 if($mode.SelectedIndex -eq 1){$planLabel.Text='Layout: '+$script:orgGroup+' | Drums: '+$script:orgDrums+' | Metadata overrides: '+$script:orgEdits.Count}
 elseif($script:planFile){$planLabel.Text='Preferred-version plan: '+[IO.Path]::GetFileName($script:planFile)+' | Workers: '+$workers.Value}
 else{$planLabel.Text='Exclude existing artist/title; hold incomplete instruments | Workers: '+$workers.Value}
 $start.Text=if($scan.Checked){'Start scan'}else{'Start import'}
}
function SavePreferences {
 try {
  $data=@{source=$source.Text;output=$output.Text;mode=$mode.SelectedIndex;workers=[int]$workers.Value;scan_only=[bool]$scan.Checked;group=$script:orgGroup;drums=$script:orgDrums;backup=$script:backupFolder;edits=$script:orgEdits;plan=$script:planFile;replace_incomplete=$script:replaceIncomplete;setup_done=$script:setupDone;dark=$script:dark;native_library=$script:nlOverride}
  $temp=$prefPath+'.'+[Guid]::NewGuid().ToString('N')+'.tmp';$data|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $temp -Encoding UTF8
  if(Test-Path -LiteralPath $prefPath){[IO.File]::Replace($temp,$prefPath,$null)}else{[IO.File]::Move($temp,$prefPath)}
 }catch{}
}
function LoadPreferences {
 $c=ReadJsonUI $prefPath;$mc=ReadJsonUI $configPath
 if($c){$script:setupDone=[bool]$c.setup_done;$script:dark=[bool]$c.dark;$script:nlOverride=[string]$c.native_library;$source.Text=[string]$c.source;$output.Text=[string]$c.output;$mode.SelectedIndex=[Math]::Max(0,[Math]::Min(1,[int]$c.mode));if($null -ne $c.workers){$workers.Value=[Math]::Max(0,[Math]::Min(4,[int]$c.workers))};$scan.Checked=[bool]$c.scan_only
  if($c.group -in @('artist','album','flat')){$script:orgGroup=$c.group};if($c.drums -in @('keep','four','five')){$script:orgDrums=$c.drums};$script:backupFolder=[string]$c.backup;$script:planFile=[string]$c.plan;$script:replaceIncomplete=[bool]$c.replace_incomplete
  if($c.edits){foreach($x in $c.edits.PSObject.Properties){$script:orgEdits[$x.Name]=[string]$x.Value}}
 }
 if(!$output.Text -and $mc.output){$output.Text=[string]$mc.output};if($mc.output -or ($c -and $c.output -and $null -eq $c.setup_done)){$script:setupDone=$true}
 if(!$source.Text){$downloads=Join-Path $env:USERPROFILE 'Downloads';if(Test-Path -LiteralPath $downloads){$source.Text=$downloads}}
 UpdateImportMode
 try{if($output.Text){$ref=ReadJsonUI (Join-Path $output.Text.Trim() '_GH2YARG\latest_report.json');if($ref.report){$old=ReadJsonUI $ref.report;if($old -and !$old.scan_only -and !$old.operation -and $old.version -ne '2.9' -and ([int]$old.counts.failed+[int]$old.counts.held) -gt 0){$retryImport.Text='Retry after update'}}}}catch{}
}
function SourceValid($p){return ([IO.Directory]::Exists($p) -or ([IO.File]::Exists($p) -and [IO.Path]::GetExtension($p).ToLowerInvariant() -in @('.zip','.rar','.7z','.sng')))}
$source.AllowDrop=$true
$source.Add_DragEnter({param($s,$e) if($e.Data.GetDataPresent([Windows.Forms.DataFormats]::FileDrop)){$e.Effect=[Windows.Forms.DragDropEffects]::Copy}})
$source.Add_DragDrop({param($s,$e) $paths=@($e.Data.GetData([Windows.Forms.DataFormats]::FileDrop));if($paths.Count -eq 1 -and (SourceValid $paths[0])){$source.Text=$paths[0];if([IO.Path]::GetExtension($source.Text).ToLowerInvariant() -eq '.sng'){$mode.SelectedIndex=1}}else{InfoUI 'Drop one supported archive or one folder. For multiple songs, select their containing folder.'}})
$sourceFolder.Add_Click({PickFolderUI $source});$outputFolder.Add_Click({PickFolderUI $output;SavePreferences})
$sourceZip.Add_Click({$d=New-Object Windows.Forms.OpenFileDialog;$d.Filter='Song archives (*.zip;*.rar;*.7z;*.sng)|*.zip;*.rar;*.7z;*.sng';if($d.ShowDialog() -eq 'OK'){$source.Text=$d.FileName;if([IO.Path]::GetExtension($source.Text).ToLowerInvariant() -eq '.sng'){$mode.SelectedIndex=1}};$d.Dispose()})
$mode.Add_SelectedIndexChanged({UpdateImportMode});$scan.Add_CheckedChanged({UpdateImportMode})
# Guided setup does not modify YARG settings. Paths require explicit confirmation.
function ShowSetup {
 $w=New-Object Windows.Forms.Form;$w.Text='GH2YARG | Guided setup';$w.Size=New-Object Drawing.Size(755,510);$w.StartPosition='CenterParent';$w.BackColor=$uiBg;$w.Font=$form.Font;$w.FormBorderStyle='FixedDialog';$w.MaximizeBox=$false
 $null=UILabel $w 'Set up your song library' 22 17 690 40 21 $true
 $null=UILabel $w '1. Choose where you download or store Guitar Hero songs.' 22 75 690 25 11 $true
 $in=UIText $w 22 106 550 30 'Download folder';$in.Text=$source.Text;$pickIn=UIButton $w 'Browse...' 583 104 130 34
 $null=UILabel $w '2. Choose your existing YARG song folder, or create a new library.' 22 155 690 30 11 $true
 $out=UIText $w 22 190 550 30 'YARG song folder';$out.Text=ActualLibrary;$pickOut=UIButton $w 'Browse...' 583 188 130 34
 if(!$out.Text){try{$candidates=@((& $python (Join-Path $root 'catalog.py') --discover)|ConvertFrom-Json);if($candidates.Count -gt 0){$out.Text=[string]$candidates[0]}}catch{}}
 $null=UILabel $w 'Confirm the output is a song folder, not the YARG installation. You can select it in YARG afterward.' 22 231 680 42 10 $false $uiMuted
 if(!$out.Text){$out.Text=Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'GH2YARG Songs'}
 $monitorCheck=New-Object Windows.Forms.CheckBox;$monitorCheck.Text='Set up automatic background imports (optional)';$monitorCheck.SetBounds(22,277,650,30);$monitorCheck.Checked=$false;$w.Controls.Add($monitorCheck)
 $updates=New-Object Windows.Forms.CheckBox;$updates.Text='Automatically check trusted GH2YARG GitHub releases';$updates.SetBounds(22,315,680,30);$u=ReadJsonUI (Join-Path $homeDir 'update-settings.json');$updates.Checked=if($u){[bool]($u.enabled -and $u.channel -eq 'github')}else{$true};$w.Controls.Add($updates)
 $done=UIButton $w 'Save and continue' 22 379 230 42 $true;$cancel=UIButton $w 'Skip for now' 265 379 150 42
 $pickIn.Add_Click({PickFolderUI $in});$pickOut.Add_Click({PickFolderUI $out})
 $done.Add_Click({if(!(SourceValid $in.Text.Trim()) -or [string]::IsNullOrWhiteSpace($out.Text)){InfoUI 'Choose a valid source and a destination.';return};try{$a=[IO.Path]::GetFullPath($in.Text.Trim());$b=[IO.Path]::GetFullPath($out.Text.Trim());if($a.TrimEnd('\') -eq $b.TrimEnd('\') -or $a.StartsWith($b.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase) -or $b.StartsWith($a.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Choose a separate output folder outside your source.'}}catch{InfoUI $_.Exception.Message;return};$source.Text=$in.Text;$output.Text=$out.Text;$script:setupDone=$true;SavePreferences;if($updates.Checked){@{enabled=$true;channel='github'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $homeDir 'update-settings.json') -Encoding UTF8};$w.DialogResult='OK';$w.Close()})
 $cancel.Add_Click({$script:setupDone=$true;SavePreferences;$w.Close()})
 SetUITheme $w $script:dark;$r=$w.ShowDialog($form);$automate=$monitorCheck.Checked;$w.Dispose();if($r -eq 'OK'){if($automate){ShowPage 'Automation';OpenMonitorUI}else{ShowPage 'Import songs'}}
}
$homeSetup.Add_Click({ShowSetup});$homeBrowse.Add_Click({ShowPage 'Song browser'})
function RefreshNotes {
 $noteGrid.BeginUpdate();try{$noteGrid.Items.Clear();$entries=@();$log=Join-Path $monitorDir 'events.jsonl';if(Test-Path -LiteralPath $log){$entries=@(Get-Content -LiteralPath $log -Tail 120 -Encoding UTF8 | ForEach-Object{try{$_|ConvertFrom-Json}catch{}})}
 $nativeLog=Join-Path $script:nlHome 'actions.jsonl';if(Test-Path -LiteralPath $nativeLog){$entries+=@(Get-Content -LiteralPath $nativeLog -Tail 80 -Encoding UTF8|ForEach-Object{try{$_|ConvertFrom-Json}catch{}})}
 $u=ReadJsonUI (Join-Path $monitorDir 'upgrade.json');if($u){$entries+=@([pscustomobject]@{event='monitor update';state=$u.state;message=$u.message})}
 foreach($r in @($script:rows|Select-Object -Last 40)){$entries+=@([pscustomobject]@{event='manual import';state=$r.status;message=([string]$r.song+' | '+[string]$r.reason);record=$r})}
 for($i=$entries.Count-1;$i -ge 0;$i--){$r=$entries[$i];if(!$r){continue};$bad=$r.state -in @('failed','retry','warning','held','error','rolled-back','deferred-timeout') -or $r.event -match 'error|fatal';$success=$r.state -in @('imported','converted','organized','repaired','committed','archived','undone') -or $r.event -eq 'automatic_repair';if($noteFilter.SelectedIndex -eq 1 -and !$bad){continue};if($noteFilter.SelectedIndex -eq 2 -and !$success){continue};$t='';if($r.time){try{$t=[DateTimeOffset]::FromUnixTimeSeconds([long]$r.time).LocalDateTime.ToString('g')}catch{}};$line=New-Object Windows.Forms.ListViewItem([string]$t);$null=$line.SubItems.Add(([string]$r.event+' '+[string]$r.state).Trim());$null=$line.SubItems.Add(([string]$r.message+' '+[string]$r.path).Trim());$line.Tag=$r;if($bad){$line.ForeColor=$uiBad}elseif($success){$line.ForeColor=$uiGood};$null=$noteGrid.Items.Add($line)}
 }finally{$noteGrid.EndUpdate()}
}
$noteRefresh.Add_Click({RefreshNotes});$noteFilter.Add_SelectedIndexChanged({RefreshNotes});$noteLogs.Add_Click({OpenFolderUI $monitorDir});$noteGrid.Add_SelectedIndexChanged({if($noteGrid.SelectedItems.Count){$noteDetails.Text=$noteGrid.SelectedItems[0].Tag|ConvertTo-Json -Depth 7}else{$noteDetails.Text=''}});$noteCopy.Add_Click({if($noteDetails.Text){[Windows.Forms.Clipboard]::SetText($noteDetails.Text)}})
$homeTheme.Add_Click({$script:dark=!$script:dark;SetUITheme $form $script:dark;SavePreferences;ShowPage $script:currentPage})
$homeImport.Add_Click({ShowPage 'Import songs'});$goResults.Add_Click({ShowPage 'Import results'});$backImport.Add_Click({ShowPage 'Import songs'});$maintHealth.Add_Click({ShowPage 'Library health'})
function ActualLibrary {
 $c=ReadJsonUI $configPath
 if($c.output){return [string]$c.output}
 return $output.Text.Trim()
}
function MonitorIsRunning($s){
 if(!$s -or $s.phase -in @('stopped','fatal')){return $false}
 try{$procM=Get-Process -Id ([int]$s.pid) -ErrorAction Stop;return ($procM.Path -like '*\GH2YARG\MonitorApp-v*\runtime\pythonw.exe')}catch{return $false}
}
function OpenMonitorUI {
 SavePreferences
 & (Join-Path $root 'Monitor.ps1') -SuggestedOutput $output.Text
 $c=ReadJsonUI $configPath;if(!$output.Text -and $c.output){$output.Text=[string]$c.output}
 UpdateOverview
}
function SendMonitorFlag($name,$requiresRunning=$true){
 $s=ReadJsonCachedUI (Join-Path $monitorDir 'status.json')
 if($requiresRunning -and !(MonitorIsRunning $s)){if(ConfirmUI 'The background monitor is stopped. Open its settings to start it?') {OpenMonitorUI};return}
 [IO.Directory]::CreateDirectory($monitorDir)|Out-Null;[IO.File]::WriteAllText((Join-Path $monitorDir $name),'1')
}
$homeOpen.Add_Click({OpenFolderUI (ActualLibrary)});$homeConfigure.Add_Click({OpenMonitorUI});$autoSettings.Add_Click({OpenMonitorUI})
$homeCheck.Add_Click({ShowPage 'Library health';SendMonitorFlag 'health.request'})
$homeReview.Add_Click({ShowPage 'Duplicate management'})
$autoPause.Add_Click({$path=Join-Path $monitorDir 'pause.request';if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path -Force}else{SendMonitorFlag 'pause.request'}})
$autoStop.Add_Click({
 if(ConfirmUI 'Stop monitoring after the current song finishes and disable monitoring at Windows sign-in?'){
  try{
   $startup=[Environment]::GetFolderPath('Startup')
   if($startup){$link=Join-Path $startup 'GH2YARG Monitor.lnk';if(Test-Path -LiteralPath $link){Remove-Item -LiteralPath $link -Force}}
   if(MonitorIsRunning (ReadJsonCachedUI (Join-Path $monitorDir 'status.json'))){SendMonitorFlag 'stop.request' $false}
   UpdateOverview
  }catch{InfoUI ('Unable to disable monitor startup: '+$_.Exception.Message)}
 }
})
$autoRetryBtn.Add_Click({SendMonitorFlag 'retry.request'})
$autoExisting.Add_Click({if(ConfirmUI 'Queue existing downloads that were ignored on first scan?'){SendMonitorFlag 'include.request'}})
$autoLogs.Add_Click({OpenFolderUI $monitorDir})
$healthNow.Add_Click({SendMonitorFlag 'health.request'})
$healthDash.Add_Click({ShowPage 'Analytics'})
$healthReview.Add_Click({ShowPage 'Song browser'})
$healthCsv.Add_Click({ShowPage 'Duplicate management'})
$refreshBtn.Add_Click({SendMonitorFlag 'refresh.request'})
$maintOpen.Add_Click({if(!(Test-Path -LiteralPath $configPath)){InfoUI 'Set up the monitor with your YARG library first.';ShowPage 'Automation';return};& (Join-Path $root 'Maintenance.ps1')})
$maintDash.Add_Click({ShowPage 'Duplicate management'})
$readmeBtn.Add_Click({OpenFileUI (Join-Path $root 'README.txt') 'The bundled guide is missing.'})
$helpLogs.Add_Click({OpenFolderUI $homeDir})
$script:autoStamp=''
function UpdateOverview {
 $s=ReadJsonCachedUI (Join-Path $monitorDir 'status.json');$cfg=ReadJsonUI $configPath;$lib=ActualLibrary
 $h=ReadJsonCachedUI (Join-Path $monitorDir 'health\summary.json')
 if($h -and $h.output -ne $lib){$h=$null}
 $u=ReadJsonUI (Join-Path $monitorDir 'upgrade.json');$upgradeNote.Text=if($u){[string]$u.message}else{''};$homePath.Text=if($lib){$lib}else{'No library selected'}
 $homeOpen.Enabled=[bool]($lib -and (Test-Path -LiteralPath $lib -PathType Container))
 $running=MonitorIsRunning $s
 $phase=if($running){[string]$s.phase}elseif($s.phase -eq 'fatal'){'error'}else{'stopped'}
 $homeMonitor.Text='Background monitor: '+$phase;$autoState.Text='Monitor: '+$phase
 $homeMonitor.ForeColor=if($running){$uiGood}elseif($phase -eq 'error'){$uiBad}else{if($script:dark){[Drawing.Color]::FromArgb(232,239,246)}else{$uiInk}}
 $homeMonitorText.Text=if($running){'Automatic imports are active. Closing this window is safe.'}elseif($s.message){[string]$s.message}else{'Automatic imports are off unless you start monitoring.'}
 $autoPath.Text=if($cfg.watch_folders){'Watching: '+($cfg.watch_folders -join '; ')+"`r`n"+'Output: '+$cfg.output}else{'No watch folders configured.'}
 $c=$s.counts;$hc=$h.counts
 $homeImported.Text=if($s){[string][int]$c.imported}else{'-'}
 $homeHealthy.Text=if($h){[string][int]$hc.healthy}else{'-'}
 $homeIssues.Text=if($h){[string]([int]$hc.failed+[int]$hc.warning)}else{'-'}
 $homeDups.Text=if($h){[string][int]$h.duplicate_groups}else{'-'}
 $autoQueued.Text=[string]([int]$c.waiting+[int]$c.queued);$autoImported.Text=[string][int]$c.imported;$autoRetry.Text=[string][int]$c.retry;$autoFailed.Text=[string][int]$c.failed
 foreach($button in @($autoPause,$autoRetryBtn,$autoExisting)){$button.Enabled=$running}
 $startup=[Environment]::GetFolderPath('Startup');$startupEnabled=$false;if($startup){$startupEnabled=Test-Path -LiteralPath (Join-Path $startup 'GH2YARG Monitor.lnk')};$autoStop.Enabled=($running -or $startupEnabled)
 $autoPath.Text += ("`r`n"+'Start at Windows sign-in: '+$(if($startupEnabled){'On'}else{'Off'}))
 $autoPause.Text=if(Test-Path -LiteralPath (Join-Path $monitorDir 'pause.request')){'Resume imports'}else{'Pause imports'}
 $healthTotal.Text=if($h){[string]([int]$hc.healthy+[int]$hc.warning+[int]$hc.failed)}else{'-'}
 $healthGood.Text=if($h){[string][int]$hc.healthy}else{'-'};$healthWarn.Text=if($h){[string][int]$hc.warning}else{'-'};$healthBad.Text=if($h){[string][int]$hc.failed}else{'-'}
 $healthStatus.Text=if($h){'Library check: '+[int]$h.pending+' songs pending'}else{'No health scan available.'}
 $healthDetail.Text=if($h){'Library: '+$lib+"`r`n"+[int]$h.duplicate_groups+' duplicate groups detected.'}else{'Set up the monitor to check your selected YARG library.'}
 $refreshText.Text=if($s.refresh.message){[string]$s.refresh.message}else{'Refresh on next launch is optional; an active game will not be interrupted.'}
 $available=$h -and (Test-Path -LiteralPath (Join-Path $monitorDir 'health\dashboard.html'))
 $healthDash.Enabled=[bool]($lib -and (Test-Path -LiteralPath $lib -PathType Container));foreach($button in @($homeReview,$healthReview,$healthCsv,$maintDash)){$button.Enabled=[bool]($lib -and (Test-Path -LiteralPath $lib -PathType Container))}
 $maintOpen.Enabled=Test-Path -LiteralPath $configPath
 $upgrading=$false;if($u -and $u.state -in @('checking','waiting')){try{$up=Get-Process -Id ([int]$u.pid) -ErrorAction Stop;$upgrading=$up.Path -like '*\GH2YARG\MonitorApp-v29\runtime\pythonw.exe'}catch{}};if($upgrading){foreach($button in @($autoPause,$autoRetryBtn,$autoExisting,$autoStop)){$button.Enabled=$false};$autoState.Text='Monitor update in progress'}
 if($s -and [string]$s.updated -ne $script:autoStamp){
  $sel='';if($autoGrid.SelectedItems.Count){$sel=$autoGrid.SelectedItems[0].Tag.path}
  $autoGrid.BeginUpdate();$autoGrid.Items.Clear()
  foreach($r in @($s.recent)){if(!$r){continue};$row=New-Object Windows.Forms.ListViewItem([string]$r.state);$null=$row.SubItems.Add([IO.Path]::GetFileName([string]$r.path));$null=$row.SubItems.Add([string]$r.message);$row.Tag=$r
   if($r.state -eq 'failed'){$row.ForeColor=$uiBad}elseif($r.state -eq 'imported'){$row.ForeColor=$uiGood}
   $null=$autoGrid.Items.Add($row);if($r.path -eq $sel){$row.Selected=$true}
  };$autoGrid.EndUpdate();$script:autoStamp=[string]$s.updated
 }
}
$autoGrid.Add_SelectedIndexChanged({if($autoGrid.SelectedItems.Count){$r=$autoGrid.SelectedItems[0].Tag;$lines=@($r.path,$r.message);foreach($song in @($r.results)){if($song){$lines+=($song.song+' | '+$song.status+' | '+$song.reason)}};$autoDetail.Text=$lines -join "`r`n"}else{$autoDetail.Text=''}})
function SetBatchControls($running){
 foreach($ctrl in @($start,$source,$output,$sourceFolder,$sourceZip,$outputFolder,$mode,$scan,$options,$previous,$retryImport)){$ctrl.Enabled=!$running}
 $stop.Enabled=$running
}
function ResetResults {
 $grid.Items.Clear();$script:lastSeen=@{};$script:rows.Clear();$script:logOffset=0L;$script:reportDir=$null;$report.Enabled=$false;$review.Enabled=$false
 $bar.Style='Continuous';$bar.Value=0;$bar.Maximum=100;$filter.SelectedIndex=0;$search.Text='';$detail.Text='';$rowCount.Text='0 results';$counts.Text='';$active.Text=''
}
function FriendlyStatus($r){
 if($r.already_in_library){return 'Already in library'}
 switch([string]$r.status){'converted'{'Converted'} 'organized'{'Organized'} 'repaired'{'Repaired'} 'scanned'{'Scanned'} 'warning'{'Warning'} 'duplicate'{'Duplicate'} 'failed'{'Failed'} 'excluded'{'Excluded'} 'held'{'Held'} 'skipped'{'Skipped'} default{[string]$r.status}}
}
function RowMatches($r){
 $ok=switch($filter.SelectedIndex){1 {$r.status -eq 'failed'} 2 {($r.status -eq 'warning' -or [bool]$r.warnings)} 3 {$r.status -in @('converted','organized','repaired','scanned')} 4 {$r.status -eq 'duplicate'} 5 {$r.status -in @('skipped','excluded')} 6 {$r.status -eq 'held'} 7 {[bool]$r.already_in_library} default {$true}}
 if(!$ok){return $false}
 $word=$search.Text.Trim();return (!$word -or ([string]$r.song+' '+[string]$r.reason+' '+[string]$r.source).IndexOf($word,[StringComparison]::OrdinalIgnoreCase) -ge 0)
}
function RenderResults {
 $sel='';if($grid.SelectedItems.Count){$sel=[string]$grid.SelectedItems[0].Tag.index}
 $grid.BeginUpdate();$grid.Items.Clear();$matched=0;$visible=0
 # Keep newest 500 matching results for fast navigation on very large libraries.
 for($i=$script:rows.Count-1;$i -ge 0;$i--){
  $r=$script:rows[$i];if(!(RowMatches $r)){continue};$matched++;if($visible -ge 500){continue}
  $row=New-Object Windows.Forms.ListViewItem((FriendlyStatus $r));$null=$row.SubItems.Add([string]$r.song)
  $message=[string]$r.reason;if(!$message -and $r.warnings){$message=$r.warnings -join '; '};if(!$message){$message=[string]$r.output};if(!$message){$message=[string]$r.code+' '+[string]$r.stage}
  $null=$row.SubItems.Add($message);$row.Tag=$r
  if($r.status -eq 'failed'){$row.ForeColor=$uiBad}elseif($r.status -in @('converted','organized','repaired','scanned')){$row.ForeColor=$uiGood}elseif($r.status -in @('warning','held')){$row.ForeColor=[Drawing.Color]::DarkGoldenrod}
  $null=$grid.Items.Add($row);$visible++;if($sel -and $sel -eq [string]$r.index){$row.Selected=$true}
 }
 $grid.EndUpdate();$rowCount.Text=if($matched -gt $visible){"$visible of $matched (latest)"}else{"$matched results"}
}
# Read only complete UTF-8 JSONL lines. Leave the incomplete tail untouched
# until the worker flushes it, including multibyte filenames.
function AddRows {
 if(!$script:reportDir){return}
 $log=Join-Path $script:reportDir 'events.jsonl';if(!(Test-Path -LiteralPath $log)){return}
 $changed=$false
 try{
  $fs=[IO.File]::Open($log,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
  try{
   if($fs.Length -lt $script:logOffset){$script:logOffset=0L}
   while($fs.Length -gt $script:logOffset){
    $null=$fs.Seek($script:logOffset,[IO.SeekOrigin]::Begin);$size=[int][Math]::Min(16777216L,$fs.Length-$script:logOffset)
    $buf=New-Object byte[] $size;$read=$fs.Read($buf,0,$size);$last=$read-1
    while($last -ge 0 -and $buf[$last] -ne 10){$last--}
    if($last -lt 0){break}
    $text=[Text.Encoding]::UTF8.GetString($buf,0,$last+1);$script:logOffset+=($last+1)
    foreach($line in ($text -split "`n")){
     if([string]::IsNullOrWhiteSpace($line)){continue}
     try{$r=$line|ConvertFrom-Json;$key=[string]$r.index;if($script:lastSeen.ContainsKey($key)){continue};$script:lastSeen[$key]=$true;$script:rows.Add($r);$changed=$true}catch{}
    }
   }
  }finally{$fs.Dispose()}
 }catch{}
 if($changed){RenderResults}
}
$filter.Add_SelectedIndexChanged({RenderResults});$search.Add_TextChanged({RenderResults})
$grid.Add_SelectedIndexChanged({
 $openSong.Enabled=$false;$copyDetails.Enabled=$false
 if(!$grid.SelectedItems.Count){$detail.Text='';return}
 $r=$grid.SelectedItems[0].Tag;$lines=@(([string]$r.song+' | '+(FriendlyStatus $r)),[string]$r.source);if($r.existing_comparison){$lines+=('Existing drum layout: '+$r.existing_comparison.existing_drum_layout);$lines+=('Existing coverage: '+$r.existing_comparison.existing_coverage+' / 13');if($null -ne $r.existing_comparison.incoming_coverage){$lines+=('Incoming chart coverage: '+$r.existing_comparison.incoming_coverage+' / 13')};if($r.existing_comparison.drum_difference){$lines+='Different drum layout; existing version preserved.'}}
 if($r.reason){$lines+=[string]$r.reason}
 if($r.code){$lines+='Error code: '+$r.code}
 if($r.warnings){$lines+=@($r.warnings)}
 if($r.repairs){$lines+=@($r.repairs)}
 if($r.recovery){
  if($r.recovery.checksum){$lines+='DLC checksum: '+$r.recovery.checksum}
  if($r.recovery.metadata){$lines+='Metadata: '+$r.recovery.metadata}
  if($r.recovery.missing){$lines+='Unresolved package files: '+($r.recovery.missing -join ', ')}
  foreach($repair in @($r.recovery.repairs)){if($repair){$lines+=[string]$repair}}
  if($r.recovery.rejected_donors){$lines+='Rejected donor candidates: '+$r.recovery.rejected_donors.Count+' (see report JSON for reasons)'}
 }
 if($r.held_path){$lines+='Review archive: '+$r.held_path}
 if($r.missing_instruments){$lines+='Missing instruments: '+($r.missing_instruments -join ', ')}
 if($r.output){$lines+='Output: '+$r.output;$openSong.Enabled=Test-Path -LiteralPath $r.output -PathType Container}
 if($r.action){$lines+=[string]$r.action}
 $detail.Text=$lines -join "`r`n";$copyDetails.Enabled=$true
})
$openSong.Add_Click({if($grid.SelectedItems.Count){OpenFolderUI $grid.SelectedItems[0].Tag.output}})
$copyDetails.Add_Click({if($detail.Text){[Windows.Forms.Clipboard]::SetText($detail.Text)}})
$report.Add_Click({OpenFolderUI $script:reportDir});$review.Add_Click({if($script:reportDir){ShowImportReview (Join-Path $script:reportDir 'report.json')}})
$previous.Add_Click({
 if([string]::IsNullOrWhiteSpace($output.Text)){InfoUI 'Choose your previous output folder in Import songs first.';return}
 $latest=ReadJsonUI (Join-Path $output.Text.Trim() '_GH2YARG\latest_report.json')
 if($latest -and $latest.report){ShowImportReview $latest.report}else{InfoUI 'No previous import report was found in that output folder.'}
})
$retryImport.Add_Click({
 if($mode.SelectedIndex -ne 0 -or $scan.Checked -or $script:planFile){InfoUI 'Retry is available in GH import mode, without scan-only or a preferred-version plan.';return}
 $latest=ReadJsonUI (Join-Path $output.Text.Trim() '_GH2YARG\latest_report.json')
 if(!$latest -or !$latest.report){InfoUI 'No previous import report was found in that output folder.';return}
 if(!(ConfirmUI 'Retry only failed or held songs from the previous import? Successful songs and original files are preserved.')){return}
 $script:retryReport=$latest.report
 try{$start.PerformClick()}finally{$script:retryReport=$null}
})
$start.Add_Click({
 try{
  if($script:proc -and !$script:proc.HasExited){ShowPage 'Import results';return}
  if(!(SourceValid $source.Text.Trim())){throw 'Select an existing song folder or supported archive.'}
  if([string]::IsNullOrWhiteSpace($output.Text)){throw 'Choose a separate YARG output directory.'}
  $srcFull=[IO.Path]::GetFullPath($source.Text.Trim()).TrimEnd([char[]]@('\','/'));$dstFull=[IO.Path]::GetFullPath($output.Text.Trim()).TrimEnd([char[]]@('\','/'))
  if($srcFull.Equals($dstFull,[StringComparison]::OrdinalIgnoreCase) -or $srcFull.StartsWith($dstFull+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Choose a separate output directory, not the same folder or a parent of your source.'}
  if($mode.SelectedIndex -eq 0 -and $script:planFile -and !(Test-Path -LiteralPath $script:planFile -PathType Leaf)){throw 'The preferred-version plan no longer exists. Clear or reselect it in Advanced options.'}
  if(!$scan.Checked -and !(Test-Path -LiteralPath $output.Text.Trim())){if(!(ConfirmUI ('Create this output folder?'+ "`r`n"+$dstFull))){return}}
  SavePreferences
  $script:requestDir=Join-Path ([IO.Path]::GetTempPath()) ('GH2YARG-'+[Guid]::NewGuid());[IO.Directory]::CreateDirectory($script:requestDir)|Out-Null
  $script:statusFile=Join-Path $script:requestDir 'status.json';$script:stopFile=Join-Path $script:requestDir 'stop.request';$req=Join-Path $script:requestDir 'request.json'
  @{source=$source.Text.Trim();output=$output.Text.Trim();workers=[int]$workers.Value;status_path=$script:statusFile;stop_path=$script:stopFile;scan_only=[bool]$scan.Checked;plan_path=$script:planFile;retry_report=$script:retryReport;replace_incomplete=$script:replaceIncomplete;group=$script:orgGroup;drums=$script:orgDrums;edits=$script:orgEdits;backup=$script:backupFolder}|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $req -Encoding UTF8
  ResetResults
  $engine=if($mode.SelectedIndex -eq 1){'organizer.py'}else{'batch_engine.py'}
  $psi=New-Object Diagnostics.ProcessStartInfo;$psi.FileName=$python;$psi.Arguments='"'+(Join-Path $root $engine)+'" --request "'+$req+'"';$psi.WorkingDirectory=$root;$psi.UseShellExecute=$false;$psi.CreateNoWindow=$true
  $script:proc=[Diagnostics.Process]::Start($psi);SetBatchControls $true
  $script:scanStart=[DateTime]::UtcNow;$bar.Style='Marquee';$bar.MarqueeAnimationSpeed=25;$state.Text='Preparing discovery...';$state.ForeColor=if($script:dark){[Drawing.Color]::FromArgb(232,239,246)}else{$uiInk};ShowPage 'Import results'
 }catch{InfoUI $_.Exception.Message 'Unable to start'}
})
$stop.Add_Click({if($script:stopFile){[IO.File]::WriteAllText($script:stopFile,'stop');$stop.Enabled=$false;$state.Text='Stopping after active songs finish...'}})
function UpdateBatch {
 if(!$script:proc){return}
 $s=ReadJsonUI $script:statusFile
 if($s){
  if($s.report){$script:reportDir=$s.report;$report.Enabled=$true}
  if($s.phase -eq 'fatal'){$bar.Style='Continuous';$state.Text='Unable to continue: '+$s.message;$state.ForeColor=$uiBad}
  elseif($s.phase -eq 'waiting_lock'){$bar.Style='Marquee';$bar.MarqueeAnimationSpeed=25;$state.Text=('Waiting for the library | {0}s' -f [int]$s.elapsed);$state.ForeColor=[Drawing.Color]::DarkGoldenrod;$active.Text='Another operation is using this library. Import will resume automatically; Stop safely cancels the wait.'}
  elseif($s.phase -eq 'scanning'){
   $bar.Style='Marquee';$bar.MarqueeAnimationSpeed=25
   $elapsed=if($script:scanStart){[int]([DateTime]::UtcNow-$script:scanStart).TotalSeconds}else{[int]$s.elapsed}
   $stage=if($s.scan.stage){[string]$s.scan.stage}else{'Searching folders and archives'}
   $state.Text=('{0} | {1}s elapsed' -f $stage,$elapsed);$state.ForeColor=if($script:dark){[Drawing.Color]::FromArgb(232,239,246)}else{$uiInk}
   $counts.Text=('Folders {0:N0}   Files / entries {1:N0}   Archives {2:N0}   Candidates {3:N0}' -f [int]$s.scan.folders,[int]$s.scan.files,[int]$s.scan.archives,[int]$s.scan.candidates)
   $active.Text=if($s.scan.current){'Inspecting: '+[string]$s.scan.current}else{'Discovering songs before conversion starts.'}
  }
  else{
   $bar.Style='Continuous'
   if($s.phase -in @('scanning','running')){$state.ForeColor=if($script:dark){[Drawing.Color]::FromArgb(232,239,246)}else{$uiInk}}
   $total=[Math]::Max(1,[int]$s.total);$bar.Maximum=$total;$bar.Value=[Math]::Min($total,[int]$s.done)
   $eta=if($null -ne $s.eta){' | Est. '+[int]$s.eta+' seconds remaining'}else{''}
   $state.Text=([string]$s.phase+' | '+[int]$s.done+' of '+[int]$s.total+' songs'+$eta)
   $c=$s.counts;$ok=[int]$c.converted+[int]$c.organized+[int]$c.repaired+[int]$c.scanned
   $counts.Text=('Successful {0}    Warnings {1}    Duplicates {2}    Failed {3}    Skipped / excluded {4}    Held {5}' -f $ok,[int]$c.warning,[int]$c.duplicate,[int]$c.failed,([int]$c.skipped+[int]$c.excluded),[int]$c.held)
   $active.Text=($s.active.PSObject.Properties|ForEach-Object{$_.Value.song+' - '+$_.Value.stage}) -join '; '
   if($s.phase -eq 'finalizing'){
    $bar.Style='Marquee';$bar.MarqueeAnimationSpeed=25;$stop.Enabled=$false
    $state.Text=('Finalizing | {0:N0} of {1:N0} songs processed' -f [int]$s.done,[int]$s.total)
    $state.ForeColor=if($script:dark){[Drawing.Color]::FromArgb(232,239,246)}else{$uiInk}
    $step=if($s.final.stage){[string]$s.final.stage}else{'Saving reports'}
    if($s.final.total){$step+=' ('+[int]$s.final.done+' / '+[int]$s.final.total+')'}elseif($s.final.done){$step+=' ('+[int]$s.final.done+')'}
    $active.Text=$step+$(if($s.final.current){': '+[string]$s.final.current})+'. Completed songs are saved; finishing the report.'
   }
   AddRows
  }
 }
 if($script:proc.HasExited){
  $bar.Style='Continuous';AddRows
  if($script:reportDir){
   $final=ReadJsonUI (Join-Path $script:reportDir 'results_ui.json');if(!$final){$final=ReadJsonUI (Join-Path $script:reportDir 'report.json')}
   if($final -and $final.results){
    $script:rows.Clear();$finalRows=@($final.results);[array]::Reverse($finalRows)
    foreach($r in $finalRows){$script:rows.Add($r)};RenderResults
   }
  }
  if(!$s){$state.Text='Converter exited without a status report. Exit code: '+$script:proc.ExitCode;$state.ForeColor=$uiBad}
  elseif($s.phase -ne 'fatal'){
   $fail=[int]$s.counts.failed
   if($s.phase -eq 'stopped'){$state.Text='Stopped safely. Start another import when ready.'}
   elseif($fail -gt 0 -or $script:proc.ExitCode -ne 0){$state.Text='Finished with '+$fail+' failed; '+[int]$s.counts.held+' held for review.';$state.ForeColor=$uiBad}
   elseif([int]$s.counts.held -gt 0){$state.Text='Finished. '+[int]$s.counts.held+' songs held for review.';$state.ForeColor=[Drawing.Color]::DarkGoldenrod}
   else{$state.Text='Finished. '+[int]$s.done+' songs inspected. Review the results.';$state.ForeColor=$uiGood}
  }
  $active.Text=if($s.final.warnings){$s.final.warnings -join '; '}else{''};SetBatchControls $false
  if($script:reportDir -and (Test-Path -LiteralPath (Join-Path $script:reportDir 'report.json'))){$review.Enabled=$true}
  $script:proc.Dispose();$script:proc=$null
 }
}
$form.Add_FormClosing({param($sender,$e) if($script:ccJob){$e.Cancel=$true;InfoUI 'Wait for the backup or maintenance operation to finish.';return};if($script:nlQueryProc){$e.Cancel=$true;$script:nlQueryPending=$null;return};if($script:nlProc){$e.Cancel=$true;if($script:nlKind -in @('quick','duplicates','all','pending')){NLStop}else{InfoUI 'Wait for the library operation to finish.'};return};if($script:proc -and !$script:proc.HasExited){$e.Cancel=$true;if((ReadJsonUI $script:statusFile).phase -eq 'finalizing'){InfoUI 'Songs have been processed. Please wait while the final reports are saved.';return};[IO.File]::WriteAllText($script:stopFile,'stop');ShowPage 'Import results';$state.Text='Stopping after active songs finish. Close again once complete.';$stop.Enabled=$false}else{SavePreferences}})
$timer=New-Object Windows.Forms.Timer;$timer.Interval=1200;$timer.Add_Tick({try{UpdateBatch;UpdateOverview;NLPoll;NLAutoRefresh;CCTick}catch{}})
LoadPreferences;SetUITheme $form $script:dark;if(!$pages.ContainsKey($InitialPage)){$InitialPage='Overview'};ShowPage $InitialPage;try{UpdateOverview}catch{}
$form.Add_Shown({if($env:GH2YARG_READY_FILE){try{[IO.File]::WriteAllText($env:GH2YARG_READY_FILE,'ready')}catch{}};if(!$script:setupDone){ShowSetup}})
$queryTimer=New-Object Windows.Forms.Timer;$queryTimer.Interval=120;$queryTimer.Add_Tick({try{NLQueryTick}catch{}});$queryTimer.Start();$timer.Start();[void]$form.ShowDialog();$timer.Stop();$timer.Dispose();$queryTimer.Stop();$queryTimer.Dispose();NLPreviewStop;$script:nlPreviewTimer.Dispose();NLClearArt;$form.Dispose();try{Remove-Item -LiteralPath $script:nlSession -Recurse -Force}catch{}

