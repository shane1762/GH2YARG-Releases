import tempfile,unittest,struct
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from gh2yarg import convert_chart,select_chart
from validate import compare_source
class Chart:
 def __init__(self,voice=None,markers=None):
    self.voice=voice or [];self.markers=markers
 def get(self,key,required=True):
    if key=='fretbars':return [0,500,1000,1500,2000]
    if key=='timesig':return [[0,4,4]]
    if key=='song_expert':return [500,0x10064]
    if key=='song_vocals':return self.voice
    if key=='lyrics':return []
    if key=='guitar_markers' and self.markers:raise ValueError('Unsupported struct type 0x11a00')
    return []
class V20(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
 def test_no_vocals_instrumental_keeps_chart(self):
    q=Chart();p=self.root/'notes.mid';d=convert_chart(q,p)
    self.assertEqual(d['VOCALS']['pitched_notes'],0);self.assertEqual(d['VOCALS']['phrases'],0)
    self.assertIn('no authored vocal',d['chart_warnings'][0]);self.assertGreater(compare_source(q,p)['onsets_compared'],0)
 def test_missing_phrases_with_vocal_notes_still_fails(self):
    with self.assertRaisesRegex(ValueError,'authored vocal notes'):convert_chart(Chart([500,100,60]),self.root/'notes.mid')
 def test_optional_marker_failure_does_not_remove_notes(self):
    q=Chart(markers=True);p=self.root/'notes.mid';d=convert_chart(q,p)
    self.assertTrue(any('section labels' in x for x in d['chart_warnings']));self.assertGreater(compare_source(q,p)['onsets_compared'],0)
 def test_select_unique_checksum(self):
    a=self.root/'track_song.pak.xen';b=self.root/'other_song.pak.xen';a.write_bytes(b'a');b.write_bytes(b'b')
    with patch('gh2yarg.read_qb',return_value=SimpleNamespace(name='track')):
        self.assertEqual(select_chart([a,b],'track'),a)
    with patch('gh2yarg.read_qb',return_value=SimpleNamespace(name='other')):
        with self.assertRaises(ValueError):select_chart([a,b],'track')
    with self.assertRaisesRegex(ValueError,'Ambiguous'):select_chart([a,b],'unknown')
 def test_duplicate_exact_chart_and_pak_extension(self):
    a=self.root/'track_song.pak';b=self.root/'atrack_song.pak.xen';a.write_bytes(b'x');b.write_bytes(b'x')
    self.assertIn(select_chart([a,b],'track'),[a,b]);b.write_bytes(b'y')
    with self.assertRaisesRegex(ValueError,'Ambiguous'):select_chart([a,b],'track')
 def test_ico_resource(self):
    p=Path(__file__).parent/'GH2YARG.ico';r=p.read_bytes();reserved,typ,count=struct.unpack_from('<HHH',r)
    self.assertEqual((reserved,typ),(0,1));self.assertGreaterEqual(count,4)
    for name in ('Launcher.ps1','Tray.ps1','Monitor.ps1','Maintenance.ps1','InstallShortcut.ps1','UpgradeTray.ps1'):
        self.assertIn('GH2YARG.ico',(p.parent/name).read_text(encoding='utf-8-sig'))
