import tempfile, unittest, zipfile, json, struct, wave, io, os
from pathlib import Path
from unittest.mock import patch
from preflight_index import Index,key,can_replace
from batch_engine import batch
from test_v07 import fixture_song
from test_v09 import make_sng
from test_v24 import fsb, note, pak
from test_v23 import bank
from decoder_audio import recover_bank,layout
from fsb5 import wav_bytes
class V25(unittest.TestCase):
 def setUp(self):
    d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.r=Path(d.name)
 def source(self,p,title='Title'):
    p.mkdir(parents=True);(p/'song.ini').write_text('[SongInfo]\nartist=Band\ntitle='+title+'\nchecksum=track\n')
 def test_early_skip_before_preflight(self):
    src=self.r/'src';self.source(src,'T.i.t.l.e!');out=self.r/'out';fixture_song(out/'artist'/'song')
    with patch('batch_engine.source_info',side_effect=AssertionError('should not hash source')),patch('batch_engine.convert_song',side_effect=AssertionError('should not convert')):
        r=batch(src,out,workers=1)[0]
    self.assertTrue(r['already_in_library']);self.assertEqual(r['stage'],'duplicate_preflight')
 def test_archive_reads_only_ini_and_chart(self):
    p=self.r/'source';self.source(p);(p/'track_1.fsb.xen').write_bytes(b'never extracted')
    archive=self.r/'source.zip'
    with zipfile.ZipFile(archive,'w') as z:
        for f in p.iterdir():z.write(f,'Song/'+f.name)
    out=self.r/'out';fixture_song(out/'artist'/'song')
    from archive_scan import extract_members as actual
    def guard(a,rows,dst):
        self.assertTrue(all(not x['path'].endswith('.fsb.xen') for x in rows));return actual(a,rows,dst)
    with patch('preflight_index.extract_members',side_effect=guard),patch('batch_engine.extract_members',side_effect=AssertionError('should skip entire archive subtree')):
        r=batch(archive,out,workers=1)[0]
    self.assertTrue(r['already_in_library'])
 def test_cache_invalidates_modified_moved_deleted(self):
    root=self.r/'out';p=root/'song';fixture_song(p)
    with Index(root) as ix:self.assertEqual(ix.match(key('Band','Title'))[0],p)
    with patch('song_audit.audit',side_effect=AssertionError('cache should avoid re-audit')):
        with Index(root) as ix:self.assertEqual(ix.match(key('Band','Title'))[0],p);self.assertGreater(ix.hits,0)
    (p/'song.wav').write_bytes(b'bad')
    with Index(root) as ix:self.assertIsNone(ix.match(key('Band','Title'))[0])
    fixture_song(p);other=root/'moved';p.rename(other)
    with Index(root) as ix:self.assertEqual(ix.match(key('Band','Title'))[0],other)
    import shutil;shutil.rmtree(other)
    with Index(root) as ix:self.assertIsNone(ix.match(key('Band','Title'))[0])
 def test_sng_and_stored_zip(self):
    song=self.r/'song';fixture_song(song);root=self.r/'out';root.mkdir()
    z=root/'stored.zip'
    with zipfile.ZipFile(z,'w') as ar:
        for f in song.iterdir():ar.write(f,f.name)
    with Index(root) as ix:
        self.assertIsNone(ix.match(key('Band','Title'))[0]);self.assertEqual(ix.stored_archives(key('Band','Title')),[str(z)])
    p=root/'stored.sng';make_sng(p,song)
    with Index(root) as ix:self.assertEqual(ix.match(key('Band','Title'))[0],p)
 def test_different_drum_layout_review(self):
    src=self.r/'src';self.source(src);out=self.r/'out';p=out/'song';fixture_song(p)
    ini=p/'song.ini';ini.write_text(ini.read_text().replace('True','False'))
    r=batch(src,out,workers=1)[0]
    self.assertFalse(r.get('already_in_library',False)) # four-lane never suppresses incoming five-lane
 def test_coverage_compare_and_undo(self):
    from library_ops import Vault
    from batch_engine import verify_existing
    root=self.r/'out';p=root/'song';fixture_song(p,'Song')
    # Build verified complete nine-stem song with actual chart conversion.
    src=self.r/'src';from test_v24 import V24
    V24.src(self,src,'Song')
    with patch('library_ops.running',return_value=False):
        # Vault default function bound at definition time, use explicit mocked process check.
        from library_ops import Vault as RealVault
        with patch('library_ops.Vault',side_effect=lambda root:RealVault(root,check=lambda:False)):
            r=batch(src,root,workers=1,replace_incomplete=True)[0]
    self.assertEqual(r['status'],'warning',r)
    self.assertTrue(verify_existing(p,r['fingerprint']))
    v=Vault(root,check=lambda:False);rows=v.history();self.assertEqual(len(rows),1)
    v.undo(rows[0]['id']);self.assertFalse((p/'vocals.wav').exists())
 def test_alternate_codec_routes_and_ambiguity(self):
    for codec in (7,10,12,15,16):
        raw=fsb([('song',1,64,bytes(36))],codec=codec)
        with patch('decoder_audio.decode',return_value=wav_bytes(bytes(128),48000,1,2)) as dec:
            out,info=recover_bank(raw,['song','crowd']);self.assertEqual(set(out),{'song'});self.assertEqual(info['extension'],'wav');dec.assert_called_once()
    with self.assertRaises(ValueError):layout(fsb([('mix',4,64,bytes(36))],codec=10),['song','crowd'])
    with self.assertRaises(ValueError):layout(fsb([('song',1,64,bytes(36))],codec=61),['song','crowd'])
 def test_fsb4_alternate_ima(self):
    raw=bank([('song',1,bytes(36),64,48000,0x00400000)])
    kind,*_=layout(raw,['song','crowd']);self.assertEqual(kind,'IMA ADPCM')
 @unittest.skipUnless(os.name=='nt' or os.environ.get('GH2YARG_TEST_VGMSTREAM'),'requires real platform decoder')
 def test_real_vgmstream_ima(self):
    exe=os.environ.get('GH2YARG_TEST_VGMSTREAM')
    with patch('decoder_audio.executable',return_value=Path(exe)) if exe else __import__('contextlib').nullcontext():
        # One valid mono Xbox IMA ADPCM block: nonzero predictor, zero deltas.
        raw=fsb([('song',1,64,struct.pack('<hBB',1000,0,0)+bytes(32))],codec=7)
        out,info=recover_bank(raw,['song','crowd'])
    with wave.open(io.BytesIO(out['song']),'rb') as w:
        self.assertEqual(w.getnframes(),64);self.assertEqual(w.getframerate(),48000)
        self.assertEqual(struct.unpack('<h',w.readframes(1))[0],1000)
 def test_best_all_with_preference_and_undo(self):
    from native_catalog import build,suggestions,manage
    from batch_engine import atomic_json
    from test_v07 import fixture_midi
    import shutil
    root=self.r/'lib';a=root/'a';b=root/'b';fixture_song(a);shutil.copytree(a,b)
    fixture_midi(b/'notes.mid',pads=(97,98,99,100));ini=b/'song.ini';ini.write_text(ini.read_text().replace('True','False'))
    snap=self.r/'snapshot.json';home=self.r/'home';mon=self.r/'monitor';health=mon/'health';health.mkdir(parents=True)
    doc=build(root,home,health,snap,'duplicates')
    self.assertFalse(suggestions(doc)['groups'])
    self.assertFalse(suggestions(doc,'any',best=True)['groups']) # equal coverage, distinct arrangements
    self.assertFalse(suggestions(doc,'gh',best=True)['groups']) # preserve both
    c=root/'c';shutil.copytree(a,c)
    doc=build(root,home,health,snap,'duplicates');plan=suggestions(doc,'gh',best=True);self.assertEqual(len(plan['groups']),1);self.assertEqual(plan['groups'][0]['preferred'],str(a))
    selection=self.r/'selection.json';atomic_json(selection,plan)
    r=manage(root,mon,'archive',snap,selection,home=home,check=lambda:False)
    self.assertEqual(r['results'][0]['status'],'archived');self.assertFalse(c.exists());self.assertTrue(a.exists());self.assertTrue(b.exists())
    manage(root,mon,'undo',ident=r['results'][0]['id'],home=home,check=lambda:False);self.assertTrue(c.exists());self.assertTrue(b.exists())
