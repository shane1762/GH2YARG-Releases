"""Static Windows UI integration contracts, runnable without WinForms."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).parent

def read(name):
    return (ROOT/name).read_text(encoding='utf-8-sig')

class UIContracts(unittest.TestCase):
    def test_navigation(self):
        text=read('Launcher.ps1')
        pages=re.search(r'\$pageNames=@\(([^\n]+)\)',text).group(1)
        names=re.findall(r"'([^']+)'",pages)
        self.assertEqual(names,['Overview','Import songs','Import results','Song browser','Duplicate management','Analytics','Automation','Library health','Notifications','Maintenance','Help'])
        for name in names:
            self.assertIn("$pages['"+name+"'];UIHeader", text+read('NativeLibrary.ps1')+read('NativeAnalytics.ps1'))
        self.assertIn('ShowPage ([string]$sender.Tag)', text)
        self.assertTrue(set(re.findall(r"ShowPage '([^']+)'",text)).issubset(names))

    def test_worker_contracts(self):
        text=read('Launcher.ps1')
        req=re.search(r'@\{source=\$source.Text.Trim\(\);output=.*?\}\|ConvertTo-Json',text).group()
        keys=set(re.findall(r'(?:@\{|;)(\w+)=',req))
        self.assertEqual(keys,{'source','output','workers','status_path','stop_path','scan_only','plan_path','retry_report','replace_incomplete','group','drums','edits','backup'})
        for name in ('batch_engine.py','organizer.py'):
            self.assertIn(name,text)
            self.assertIn('latest_report.json',read(name))
            self.assertIn('events.jsonl',read(name))
        self.assertIn('--request',text)
        self.assertIn('latest_report.json',text)
        self.assertIn("$script:stopFile,'stop'",text)

    def test_saved_settings_separate(self):
        text=read('Launcher.ps1')
        self.assertIn("'ui-settings.json'",text)
        self.assertIn("'config.json'",text)
        self.assertIn('File]::Replace($temp,$prefPath,$null)',text)
        self.assertIn('LoadPreferences;SetUITheme',text)
        self.assertIn('SavePreferences',text)

    def test_monitor_actions(self):
        text=read('Launcher.ps1'); worker=read('monitor.py')
        for flag in ('pause','stop','retry','include','health','refresh'):
            self.assertIn(flag+'.request',text)
            # Health/refresh requests are delegated to their helper modules.
            self.assertIn(flag+'.request', worker+read('health.py')+read('yarg_refresh.py'))
        monitor=read('Monitor.ps1')
        self.assertIn("$setupM.Text='Import settings'",monitor)
        self.assertIn("$activityM.Text='Monitor activity'",monitor)
        self.assertIn('$timerM.Add_Tick({try{Update-MonitorM}catch{}})',monitor)

    def test_input_and_errors(self):
        text=read('Launcher.ps1')
        self.assertIn('Add_DragDrop',text)
        self.assertIn("@('.zip','.rar','.7z','.sng')",text)
        self.assertIn('ResetResults',text)
        self.assertIn('$visible -ge 500',text)
        self.assertIn('OrdinalIgnoreCase',text)
        self.assertIn('$buf[$last] -ne 10',text)
        self.assertIn('Copy details',text)
        self.assertIn('Previous report',text)

    def test_offline_ui_payload(self):
        for name in ('Launcher.ps1','Monitor.ps1','Maintenance.ps1'):
            self.assertIn("'UI.ps1'",read(name))
        self.assertIn('UI.ps1',read('offline_start.py'))
        self.assertIn('MonitorApp-v29',read('Monitor.ps1'))

if __name__=='__main__':
    unittest.main()

