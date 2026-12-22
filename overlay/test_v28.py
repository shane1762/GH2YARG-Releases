import tempfile,unittest,zipfile
from pathlib import Path
from archive_scan import discover
from scan_progress import ScanProgress,ScanStopped
from unittest.mock import patch
from batch_engine import batch
from test_v07 import fixture_song
class V28(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.r=Path(t.name)
    self.src=self.r/'src';self.src.mkdir();self.dst=self.r/'dest';self.dst.mkdir();self.cache=self.r/'cache';self.cache.mkdir()
 def test_discovery_progress_counts_nested_archives(self):
    (self.src/'loose').mkdir();(self.src/'loose'/'song.ini').write_text('[song]')
    nested=self.r/'nested.zip'
    with zipfile.ZipFile(nested,'w') as z:z.writestr('song/song.ini','[song]')
    with zipfile.ZipFile(self.src/'outer.zip','w') as z:z.write(nested,'nested.zip')
    seen=[];progress=ScanProgress(seen.append,interval=0)
    rows=discover(self.src,self.dst,self.cache,progress=progress)
    self.assertEqual(len(rows),2);last=seen[-1]
    self.assertEqual(last['archives'],2);self.assertGreaterEqual(last['folders'],2)
    self.assertEqual(last['candidates'],2);self.assertGreaterEqual(last['files'],4)
    self.assertTrue(any('outer.zip::nested.zip' in x['current'] for x in seen))
 def test_cancel_during_archive_discovery(self):
    with zipfile.ZipFile(self.src/'a.zip','w') as z:z.writestr('song.ini','[song]')
    stop=self.r/'stop';seen=[]
    def publish(info):
        seen.append(info)
        if info['stage']=='Reading archive':stop.touch()
    with self.assertRaises(ScanStopped):discover(self.src,self.dst,self.cache,progress=ScanProgress(publish,stop,interval=0))
 def test_batch_posts_live_discovery_and_cancels(self):
    fixture_song(self.src/'song')
    messages=[];stop=self.r/'stop'
    import batch_engine
    actual=batch_engine.atomic_json
    def capture(path,obj):
        messages.append(obj)
        if obj.get('scan',{}).get('stage')=='Searching source folders':stop.touch()
        actual(path,obj)
    with patch('batch_engine.atomic_json',side_effect=capture):
        r=batch(self.src,self.dst,workers=1,stop_path=stop)
    self.assertEqual(r,[]);self.assertEqual(messages[-1]['phase'],'stopped')
    self.assertFalse((self.dst/'_GH2YARG'/'running.lock').exists())
 def test_ui_monitor_opt_in_and_scan_feedback(self):
    root=Path(__file__).parent;ui=(root/'Launcher.ps1').read_text(encoding='utf-8-sig');mon=(root/'Monitor.ps1').read_text(encoding='utf-8-sig')
    self.assertIn('$monitorCheck.Checked=$false',ui)
    self.assertIn('Stop & disable auto-start',ui)
    self.assertIn('Save-MonitorM $false',mon)
    self.assertLess(mon.index('if(!$startNow)'),mon.index('$script:monitorProcess=Start-Process'))
    self.assertIn("$bar.Style='Marquee'",ui);self.assertIn('Files / entries',ui)
