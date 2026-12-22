# Native song library and duplicate management; dot-sourced by Launcher.ps1.
# All archive/undo operations are delegated to the verified transaction worker.
$script:nlOverride='';$script:nlData=$null;$script:nlSelections=@{};$script:nlProc=$null;$script:nlKind='';$script:nlSnapshot=$null;$script:nlJobOut=$null;$script:nlProgress=$null;$script:nlStop=$null;$script:nlRoot='';$script:nlPage=0;$script:nlLastBuild=[DateTime]::MinValue;$script:nlDirty=$true;$script:nlRenderBusy=$false;$script:nlGroup=$null;$script:nlHealthStamp='';$script:nlManualStamp='';$script:nlMonitorStamp='';$script:nlLastPoll=[DateTime]::MinValue;$script:nlAfterScan=$false;$script:nlAfterBest=$false;$script:nlQueryProc=$null;$script:nlQueryPending=$null;$script:nlQueryToken=0;$script:nlQueryRunning=$null;$script:nlRetired=@();$script:ndPage=0;$script:naPage=0
$script:nlHome=Join-Path $homeDir 'NativeLibrary';[IO.Directory]::CreateDirectory($script:nlHome)|Out-Null
$script:nlSession=Join-Path $script:nlHome ('session-'+[Guid]::NewGuid().ToString('N'));[IO.Directory]::CreateDirectory($script:nlSession)|Out-Null
function NLCombo($parent,$x,$y,$w,$items,$name){$c=New-Object Windows.Forms.ComboBox;$c.DropDownStyle='DropDownList';$c.SetBounds($x,$y,$w,30);$c.AccessibleName=$name;foreach($v in $items){$null=$c.Items.Add($v)};if($c.Items.Count){$c.SelectedIndex=0};$parent.Controls.Add($c);return $c}
function NLList($parent,$x,$y,$w,$h,$columns){$v=New-Object Windows.Forms.ListView;UIStyleList $v;$v.SetBounds($x,$y,$w,$h);foreach($c in $columns){$null=$v.Columns.Add($c[0],[int]$c[1])};$parent.Controls.Add($v);return $v}
function NLRow($list,$values,$tag){$r=New-Object Windows.Forms.ListViewItem([string]$values[0]);for($i=1;$i -lt $values.Count;$i++){$null=$r.SubItems.Add([string]$values[$i])};$r.Tag=$tag;$null=$list.Items.Add($r);return $r}
function NLText($parent,$x,$y,$w,$h,$name){$t=UIText $parent $x $y $w $h $name;$t.Multiline=$true;$t.Height=$h;$t.ReadOnly=$true;$t.ScrollBars='Vertical';return $t}
function NLBrush($r,$status){if($status -eq 'failed'){$r.ForeColor=$uiBad}elseif($status -eq 'healthy'){$r.ForeColor=$uiGood}elseif($status -in @('warning','held')){$r.ForeColor=[Drawing.Color]::DarkGoldenrod}}
# Song page
$p=$pages['Song browser'];UIHeader $p 'Song browser' 'Browse and filter songs directly in GH2YARG, including SNG packages.'
$nlPath=UILabel $p 'Choose your YARG library folder first.' 24 95 872 31 10 $false $uiMuted
$nlRefresh=UIButton $p 'Refresh library' 24 132 142 38 $true
$nlVerifyAll=UIButton $p 'Verify all songs' 176 132 142 38
$nlToDup=UIButton $p 'Manage duplicates' 328 132 168 38
$nlStopBtn=UIButton $p 'Stop scan' 506 132 100 38;$nlStopBtn.Enabled=$false
$nlPick=UIButton $p 'Library folder...' 616 132 146 38;$nlDefault=UIButton $p 'Use default' 772 132 124 38
$nlCount=UILabel $p 'No catalog loaded' 24 181 872 27 10 $true
$null=UILabel $p 'Search' 24 215 230 20 9 $false $uiMuted
$null=UILabel $p 'Artist' 285 215 230 20 9 $false $uiMuted
$null=UILabel $p 'Instrument' 532 215 150 20 9 $false $uiMuted
$null=UILabel $p 'Health' 698 215 200 20 9 $false $uiMuted
$nlSearch=UIText $p 24 237 250 30 'Search songs';$nlArtist=UIText $p 285 237 236 30 'Filter by artist';$nlInst=NLCombo $p 532 237 155 @('All instruments','GUITAR','BASS','DRUMS','VOCALS') 'Instrument';$nlHealth=NLCombo $p 698 237 198 @('All health states','healthy','warning','failed','unchecked') 'Health'
$nlSongs=NLList $p 24 279 555 308 @(@('Song',200),@('Artist',155),@('Health',85),@('Drums',112))
$nlPrev=UIButton $p 'Previous' 24 598 100 32;$nlNext=UIButton $p 'Next' 134 598 100 32;$nlPagination=UILabel $p '' 244 602 310 25 10 $false $uiMuted
$nlArt=New-Object Windows.Forms.PictureBox;$nlArt.SetBounds(595,279,132,132);$nlArt.SizeMode='Zoom';$nlArt.BackColor=$uiLine;$p.Controls.Add($nlArt)
$nlSongTitle=UILabel $p 'Select a song' 738 279 158 60 12 $true
$nlSongArtist=UILabel $p '' 738 343 158 68 10 $false $uiMuted
$nlSongDetail=NLText $p 595 424 301 163 'Song details';$nlOpen=UIButton $p 'Open song folder' 595 598 145 32;$nlCopy=UIButton $p 'Copy details' 751 598 145 32;$nlOpen.Enabled=$false;$nlCopy.Enabled=$false
$nlPreview=UIButton $p 'Play 30s preview' 595 638 145 32;$nlPreviewStop=UIButton $p 'Stop preview' 751 638 145 32;$nlPreview.Enabled=$false;$nlPreviewStop.Enabled=$false
$nlState=UILabel $p '' 24 679 872 49 10 $false $uiMuted;$p.AutoScrollMinSize=New-Object Drawing.Size(920,740)
# Duplicate page
$p=$pages['Duplicate management'];UIHeader $p 'Duplicate management' 'Compare chart versions, choose the version to retain and archive alternatives safely.'
$ndSearch=UIText $p 24 104 276 30 'Search duplicate groups';$ndPref=NLCombo $p 313 104 245 @('Best chart coverage','Prefer five-lane drums','Prefer four-lane / pro drums') 'Preferred drum layout'
$ndVerify=UIButton $p 'Verify candidates' 569 101 163 36 $true;$ndRefresh=UIButton $p 'Refresh' 742 101 154 36
$ndStatus=UILabel $p 'Duplicate candidates appear after scanning your library.' 24 146 872 30 10 $false $uiMuted
$ndGroups=NLList $p 24 186 298 315 @(@('Artist / song',190),@('Total / checked',100))
$ndPrev=UIButton $p 'Previous' 24 509 82 31;$ndNext=UIButton $p 'Next' 113 509 72 31;$ndPages=UILabel $p '' 195 514 127 27 9 $false $uiMuted
$ndPreferredLabel=UILabel $p 'Preferred version (keep)' 337 183 275 21 10 $true
$ndCompareLabel=UILabel $p 'Compare with (alternate)' 620 183 275 21 10 $true
$ndPreferred=NLCombo $p 337 207 275 @() 'Preferred version';$ndCompare=NLCombo $p 620 207 276 @() 'Alternate version'
$ndMatrix=NLList $p 337 248 559 200 @(@('Property',135),@('Preferred',210),@('Alternate',210))
$ndDetails=NLText $p 337 458 559 83 'Selected comparison details'
$ndMark=UIButton $p 'Select alternate to archive' 337 551 252 38;$ndMark.Enabled=$false
$ndOpen=UIButton $p 'Open alternate folder' 600 551 296 38;$ndOpen.Enabled=$false
$ndSuggest=UIButton $p 'Suggest exact duplicates' 24 551 298 38
$ndAll=UIButton $p 'Apply best to all' 421 600 188 38 $true
$ndClear=UIButton $p 'Clear selections' 24 600 130 38
$ndHistory=UIButton $p 'Recovery history' 164 600 145 38
$ndStop=UIButton $p 'Stop scan' 319 600 92 38;$ndStop.Enabled=$false
$ndApply=UIButton $p 'Review & archive selected' 619 600 277 38 $true;$ndApply.Enabled=$false
$ndSelectionLabel=UILabel $p '0 alternatives selected' 24 650 872 30 11 $true
$ndWork=UILabel $p '' 24 682 872 43 10 $false $uiMuted;$p.AutoScrollMinSize=New-Object Drawing.Size(920,735)
function NLActualLibrary {if($script:nlOverride){return $script:nlOverride};return (ActualLibrary)}
function NLPreference{return @('any','gh','rb')[[Math]::Max(0,$ndPref.SelectedIndex)]}
function NLClearArt {if($nlArt.Image){$im=$nlArt.Image;$nlArt.Image=$null;$im.Dispose()}}
function NLLoadArt($uri){NLClearArt;if(!$uri){return};try{$path=([Uri]$uri).LocalPath;if(!(Test-Path -LiteralPath $path -PathType Leaf)){return};$info=Get-Item -LiteralPath $path;if($info.Length -gt 8388608){return};$stream=[IO.File]::OpenRead($path);try{$img=[Drawing.Image]::FromStream($stream);try{if($img.Width -gt 4096 -or $img.Height -gt 4096){return};$scale=[Math]::Min(132.0/$img.Width,132.0/$img.Height);$ww=[Math]::Max(1,[int]($img.Width*$scale));$hh=[Math]::Max(1,[int]($img.Height*$scale));$nlArt.Image=New-Object Drawing.Bitmap($img,$ww,$hh)}finally{$img.Dispose()}}finally{$stream.Dispose()}}catch{}}
function NLInstrument($q,$i){if(!$q -or !$q.instruments){return $null};return $q.instruments.PSObject.Properties[$i].Value}
function NLDifficulty($q,$i){$a=NLInstrument $q $i;if(!$a -or $a.state -eq 'unknown'){return 'Not checked'};if($i -eq 'VOCALS'){if($a.counts.notes -gt 0){return ('Vocals: '+$a.counts.notes+' notes')};return [string]$a.state};$d=@();foreach($name in @('easy','medium','hard','expert')){if($a.counts.PSObject.Properties[$name].Value -gt 0){$d+=$name.Substring(0,1).ToUpper()}};if(!$d.Count){return [string]$a.state};return ($d -join ' / ')}
$script:nlPlayer=$null;$script:nlPreviewTimer=New-Object Windows.Forms.Timer;$script:nlPreviewTimer.Interval=30000
function NLPreviewStop {if($script:nlPlayer){try{$script:nlPlayer.Stop();$script:nlPlayer.Close()}catch{};$script:nlPlayer=$null};$script:nlPreviewTimer.Stop();$nlPreviewStop.Enabled=$false}
$script:nlPreviewTimer.Add_Tick({NLPreviewStop})
$nlPreviewStop.Add_Click({NLPreviewStop})
$nlPreview.Add_Click({
 NLPreviewStop;if(!$nlSongs.SelectedItems.Count){return};$r=$nlSongs.SelectedItems[0].Tag
 if($r.sng){InfoUI 'Preview requires a loose song folder. SNG playback is not supported here.';return}
 try{
  $f=Get-ChildItem -LiteralPath $r.path -File | Where-Object{$_.Name -match '^(preview|song|guitar|vocals)\.(mp3|wav|ogg|flac|m4a|aac)$' -and !($_.Attributes -band [IO.FileAttributes]::ReparsePoint)} | Sort-Object @{Expression={if($_.BaseName -eq 'preview'){0}elseif($_.BaseName -eq 'song'){1}else{2}}} | Select-Object -First 1
  if(!$f){InfoUI 'No supported preview or song stem found.';return}
  Add-Type -AssemblyName PresentationCore;$script:nlPlayer=New-Object Windows.Media.MediaPlayer;$script:nlPlayer.Volume=0.5
  $script:nlPlayer.Add_MediaFailed({NLPreviewStop;InfoUI 'Windows could not decode this audio format.'})
  $script:nlPlayer.Open([Uri]$f.FullName);$script:nlPlayer.Play();$nlPreviewStop.Enabled=$true;$script:nlPreviewTimer.Start()
 }catch{NLPreviewStop;InfoUI ('Preview unavailable: '+$_.Exception.Message)}
})
function NLSongDetails {
 NLPreviewStop;$nlPreview.Enabled=$false
 if(!$nlSongs.SelectedItems.Count){NLClearArt;$nlSongTitle.Text='Select a song';$nlSongArtist.Text='';$nlSongDetail.Text='';$nlOpen.Enabled=$false;$nlCopy.Enabled=$false;return}
 $r=$nlSongs.SelectedItems[0].Tag;NLLoadArt $r.art;$nlSongTitle.Text=$r.title;$nlSongArtist.Text=($r.artist+"`r`n"+$r.album).Trim();$lines=@('Health: '+$r.status,'Drums: '+$r.drums)
 foreach($i in @('GUITAR','BASS','DRUMS','VOCALS')){$lines+=($i+': '+(NLDifficulty $r.quality $i))};$lines+='Audio: '+($r.stems -join ', ');if($r.charter){$lines+='Charter: '+$r.charter};if($r.year){$lines+='Year: '+$r.year};if($r.reason){$lines+=$r.reason};if($r.warnings){$lines+=@($r.warnings)};$lines+=$r.path;$nlSongDetail.Text=$lines -join "`r`n";$nlCopy.Enabled=$true;$nlOpen.Enabled=$true;$nlPreview.Enabled=!$r.sng
}
# Async indexed views. Filter keystrokes are coalesced; obsolete query results
# cannot replace current selections. Queries only return a single bounded page.
function NLQueue($request){
 if(!$script:nlData -or !$script:nlSnapshot){return};$script:nlQueryToken++;$script:nlQueryPending=@{token=$script:nlQueryToken;request=$request;snapshot=$script:nlSnapshot;root=$script:nlData.root;due=[DateTime]::UtcNow.AddMilliseconds(220)}
}
function NLRenderSongs {
 if($script:nlRenderBusy -or !$script:nlData -or $script:currentPage -ne 'Song browser'){return};$inst=if($nlInst.SelectedIndex -gt 0){[string]$nlInst.SelectedItem}else{''};$status=if($nlHealth.SelectedIndex -gt 0){[string]$nlHealth.SelectedItem}else{''};NLQueue @{kind='songs';search=$nlSearch.Text;artist=$nlArtist.Text;instrument=$inst;status=$status;page=$script:nlPage;size=150}
}
function NLApplySongs($d){
 $prev='';if($nlSongs.SelectedItems.Count){$prev=[string]$nlSongs.SelectedItems[0].Tag.path};$script:nlPage=[int]$d.page;$nlSongs.BeginUpdate();try{$nlSongs.Items.Clear();foreach($r in @($d.rows)){if(!$r){continue};$row=NLRow $nlSongs @($r.title,$r.artist,$r.status,$r.drums) $r;NLBrush $row $r.status;if($r.path -eq $prev){$row.Selected=$true}}}finally{$nlSongs.EndUpdate()};$nlCount.Text=('{0} of {1} songs | {2} duplicate groups' -f $d.total,$script:nlData.analytics.total,$script:nlData.analytics.groups);$nlPagination.Text=('Page {0} of {1}' -f ($d.page+1),$d.pages);$nlPrev.Enabled=$d.page -gt 0;$nlNext.Enabled=$d.page+1 -lt $d.pages;NLSongDetails
}
function NDCount {
 $n=0;foreach($c in $script:nlSelections.Values){$n+=$c.alternates.Count};$ndSelectionLabel.Text="$n alternatives selected across $($script:nlSelections.Count) group(s)";$ndApply.Enabled=($n -gt 0 -and !$script:nlProc);return $n
}
function NDRecommendation($g){$v=$g.recommended.PSObject.Properties[(NLPreference)].Value;if($null -eq $v){return 0};return [int]$v}
function NDSelectedGroup {if($ndGroups.SelectedItems.Count){return $ndGroups.SelectedItems[0].Tag};return $null}
function NDSelectGroup {
 if($script:nlRenderBusy -or $script:currentPage -ne 'Duplicate management'){return};$g=NDSelectedGroup;$script:nlGroup=$null;$ndMark.Enabled=$false;$ndOpen.Enabled=$false;if(!$g){NDLoadGroup $null;return};$ndDetails.Text='Loading selected comparison...';NLQueue @{kind='group';key=$g.key}
}
function NDLoadGroup($g){
 $script:nlGroup=$g;$script:nlRenderBusy=$true
 try{$ndPreferred.Items.Clear();$ndCompare.Items.Clear();$ndMatrix.Items.Clear();$ndDetails.Text='';$ndMark.Enabled=$false;$ndOpen.Enabled=$false;if(!$g){return};$preferred=NDRecommendation $g;$i=0;foreach($v in @($g.variants)){$label=('{0}. {1} | {2}' -f ($i+1),$v.drum_layout,$v.status);$null=$ndPreferred.Items.Add($label);$null=$ndCompare.Items.Add($label);if($script:nlSelections.ContainsKey([string]$v.folder)){$preferred=$i};$i++};$ndPreferred.SelectedIndex=$preferred;$ndCompare.SelectedIndex=if($preferred -eq 0){1}else{0}}
 finally{$script:nlRenderBusy=$false};NDCompare
}
function NDCompare {
 if($script:nlRenderBusy -or !$script:nlGroup){return};$g=$script:nlGroup;$a=$ndPreferred.SelectedIndex;$b=$ndCompare.SelectedIndex;if($a -lt 0 -or $b -lt 0){return};$p=$g.variants[$a];$v=$g.variants[$b];$ndMatrix.BeginUpdate();try{$ndMatrix.Items.Clear();$null=NLRow $ndMatrix @('Drum layout',$p.drum_layout,$v.drum_layout) $null;$null=NLRow $ndMatrix @('Chart date',$(if($p.chart_date.date){$p.chart_date.date}else{'Unknown'}),$(if($v.chart_date.date){$v.chart_date.date}else{'Unknown'})) $null;$null=NLRow $ndMatrix @('Health',$p.status,$v.status) $null;$null=NLRow $ndMatrix @('Integrity',$p.integrity,$v.integrity) $null;$null=NLRow $ndMatrix @('Coverage / 13',$p.quality.coverage_slots,$v.quality.coverage_slots) $null;foreach($i in @('GUITAR','BASS','DRUMS','VOCALS')){$null=NLRow $ndMatrix @($i,(NLDifficulty $p.quality $i),(NLDifficulty $v.quality $i)) $null};$null=NLRow $ndMatrix @('Audio stems',($p.stems -join ', '),($v.stems -join ', ')) $null;$null=NLRow $ndMatrix @('Source game',$p.source_game,$v.source_game) $null}finally{$ndMatrix.EndUpdate()}
 $diff=@();if($g.pairs){$property=$g.pairs.PSObject.Properties["${a}:${b}"];if($property){$diff=@($property.Value)}};if(!$p.eligible -or !$v.alternate){$diff=@('Verify candidates to enable safe archiving.')+$diff};if(!$diff.Count){$diff=@('No recorded differences for this comparison. Review details and file paths.')};$ndDetails.Text=(@(('Keep: '+$p.folder),('Alternate: '+$v.folder))+$diff) -join "`r`n";$ndOpen.Enabled=$true;$c=$script:nlSelections[[string]$p.folder];$marked=$c -and $c.alternates.ContainsKey([string]$v.folder);$ndMark.Text=if($marked){'Remove archive selection'}else{'Select alternate to archive'};$ndMark.Enabled=(!$script:nlProc -and $a -ne $b -and $p.eligible -and $v.alternate);$null=NDCount
}
function NDRenderGroups {
 if($script:nlRenderBusy -or !$script:nlData -or $script:currentPage -ne 'Duplicate management'){return};NLQueue @{kind='groups';search=$ndSearch.Text;page=$script:ndPage;size=100}
}
function NDApplyGroups($d){
 $key='';if($ndGroups.SelectedItems.Count){$key=$ndGroups.SelectedItems[0].Tag.key};$script:ndPage=[int]$d.page;$ndGroups.BeginUpdate();$script:nlRenderBusy=$true;try{$ndGroups.Items.Clear();foreach($g in @($d.rows)){if(!$g){continue};$r=NLRow $ndGroups @(($g.artist+' - '+$g.title),($g.variants_count.ToString()+' / '+$g.verified)) $g;if($g.key -eq $key){$r.Selected=$true}};if(!$ndGroups.SelectedItems.Count -and $ndGroups.Items.Count){$ndGroups.Items[0].Selected=$true}}finally{$script:nlRenderBusy=$false;$ndGroups.EndUpdate()};$ndStatus.Text=('{0} matching groups | {1} in library (total / checked)' -f $d.total,$script:nlData.analytics.groups);$ndPages.Text=('{0} / {1}' -f ($d.page+1),$d.pages);$ndPrev.Enabled=$d.page -gt 0;$ndNext.Enabled=$d.page+1 -lt $d.pages;NDSelectGroup;$null=NDCount
}
function NLInstallData($d){
 $same=$script:nlData -and $script:nlData.root -eq $d.root;$script:nlData=$d;$script:nlSelections=@{};if(!$same){$script:nlPage=0;$script:ndPage=0;$script:naPage=0};$script:nlGroup=$null;$script:nlQueryToken++;$script:nlQueryPending=$null;NAInstall $d;NLRenderSongs;NDRenderGroups;NARender
}
function NLCleanup {
 if($script:nlQueryProc){return};foreach($p in @($script:nlRetired)){if($p){try{Remove-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue;Remove-Item -LiteralPath ([IO.Path]::ChangeExtension($p,'.sqlite3')) -Force -ErrorAction SilentlyContinue}catch{}}};$script:nlRetired=@()
}
function NLQueryTick {
 if($script:nlQueryProc -and $script:nlQueryProc.HasExited){$r=$script:nlQueryRunning;$code=$script:nlQueryProc.ExitCode;$script:nlQueryProc.Dispose();$script:nlQueryProc=$null;$script:nlQueryRunning=$null;$d=ReadJsonUI $r.out;try{Remove-Item -LiteralPath $r.out,$r.req -Force -ErrorAction SilentlyContinue}catch{}
  if($r.token -eq $script:nlQueryToken -and $r.snapshot -eq $script:nlSnapshot){if($code -eq 0 -and $d -and !$d.error){switch($d.kind){'songs'{if($script:currentPage -eq 'Song browser'){NLApplySongs $d}} 'groups'{if($script:currentPage -eq 'Duplicate management'){NDApplyGroups $d}} 'group'{if($script:currentPage -eq 'Duplicate management'){NDLoadGroup $d.group}} 'findings'{if($script:currentPage -eq 'Analytics'){NAApplyFindings $d}}}}else{$msg=if($d.error){[string]$d.error}else{'Search failed; refresh the library.'};$nlState.Text=$msg;$ndWork.Text=$msg;$naState.Text=$msg}}
  NLCleanup
 }
 if(!$script:nlQueryProc -and $script:nlQueryPending -and [DateTime]::UtcNow -ge $script:nlQueryPending.due){$r=$script:nlQueryPending;$script:nlQueryPending=$null;$r.req=Join-Path $script:nlSession ('query-'+[Guid]::NewGuid().ToString('N')+'.json');$r.out=Join-Path $script:nlSession ('page-'+[Guid]::NewGuid().ToString('N')+'.json');$r.request|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $r.req -Encoding UTF8;$arg=(NLArgs $r.root $r.out)+' --snapshot "'+$r.snapshot+'" --query "'+$r.req+'"';try{$script:nlQueryProc=Start-Process -FilePath $python -ArgumentList $arg -WorkingDirectory $root -WindowStyle Hidden -PassThru;$script:nlQueryRunning=$r}catch{$nlState.Text=$_.Exception.Message}}
}
function NLBusy($busy){foreach($b in @($nlRefresh,$nlVerifyAll,$nlPick,$nlDefault,$naRefresh,$naVerify,$ndRefresh,$ndVerify,$ndSuggest,$ndAll,$ndHistory,$ndClear)){$b.Enabled=!$busy};$isScan=$script:nlKind -in @('quick','duplicates','all','pending');$nlStopBtn.Enabled=$busy -and $isScan;$ndStop.Enabled=$busy -and $isScan;$naStop.Enabled=$busy -and $isScan;$ndMark.Enabled=$false;$ndApply.Enabled=$false}
function NLArgs($lib,$out){return ('"'+(Join-Path $root 'native_catalog.py')+'" --root "'+$lib.TrimEnd([char[]]@('\','/'))+'" --home "'+$script:nlHome+'" --health "'+(Join-Path $monitorDir 'health')+'" --out "'+$out+'"')}
function NLStartScan($mode,$automatic=$false){
 if($script:nlProc){return};$lib=NLActualLibrary;if(!$lib -or !(Test-Path -LiteralPath $lib -PathType Container)){if(!$automatic){InfoUI 'Choose an existing YARG library folder first.'};return}
 if($script:nlSelections.Count){if($automatic){return};if(!(ConfirmUI 'Refreshing clears your pending duplicate selections. Continue?')){return}}
 try{$script:nlRoot=$lib;$script:nlKind=$mode;$id=[Guid]::NewGuid().ToString('N');$script:nlJobOut=Join-Path $script:nlSession ($id+'.json');$script:nlProgress=Join-Path $script:nlSession ($id+'-progress.json');$script:nlStop=Join-Path $script:nlSession ($id+'-stop.request');$argsNL=(NLArgs $lib $script:nlJobOut)+' --indexed --mode '+$mode+' --progress "'+$script:nlProgress+'" --stop "'+$script:nlStop+'"';$script:nlProc=Start-Process -FilePath $python -ArgumentList $argsNL -WorkingDirectory $root -WindowStyle Hidden -PassThru;NLBusy $true;$nlState.Text='Reading library...';$ndWork.Text='Reading library...';$naState.Text='Reading library...';$script:nlLastBuild=[DateTime]::UtcNow;$script:nlDirty=$false}catch{InfoUI $_.Exception.Message}
}
function NLStartAction($action,$selection='',$id=''){
 if($script:nlProc){return};$lib=NLActualLibrary;if(!$lib -or !(Test-Path -LiteralPath $lib -PathType Container)){InfoUI 'Choose a YARG library first.';return}
 if($action -in @('archive','suggest','suggest-best') -and (!$script:nlSnapshot -or !$script:nlData -or ([IO.Path]::GetFullPath($lib).TrimEnd([char[]]@('\','/')) -ne [IO.Path]::GetFullPath($script:nlData.root).TrimEnd([char[]]@('\','/'))))){InfoUI 'The selected library has changed. Refresh before continuing.';return}
 try{$script:nlKind=$action;$script:nlJobOut=Join-Path $script:nlSession ([Guid]::NewGuid().ToString('N')+'.json');$arg=(NLArgs $lib $script:nlJobOut)+' --action '+$action;if($action -in @('archive','suggest','suggest-best')){$arg+=' --snapshot "'+$script:nlSnapshot+'"'};if($selection){$arg+=' --selection "'+$selection+'"'};if($id){$arg+=' --id "'+$id+'"'};if($action -in @('suggest','suggest-best')){$arg+=' --preference '+(NLPreference)};$script:nlProc=Start-Process -FilePath $python -ArgumentList $arg -WorkingDirectory $root -WindowStyle Hidden -PassThru;NLBusy $true;$ndWork.Text='Working: '+$action}catch{InfoUI $_.Exception.Message}
}
function NDMark {
 $g=$script:nlGroup;if(!$g){return};$p=$g.variants[$ndPreferred.SelectedIndex];$v=$g.variants[$ndCompare.SelectedIndex];if(!$p.eligible -or !$v.alternate -or $p.folder -eq $v.folder){return};$c=$script:nlSelections[[string]$p.folder]
 if($c -and $c.preferred -ne $p.folder){if(!(ConfirmUI 'Changing the preferred version clears the other selections in this group. Continue?')){return};$script:nlSelections.Remove([string]$p.folder);$c=$null}
 foreach($pending in $script:nlSelections.Values){if($pending.preferred -ne $p.folder -and ($pending.preferred -eq $v.folder -or $pending.alternates.ContainsKey([string]$p.folder) -or $pending.alternates.ContainsKey([string]$v.folder))){InfoUI 'Clear conflicting pending archive selections first.';return}}
 if(!$c){$c=@{key=$g.key;preferred=$p.folder;preferred_hash=$p.tree_hash;alternates=@{}};$script:nlSelections[[string]$p.folder]=$c}
 if($c.alternates.ContainsKey([string]$v.folder)){$c.alternates.Remove([string]$v.folder)}else{$c.alternates[[string]$v.folder]=@{path=$v.folder;hash=$v.tree_hash}};if(!$c.alternates.Count){$script:nlSelections.Remove([string]$p.folder)};NDCompare
}
function NDApply {
 $n=NDCount;if(!$n){return};$groups=@();$lines=@();foreach($c in $script:nlSelections.Values){$alts=@($c.alternates.Values);$groups+=@(@{key=$c.key;preferred=$c.preferred;preferred_hash=$c.preferred_hash;alternates=$alts});$lines+=('KEEP: '+$c.preferred);foreach($a in $alts){$lines+=('ARCHIVE: '+$a.path)};$lines+=''}
 $d=New-Object Windows.Forms.Form;$d.Text='Review archive plan';$d.Size=New-Object Drawing.Size(800,560);$d.StartPosition='CenterParent';$d.BackColor=$uiBg;$d.Font=$form.Font;$null=UILabel $d ("Archive $n alternate version(s)? Close YARG first. Every move can be undone.") 18 16 745 51 12 $true;$t=NLText $d 18 76 745 362 'Archive plan';$t.Text=$lines -join "`r`n";$ok=UIButton $d 'Archive selected versions' 18 452 255 40 $true;$ok.DialogResult='OK';$cancel=UIButton $d 'Cancel' 287 452 124 40;$cancel.DialogResult='Cancel';$d.CancelButton=$cancel;SetUITheme $d $script:dark;$r=$d.ShowDialog($form);$d.Dispose();if($r -ne 'OK'){return}
 $file=Join-Path $script:nlSession ('selection-'+[Guid]::NewGuid().ToString('N')+'.json');@{schema=1;root=$script:nlData.root;groups=$groups}|ConvertTo-Json -Depth 10|Set-Content -LiteralPath $file -Encoding UTF8;NLStartAction 'archive' $file
}
function NLHistory($d){
 $w=New-Object Windows.Forms.Form;$w.Text='Library recovery history';$w.Size=New-Object Drawing.Size(900,560);$w.StartPosition='CenterParent';$w.BackColor=$uiBg;$w.Font=$form.Font;$null=UILabel $w ('Recovery vault: '+$d.vault) 18 14 850 48 10 $false $uiMuted;$v=NLList $w 18 69 850 340 @(@('Operation',110),@('State',100),@('Original song path',620));foreach($h in @($d.history)){if($h){$null=NLRow $v @($h.kind,$h.state,$h.path) $h}};$undo=UIButton $w 'Undo selected operation' 18 426 230 40 $true;$undo.DialogResult='OK';$close=UIButton $w 'Close' 258 426 130 40;$close.DialogResult='Cancel';$w.CancelButton=$close;SetUITheme $w $script:dark;$r=$w.ShowDialog($form);$selected=if($v.SelectedItems.Count){$v.SelectedItems[0].Tag}else{$null};$w.Dispose();if($r -eq 'OK' -and $selected -and $selected.state -eq 'committed'){if(ConfirmUI ('Restore the original song at '+$selected.path+'? Changed files are never overwritten.')){NLStartAction 'undo' '' $selected.id}}
}
function NLPoll {
 if(!$script:nlProc){return};if(!$script:nlProc.HasExited){if($script:nlKind -in @('quick','duplicates','all','pending')){$s=ReadJsonUI $script:nlProgress;if($s){$msg=('{0} | {1}/{2} | {3}' -f $s.phase,$s.done,$s.total,$s.message);$nlState.Text=$msg;$ndWork.Text=$msg;$naState.Text=$msg}};return}
 $d=ReadJsonUI $script:nlJobOut;$kind=$script:nlKind;$code=$script:nlProc.ExitCode;$script:nlProc.Dispose();$script:nlProc=$null;NLBusy $false
 if($code -ne 0 -or !$d -or $d.error){$msg=if($d.error){[string]$d.error}else{'Library worker exited unexpectedly (code '+$code+')'};$nlState.Text=$msg;$ndWork.Text=$msg;$script:nlAfterScan=$false;NDCompare;return}
 if($kind -in @('quick','duplicates','all','pending')){if($script:nlSnapshot){$script:nlRetired+=@($script:nlSnapshot)};$script:nlSnapshot=$script:nlJobOut;NLInstallData $d;NLCleanup;$msg=if($d.stopped){'Verification stopped safely. Partial findings are available.'}else{('Library ready | {0} cached, {1} parsed | {2}s' -f $d.performance.cached,$d.performance.parsed,$d.performance.seconds)};$nlState.Text=$msg;$ndWork.Text=$msg;if($script:nlAfterScan){$script:nlAfterScan=$false;if(!$d.stopped){$act=if($script:nlAfterBest){'suggest-best'}else{'suggest'};$script:nlAfterBest=$false;NLStartAction $act;return}}}
 elseif($kind -in @('suggest','suggest-best')){$script:nlSelections=@{};foreach($c in @($d.groups)){if(!$c){continue};$alts=@{};foreach($a in @($c.alternates)){$alts[[string]$a.path]=@{path=$a.path;hash=$a.hash}};$script:nlSelections[[string]$c.preferred]=@{key=$c.key;preferred=$c.preferred;preferred_hash=$c.preferred_hash;alternates=$alts}};$n=NDCount;$ndWork.Text=if($kind -eq 'suggest-best'){"$n alternate(s) recommended; $(@($d.skipped).Count) uncertain group(s) left for review."}else{"$n exact alternate(s) suggested. Review before archiving."};NDSelectGroup;if($kind -eq 'suggest-best' -and $n){NDApply}elseif($kind -eq 'suggest-best'){InfoUI 'No confident best-version selections. Verify candidates or choose uncertain groups manually.'}}
 elseif($kind -eq 'history'){NLHistory $d}
 else{$lines=@();foreach($r in @($d.results)){if($r){$lines+=($r.status+' | '+$r.path+' | '+$r.reason)}};$ndWork.Text=($lines -join '; ');$script:nlSelections=@{};$null=NDCount;InfoUI ($lines -join "`r`n") 'Library operation results';$script:nlDirty=$true;NLStartScan 'quick' $true}
 NDCompare
}
function NLAutoRefresh {
 if(([DateTime]::UtcNow-$script:nlLastPoll).TotalSeconds -lt 4){return};$script:nlLastPoll=[DateTime]::UtcNow
 $lib=NLActualLibrary;$nlPath.Text=if($lib){if($script:nlOverride){'Selected library: '+$lib}else{'Default library: '+$lib}}else{'Choose your YARG library folder first.'}
 $h=ReadJsonCachedUI (Join-Path $monitorDir 'health\summary.json');$m=ReadJsonCachedUI (Join-Path $monitorDir 'status.json');$imp=if($script:statusFile){ReadJsonUI $script:statusFile}else{$null}
 $stamp=if($h){[string]$h.updated}else{''};$jobs=if($m){([string]$m.counts.imported+'|'+[string]$m.counts.duplicate+'|'+[string]$m.counts.failed)}else{''};$manual=if($imp){[string]$imp.report+'|'+[string]$imp.phase+'|'+[string]$imp.done}else{''}
 if($stamp -ne $script:nlHealthStamp -or $jobs -ne $script:nlMonitorStamp -or $manual -ne $script:nlManualStamp){$script:nlDirty=$true;$script:nlHealthStamp=$stamp;$script:nlMonitorStamp=$jobs;$script:nlManualStamp=$manual}
 if($lib -ne $script:nlRoot){$script:nlDirty=$true}
 if($script:nlSelections.Count){if($script:nlDirty){$ndWork.Text='Library changes detected. Pending selections are preserved; archive rechecks all hashes.'};return}
  $interval=if($script:nlData -and [int]$script:nlData.analytics.total -ge 10000){300}else{90};$delay=if($script:nlData -and [int]$script:nlData.analytics.total -ge 10000){60}else{15};if($script:nlData){$delay=[Math]::Max($delay,2*[double]$script:nlData.performance.seconds)}
 if($script:currentPage -in @('Song browser','Duplicate management','Analytics') -and !$script:nlProc -and ($lib -ne $script:nlRoot -or ($script:nlDirty -and ([DateTime]::UtcNow-$script:nlLastBuild).TotalSeconds -gt $delay) -or ([DateTime]::UtcNow-$script:nlLastBuild).TotalSeconds -gt $interval)){NLStartScan 'quick' $true}
}
function NLEnter {if(!$script:nlData -and !$script:nlProc){NLStartScan 'quick' $true}else{NLAutoRefresh;if($script:nlData){NLRenderSongs;NDRenderGroups;NARender}}}
function NLStop {if($script:nlProc -and $script:nlKind -in @('quick','duplicates','all','pending')){[IO.File]::WriteAllText($script:nlStop,'stop');$nlStopBtn.Enabled=$false;$ndStop.Enabled=$false;$nlState.Text='Stopping safely...';$ndWork.Text='Stopping safely...';$naState.Text='Stopping safely...'}}
$nlPick.Add_Click({$d=New-Object Windows.Forms.FolderBrowserDialog;$lib=NLActualLibrary;if($lib -and (Test-Path -LiteralPath $lib -PathType Container)){$d.SelectedPath=$lib};if($d.ShowDialog($form) -eq 'OK'){if(!$script:nlSelections.Count -or (ConfirmUI 'Switching library clears pending archive selections. Continue?')){$script:nlSelections=@{};$script:nlOverride=$d.SelectedPath;SavePreferences;NLStartScan 'quick'}};$d.Dispose()});$nlDefault.Add_Click({if(!$script:nlSelections.Count -or (ConfirmUI 'Switching library clears pending archive selections. Continue?')){$script:nlSelections=@{};$script:nlOverride='';SavePreferences;NLStartScan 'quick'}});$nlRefresh.Add_Click({NLStartScan 'quick'});$nlVerifyAll.Add_Click({NLStartScan 'all'});$nlToDup.Add_Click({ShowPage 'Duplicate management'});$nlStopBtn.Add_Click({NLStop});$ndStop.Add_Click({NLStop});$ndRefresh.Add_Click({NLStartScan 'quick'});$ndVerify.Add_Click({NLStartScan 'duplicates'});$ndSuggest.Add_Click({$script:nlAfterBest=$false;if($script:nlSelections.Count -and !(ConfirmUI 'Replace the pending selections with exact duplicate suggestions?')){return};$script:nlSelections=@{};if(!$script:nlData -or [int]$script:nlData.analytics.unverified_groups -gt 0){$script:nlAfterScan=$true;NLStartScan 'pending'}else{NLStartAction 'suggest'}});$ndAll.Add_Click({if($script:nlSelections.Count -and !(ConfirmUI 'Choose best versions within each drum layout across the library? Four- and five-lane versions are preserved.')){return};$script:nlSelections=@{};if(!$script:nlData -or [int]$script:nlData.analytics.unverified_groups -gt 0){$script:nlAfterScan=$true;$script:nlAfterBest=$true;NLStartScan 'pending'}else{NLStartAction 'suggest-best'}});$ndClear.Add_Click({$script:nlSelections=@{};NDCompare});$ndApply.Add_Click({NDApply});$ndHistory.Add_Click({NLStartAction 'history'});
$nlSearch.Add_TextChanged({$script:nlPage=0;NLRenderSongs});$nlArtist.Add_TextChanged({$script:nlPage=0;NLRenderSongs});foreach($c in @($nlInst,$nlHealth)){$c.Add_SelectedIndexChanged({$script:nlPage=0;NLRenderSongs})};$nlPrev.Add_Click({$script:nlPage--;NLRenderSongs});$nlNext.Add_Click({$script:nlPage++;NLRenderSongs});$nlSongs.Add_SelectedIndexChanged({NLSongDetails});$nlCopy.Add_Click({if($nlSongDetail.Text){[Windows.Forms.Clipboard]::SetText($nlSongDetail.Text)}});$nlOpen.Add_Click({if($nlSongs.SelectedItems.Count){$r=$nlSongs.SelectedItems[0].Tag;$f=if($r.sng){Split-Path -Parent $r.path}else{$r.path};OpenFolderUI $f}})
$ndSearch.Add_TextChanged({$script:ndPage=0;NDRenderGroups});$ndPrev.Add_Click({$script:ndPage--;NDRenderGroups});$ndNext.Add_Click({$script:ndPage++;NDRenderGroups});$ndPref.Add_SelectedIndexChanged({if($script:nlGroup){NDLoadGroup $script:nlGroup}});$ndGroups.Add_SelectedIndexChanged({NDSelectGroup});$ndPreferred.Add_SelectedIndexChanged({NDCompare});$ndCompare.Add_SelectedIndexChanged({NDCompare});$ndMark.Add_Click({NDMark});$ndOpen.Add_Click({if($script:nlGroup -and $ndCompare.SelectedIndex -ge 0){$v=$script:nlGroup.variants[$ndCompare.SelectedIndex];$f=if(Test-Path -LiteralPath $v.folder -PathType Leaf){Split-Path -Parent $v.folder}else{$v.folder};OpenFolderUI $f}})
# Import/scan report and non-destructive source preferred-version plan.
# This is separate from installed-library archives: it never moves source files.
function IREligible($v){return [bool]($v.fingerprint -and $v.status -in @('scanned','converted','warning','duplicate'))}
function IRRenderResults {
 $q=$script:irSearch.Text.Trim();$kind=$script:irFilter.SelectedIndex;$script:irList.BeginUpdate();try{$script:irList.Items.Clear();$total=0;foreach($r in @($script:irReport.results)){if(!$r){continue};if($kind -gt 0 -and [string]$script:irFilter.SelectedItem -ne $r.status){continue};if($q -and ([string]$r.song+' '+[string]$r.reason+' '+[string]$r.source).IndexOf($q,[StringComparison]::OrdinalIgnoreCase) -lt 0){continue};$total++;if($script:irList.Items.Count -ge 600){continue};$row=NLRow $script:irList @($r.status,$r.song,$r.reason) $r;NLBrush $row $r.status};$script:irCount.Text=('{0} of {1} matching results (search to narrow)' -f $script:irList.Items.Count,$total)}finally{$script:irList.EndUpdate()}
}
function IRRenderGroups {
 $script:irGroupList.BeginUpdate();try{$script:irGroupList.Items.Clear();$i=0;foreach($g in @($script:irGroups)){if(!$g){continue};$name=$g.artist+' - '+$g.title;$q=$script:irDupSearch.Text.Trim();if(!$q -or $name.IndexOf($q,[StringComparison]::OrdinalIgnoreCase) -ge 0){$null=NLRow $script:irGroupList @($name,(@($g.variants).Count)) $i};$i++}}finally{$script:irGroupList.EndUpdate()};if($script:irGroupList.Items.Count){$script:irGroupList.Items[0].Selected=$true};IRSelectGroup
}
function IRSelectGroup {
 $script:irLoading=$true;try{$script:irKeep.Items.Clear();$script:irOther.Items.Clear();$script:irCompare.Items.Clear();$script:irInfo.Text='';if(!$script:irGroupList.SelectedItems.Count){return};$idx=[int]$script:irGroupList.SelectedItems[0].Tag;$g=$script:irGroups[$idx];$pref=if($script:irChoices.ContainsKey($idx)){[int]$script:irChoices[$idx]}elseif($script:irPreference.SelectedIndex -eq 1){[int]$g.recommend_gh}elseif($script:irPreference.SelectedIndex -eq 2){[int]$g.recommend_rb}else{[int]$g.recommended};$i=0;foreach($v in @($g.variants)){$label=('{0}. {1} | {2}' -f ($i+1),$v.drum_layout,$v.status);$null=$script:irKeep.Items.Add($label);$null=$script:irOther.Items.Add($label);$i++};$pref=[Math]::Min($pref,$i-1);$script:irKeep.SelectedIndex=$pref;$script:irOther.SelectedIndex=if($pref -eq 0){1}else{0}}finally{$script:irLoading=$false};IRCompare
}
function IRCompare {
 if($script:irLoading -or !$script:irGroupList.SelectedItems.Count){return};$idx=[int]$script:irGroupList.SelectedItems[0].Tag;$g=$script:irGroups[$idx];$a=$script:irKeep.SelectedIndex;$b=$script:irOther.SelectedIndex;if($a -lt 0 -or $b -lt 0){return};$p=$g.variants[$a];$v=$g.variants[$b];$script:irCompare.BeginUpdate();try{$script:irCompare.Items.Clear();foreach($field in @('drum_layout','source_game','status','integrity','chart_format')){$null=NLRow $script:irCompare @($field,$p.PSObject.Properties[$field].Value,$v.PSObject.Properties[$field].Value) $null};$null=NLRow $script:irCompare @('Chart date',$(if($p.chart_date.date){$p.chart_date.date}else{'Unknown'}),$(if($v.chart_date.date){$v.chart_date.date}else{'Unknown'})) $null;$null=NLRow $script:irCompare @('Coverage / 13',$p.quality.coverage_slots,$v.quality.coverage_slots) $null;foreach($i in @('GUITAR','BASS','DRUMS','VOCALS')){$null=NLRow $script:irCompare @($i,(NLDifficulty $p.quality $i),(NLDifficulty $v.quality $i)) $null};$null=NLRow $script:irCompare @('Audio stems',($p.audio.PSObject.Properties.Name -join ', '),($v.audio.PSObject.Properties.Name -join ', ')) $null}finally{$script:irCompare.EndUpdate()}
 $d=@(('Preferred: '+$p.source),('Compare: '+$v.source),'Differences from first version:')+@($v.differences_from_first);$script:irInfo.Text=$d -join "`r`n";$eligible=@($g.variants|Where-Object{(IREligible $_) -and $_.source -ne $p.source});$script:irChoose.Enabled=($script:irReport.operation -ne 'organize' -and (IREligible $p) -and $eligible.Count -gt 0);$script:irChoiceLabel.Text=($script:irChoices.Count.ToString()+' groups selected for the next conversion');$script:irSave.Enabled=$script:irChoices.Count -gt 0
}
function IRSavePlan($automatic=$false) {
 $groups=@();$lines=@()
 if($automatic){
  foreach($g in $script:irGroups){foreach($c in @($g.auto_choices)){if(!$c){continue};$v=$g.variants[[int]$c.preferred];if(!(IREligible $v)){continue};$exclude=@();foreach($i in @($c.alternates)){$a=$g.variants[[int]$i];if(IREligible $a){$exclude+=@(@{source=$a.source;fingerprint=$a.fingerprint})}};if($exclude.Count){$groups+=@(@{preferred=@{source=$v.source;fingerprint=$v.fingerprint};exclude=$exclude})}}}
 }else{
 if(!$script:irChoices.Count){return};foreach($k in $script:irChoices.Keys){$g=$script:irGroups[[int]$k];$v=$g.variants[[int]$script:irChoices[$k]];if(!(IREligible $v)){continue};$exclude=@();foreach($a in @($g.variants)){if((IREligible $a) -and $a.source -ne $v.source){$exclude+=@(@{source=$a.source;fingerprint=$a.fingerprint});$lines+=('Skip: '+$a.source)}};if($exclude.Count){$groups+=@(@{preferred=@{source=$v.source;fingerprint=$v.fingerprint};exclude=$exclude})}}
 }
 if(!$groups.Count){InfoUI 'No confident same-layout recommendations. Run a fresh scan-only import or choose manually.';return};if(!(ConfirmUI ('Use the selected preferred versions in the next conversion? Existing songs and source files will remain unchanged.'+"`r`n"+'Source: '+$script:irReport.source))){return}
 if(!(SourceValid ([string]$script:irReport.source))){InfoUI 'The report source has moved or is missing.';return};$dir=Join-Path $homeDir 'conversion-plans';[IO.Directory]::CreateDirectory($dir)|Out-Null;$plan=Join-Path $dir ('plan-'+[Guid]::NewGuid().ToString('N')+'.json');@{schema=1;source_root=$script:irReport.source;groups=$groups}|ConvertTo-Json -Depth 10|Set-Content -LiteralPath $plan -Encoding UTF8;$script:planFile=$plan;$source.Text=[string]$script:irReport.source;$mode.SelectedIndex=0;UpdateImportMode;SavePreferences;$script:irDialog.DialogResult='OK';$script:irDialog.Close()
}
function ShowImportReview($reportPath){
 if(!$reportPath -or !(Test-Path -LiteralPath $reportPath -PathType Leaf)){InfoUI 'The import report is not ready or has moved.';return};$script:irReport=ReadJsonUI $reportPath;if(!$script:irReport){InfoUI 'Unable to read import report.';return};$script:irGroups=@(ReadJsonUI (Join-Path (Split-Path -Parent $reportPath) 'duplicates.json'));$script:irChoices=@{};$script:irLoading=$false
 $w=New-Object Windows.Forms.Form;$script:irDialog=$w;$w.Text='Import report | GH2YARG';$w.Size=New-Object Drawing.Size(1000,710);$w.MinimumSize=New-Object Drawing.Size(1000,710);$w.StartPosition='CenterParent';$w.BackColor=$uiBg;$w.Font=$form.Font;$tabs=New-Object Windows.Forms.TabControl;$tabs.Dock='Fill';$w.Controls.Add($tabs);$resultsTab=New-Object Windows.Forms.TabPage;$resultsTab.Text='Results';$resultsTab.BackColor=$uiBg;$resultsTab.AutoScroll=$true;$tabs.TabPages.Add($resultsTab);$dupTab=New-Object Windows.Forms.TabPage;$dupTab.Text='Source duplicate versions';$dupTab.BackColor=$uiBg;$dupTab.AutoScroll=$true;$tabs.TabPages.Add($dupTab)
 $null=UILabel $resultsTab 'Conversion / scan results' 20 16 940 36 19 $true;$script:irSearch=UIText $resultsTab 20 65 560 30 'Search report results';$script:irFilter=NLCombo $resultsTab 595 65 350 @('All statuses','converted','organized','scanned','warning','failed','duplicate','excluded','skipped','repaired','held') 'Status';$script:irCount=UILabel $resultsTab '' 20 104 940 26 10 $false $uiMuted;$script:irList=NLList $resultsTab 20 134 925 300 @(@('Status',110),@('Song',350),@('Reason',455));$script:irResultDetails=NLText $resultsTab 20 446 925 141 'Result details';$script:irSearch.Add_TextChanged({IRRenderResults});$script:irFilter.Add_SelectedIndexChanged({IRRenderResults});$script:irList.Add_SelectedIndexChanged({if($script:irList.SelectedItems.Count){$script:irResultDetails.Text=$script:irList.SelectedItems[0].Tag|ConvertTo-Json -Depth 7}else{$script:irResultDetails.Text=''}})
 $null=UILabel $dupTab 'Compare source versions' 20 16 940 35 19 $true;$null=UILabel $dupTab 'Selections apply to future GH conversions only and never archive or delete source files.' 20 53 940 30 10 $false $uiMuted;$script:irDupSearch=UIText $dupTab 20 90 330 30 'Search source duplicate groups';$script:irPreference=NLCombo $dupTab 365 90 265 @('Best coverage','Prefer five-lane drums','Prefer four-lane / pro drums') 'Drum preference';$script:irGroupList=NLList $dupTab 20 135 330 340 @(@('Artist / song',250),@('Versions',70));$script:irKeep=NLCombo $dupTab 365 135 282 @() 'Preferred source';$script:irOther=NLCombo $dupTab 658 135 287 @() 'Compare source';$script:irCompare=NLList $dupTab 365 178 580 204 @(@('Property',135),@('Preferred',215),@('Alternate',220));$script:irInfo=NLText $dupTab 365 394 580 81 'Source comparison details';$script:irChoose=UIButton $dupTab 'Keep preferred source only' 365 488 275 38;$script:irChoose.Enabled=$false;$clear=UIButton $dupTab 'Keep all versions in group' 651 488 294 38;$script:irAll=UIButton $dupTab 'Apply best to all' 20 488 330 38;$script:irChoiceLabel=UILabel $dupTab '0 groups selected' 20 545 540 33 11 $true;$script:irSave=UIButton $dupTab 'Use plan in next conversion' 655 544 290 39 $true;$script:irSave.Enabled=$false
 $script:irDupSearch.Add_TextChanged({IRRenderGroups});$script:irPreference.Add_SelectedIndexChanged({IRSelectGroup});$script:irGroupList.Add_SelectedIndexChanged({IRSelectGroup});$script:irKeep.Add_SelectedIndexChanged({IRCompare});$script:irOther.Add_SelectedIndexChanged({IRCompare});$script:irChoose.Add_Click({if($script:irGroupList.SelectedItems.Count){$i=[int]$script:irGroupList.SelectedItems[0].Tag;$script:irChoices[$i]=[int]$script:irKeep.SelectedIndex;IRCompare}});$clear.Add_Click({if($script:irGroupList.SelectedItems.Count){$script:irChoices.Remove([int]$script:irGroupList.SelectedItems[0].Tag);IRCompare}});$script:irAll.Add_Click({IRSavePlan $true});$script:irSave.Add_Click({IRSavePlan});IRRenderResults;IRRenderGroups;SetUITheme $w $script:dark;$r=$w.ShowDialog($form);$w.Dispose();if($r -eq 'OK'){ShowPage 'Import songs'}
}
