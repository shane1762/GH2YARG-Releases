import tempfile,unittest,zipfile,json
from pathlib import Path
from unittest.mock import patch
from gh2yarg import convert_chart,convert_song,source_metadata
from validate import compare_source
from batch_engine import batch,index_titles,title_key
from test_v20 import Chart
from test_v07 import fixture_song
from monitor import import_item,snapshot_signature
class Complete(Chart):
 def __init__(self,missing=False,lyrics_bad=False):
    self.missing=missing;self.lyrics_bad=lyrics_bad
 def get(self,key,required=True):
    if key=='fretbars':return [0,500,1000,1500,2000]
    if key=='timesig':return [[0,4,4]]
    if key in ('song_expert','song_rhythm_expert','song_drum_expert'):
        if key=='song_drum_expert' and self.missing:
            if required:raise ValueError('Missing QB section '+key)
            return []
        return [500,0x10064]
    if key=='song_vocals':return [500,100,60]
    if key=='lyrics':
        if self.lyrics_bad:raise KeyError('unreadable')
        return [(500,'la')]
    if key=='vocals_phrases':return [0,0,1000,0]
    return []
def audio(p,names,out,warnings=None):
    # Structurally valid synthetic stereo MPEG frames; no actual song audio.
    frame=b'\xff\xfb\x94\x00'+bytes(380)
    for n in names:(out/(n+'.mp3')).write_bytes(frame*100)
    return 2.4
class V21(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.r=Path(t.name)
 def src(self,folder,name='Title',artist='Band',valid=True):
    folder.mkdir(parents=True)
    ini=folder/'song.ini';ini.write_text(f'[SongInfo]\nTitle={name}\nArtist={artist}\nChecksum=track\n')
    if valid:
        (folder/'track_song.pak.xen').write_bytes(b'chart'+folder.name.encode())
        for i in range(1,4):(folder/f'track_{i}.fsb.xen').write_bytes(b'bank'+bytes([i]))
    return ini
 def test_missing_phrase_recovery_preserves_onsets(self):
    q=Chart([500,100,60]);p=self.r/'notes.mid';d=convert_chart(q,p,recover_partial=True)
    self.assertTrue(any('phrase' in x for x in d['review_reasons']));self.assertEqual(compare_source(q,p,True)['onsets_compared'],2)
 def test_complete_chart_bytes_unchanged(self):
    q=Complete();a=self.r/'a.mid';b=self.r/'b.mid'
    self.assertEqual(convert_chart(q,a),convert_chart(q,b,recover_partial=True));self.assertEqual(a.read_bytes(),b.read_bytes())
 def test_review_archive_contains_preserved_instruments(self):
    ini=self.src(self.r/'src');out=self.r/'out'
    with patch('gh2yarg.read_qb',return_value=Complete(missing=True)),patch('gh2yarg.extract_bank',side_effect=audio):
        stats,p=convert_song(ini,out,hold_dir=out/'_GH2YARG'/'held',recover_partial=True)
    self.assertEqual(stats['_held']['missing_instruments'],['DRUMS']);self.assertFalse(list(out.rglob('song.ini')))
    with zipfile.ZipFile(p) as z:
        self.assertIsNone(z.testzip());self.assertIn('notes.mid',z.namelist())
        self.assertEqual(json.loads(z.read('validation_report.json'))['tracks']['VOCALS']['notes'],1)
 def test_existing_name_excludes_even_missing_source(self):
    self.src(self.r/'src',name=' title ',artist='BAND',valid=False);out=self.r/'out';fixture_song(out/'nested'/'song')
    before=(out/'nested'/'song'/'notes.mid').read_bytes()
    r=batch(self.r/'src',out,workers=1)[0];self.assertEqual(r['status'],'excluded')
    self.assertEqual((out/'nested'/'song'/'notes.mid').read_bytes(),before)
    self.assertNotEqual(title_key('Other','Title'),title_key('Band','Title'))
 def test_corrupt_existing_not_excluded(self):
    self.src(self.r/'src',valid=False);out=self.r/'out';fixture_song(out/'song');(out/'song'/'notes.mid').write_bytes(b'bad')
    self.assertEqual(batch(self.r/'src',out,workers=1)[0]['status'],'failed')
 def test_complete_version_wins_over_held_and_excludes_other(self):
    src=self.r/'src';self.src(src/'a');self.src(src/'b');self.src(src/'c');out=self.r/'out'
    def read(p,key):return Complete(missing=p.parent.name=='a')
    with patch('gh2yarg.read_qb',side_effect=read),patch('gh2yarg.extract_bank',side_effect=audio):
        rows=batch(src,out,workers=1)
    self.assertEqual(sorted(x['status'] for x in rows),['converted','excluded','excluded'])
    self.assertEqual(len(list(out.rglob('song.ini'))),1)
    self.assertEqual(len(list((out/'_GH2YARG').rglob('*.zip'))),1)
 def test_two_artists_same_name_both_added(self):
    src=self.r/'src';self.src(src/'a');self.src(src/'b',artist='Other');out=self.r/'out'
    with patch('gh2yarg.read_qb',return_value=Complete()),patch('gh2yarg.extract_bank',side_effect=audio):
        rows=batch(src,out,workers=2)
    self.assertEqual([x['status'] for x in rows],['converted','converted'])
 def test_duplicate_game_only_ini(self):
    p=self.src(self.r/'src',valid=False);p.write_text(p.read_text()+'ModernStrobes=0\nModernStrobes=1\n')
    c,r=source_metadata(p);self.assertEqual(c['SongInfo']['title'],'Title');self.assertTrue(r)
    p.write_text(p.read_text()+'Title=Wrong\n')
    with self.assertRaises(Exception):source_metadata(p)
 def test_monitor_hold_no_publish(self):
    src=self.r/'src';self.src(src);out=self.r/'out';sig,ok,_=snapshot_signature(src,'folder');self.assertTrue(ok)
    with patch('gh2yarg.read_qb',return_value=Complete(lyrics_bad=True)),patch('gh2yarg.extract_bank',side_effect=audio):
        r=import_item(src,'folder',sig,{'output':str(out),'group':'flat','drums':'keep'})
    self.assertEqual(r['results'][0]['status'],'held');self.assertFalse(list(out.rglob('song.ini')))
