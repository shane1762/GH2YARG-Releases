# Use a distinct Windows taskbar application identity, independent of PowerShell.
try {
 if (-not ('GH2YARG.WindowIdentity' -as [type])) {
  Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
namespace GH2YARG {
 public static class WindowIdentity {
  [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
  public static extern int SetCurrentProcessExplicitAppUserModelID(string appID);
 }
}
'@
 }
 [void][GH2YARG.WindowIdentity]::SetCurrentProcessExplicitAppUserModelID('GH2YARG.LibraryManager')
} catch {}
# Shared WinForms visual primitives, no external libraries.
$uiBg=[Drawing.Color]::FromArgb(242,245,249)
$uiInk=[Drawing.Color]::FromArgb(24,39,55)
$uiMuted=[Drawing.Color]::FromArgb(83,101,121)
$uiAccent=[Drawing.Color]::FromArgb(0,115,120)
$uiLine=[Drawing.Color]::FromArgb(215,224,233)
$uiWhite=[Drawing.Color]::White
$uiNav=[Drawing.Color]::FromArgb(22,35,50)
$uiGood=[Drawing.Color]::FromArgb(0,115,83)
$uiBad=[Drawing.Color]::FromArgb(165,48,48)
function UILabel($parent,$text,$x,$y,$w,$h,$size=10,$bold=$false,$color=$uiInk){
 $l=New-Object Windows.Forms.Label;$l.Text=$text;$l.AutoSize=$false;$l.SetBounds($x,$y,$w,$h);$l.ForeColor=$color
 $style=if($bold){[Drawing.FontStyle]::Bold}else{[Drawing.FontStyle]::Regular}
 $l.Font=New-Object Drawing.Font('Segoe UI',$size,$style);$parent.Controls.Add($l);return $l
}
function UIButton($parent,$text,$x,$y,$w,$h,$primary=$false){
 $b=New-Object Windows.Forms.Button;$b.Text=$text;$b.AccessibleName=$text;$b.SetBounds($x,$y,$w,$h);$b.FlatStyle='Flat'
 $b.FlatAppearance.BorderSize=1;$b.FlatAppearance.BorderColor=$uiLine;$b.BackColor=$uiWhite;$b.ForeColor=$uiInk
 if($primary){$b.BackColor=$uiAccent;$b.ForeColor=$uiWhite;$b.FlatAppearance.BorderColor=$uiAccent}
 $b.UseVisualStyleBackColor=$false;$b.Cursor=[Windows.Forms.Cursors]::Hand;$parent.Controls.Add($b);return $b
}
function UIText($parent,$x,$y,$w,$h,$name){
 $t=New-Object Windows.Forms.TextBox;$t.SetBounds($x,$y,$w,$h);$t.AccessibleName=$name;$t.BorderStyle='FixedSingle';$t.ForeColor=$uiInk;$t.BackColor=$uiWhite;$parent.Controls.Add($t);return $t
}
function UIPanel($parent,$x,$y,$w,$h,$color=$uiWhite){
 $p=New-Object Windows.Forms.Panel;$p.SetBounds($x,$y,$w,$h);$p.BackColor=$color;$parent.Controls.Add($p);return $p
}
function UIHeader($parent,$title,$sub){
 $null=UILabel $parent $title 24 20 860 37 23 $true
 $null=UILabel $parent $sub 25 62 860 30 10 $false $uiMuted
}
function UIMetric($parent,$x,$y,$w,$name){
 $p=UIPanel $parent $x $y $w 92
 $null=UILabel $p $name 14 10 ($w-28) 24 10 $false $uiMuted
 return (UILabel $p '-' 14 36 ($w-28) 46 25 $true)
}
function UIStyleList($v){
 $v.View='Details';$v.FullRowSelect=$true;$v.MultiSelect=$false;$v.HideSelection=$false;$v.GridLines=$false;$v.BorderStyle='FixedSingle';$v.BackColor=$uiWhite;$v.ForeColor=$uiInk;$v.Font=New-Object Drawing.Font('Segoe UI',10)
}
function SetUITheme($container,$dark){
 $bg=if($dark){[Drawing.Color]::FromArgb(22,30,40)}else{[Drawing.Color]::FromArgb(242,245,249)}
 $panel=if($dark){[Drawing.Color]::FromArgb(35,47,60)}else{[Drawing.Color]::White}
 $ink=if($dark){[Drawing.Color]::FromArgb(232,239,246)}else{[Drawing.Color]::FromArgb(24,39,55)}
 $muted=if($dark){[Drawing.Color]::FromArgb(172,190,206)}else{[Drawing.Color]::FromArgb(83,101,121)}
 function Paint($c){
  if($c.BackColor -ne $uiNav -and $c.BackColor -ne $uiAccent){
   if($c -is [Windows.Forms.Form] -or $c.BackColor.ToArgb() -in @([Drawing.Color]::FromArgb(242,245,249).ToArgb(),[Drawing.Color]::FromArgb(22,30,40).ToArgb())){$c.BackColor=$bg}
   elseif($c -is [Windows.Forms.Button] -or $c -is [Windows.Forms.TextBox] -or $c -is [Windows.Forms.ListView] -or $c -is [Windows.Forms.ComboBox] -or $c -is [Windows.Forms.TabPage] -or $c.BackColor.ToArgb() -in @([Drawing.Color]::White.ToArgb(),[Drawing.Color]::FromArgb(35,47,60).ToArgb())){$c.BackColor=$panel}
   if($c.ForeColor.ToArgb() -in @([Drawing.Color]::FromArgb(83,101,121).ToArgb(),[Drawing.Color]::FromArgb(172,190,206).ToArgb())){$c.ForeColor=$muted}
   elseif($c.ForeColor -ne $uiWhite -and $c.ForeColor -ne [Drawing.Color]::LightSteelBlue -and $c.ForeColor -ne $uiGood -and $c.ForeColor -ne $uiBad){$c.ForeColor=$ink}
  }
  foreach($child in $c.Controls){Paint $child}
 }
 Paint $container
}
function SavedDarkTheme {
 try{$p=Join-Path $env:LOCALAPPDATA 'GH2YARG\ui-settings.json';if(Test-Path -LiteralPath $p){$s=Get-Content -LiteralPath $p -Raw -Encoding UTF8|ConvertFrom-Json;return [bool]$s.dark}}catch{};return $false
}
