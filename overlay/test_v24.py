import json,struct,tempfile,unittest,wave,zipfile
from pathlib import Path
from unittest.mock import patch
from gh2yarg import qbkey,pak_entries,read_qb,convert_chart,convert_song
from fsb5 import recover_bank
from validate import compare_source,check_song
from batch_engine import batch,verify_existing
from test_v21 import Complete,audio
from song_audit import audit
from test_v23 import frame,chunk
def fsb(rows,codec=2,flags=0):
    # (label, channels, sample count, interleaved payload)
    headers=[];data=bytearray();names=bytearray(4*len(rows))
    for i,(label,ch,n,raw) in enumerate(rows):
        data.extend(bytes((-len(data))%32));off=len(data)//32
        mode=(n<<34)|(off<<7)|(9<<1)
        if ch in (1,2,6,8):mode|=(1,2,6,8).index(ch)<<5;extra=b''
        else:mode|=1;extra=struct.pack('<I',1<<25|1<<1)+bytes([ch])
        headers.append(struct.pack('<Q',mode)+extra);data.extend(raw)
        struct.pack_into('<I',names,i*4,len(names));names.extend(label.encode()+b'\0')
    base=bytearray(60);base[:4]=b'FSB5'
    struct.pack_into('<6I',base,4,1,len(rows),sum(map(len,headers)),len(names),len(data),codec);struct.pack_into('<I',base,32,flags)
    return bytes(base)+b''.join(headers)+names+data
def note(key='track',game=0x40a000d2):
    rows=[]
    def add(name,typ,size,payload):rows.append(struct.pack('>4I',qbkey(name),len(payload)//size,qbkey(typ),size)+payload)
    add('fretbar','gh5_fretbar_note',4,struct.pack('>5I',0,500,1000,1500,2000))
    add('timesig','gh5_timesig_note',6,struct.pack('>IBB',0,4,4))
    for inst in ('guitar','bass','drums'):
        for diff in ('easy','medium','hard','expert'):
            add(inst+diff+'instrument','gh5_instrument_note',8,struct.pack('>IHBB',500,100,1,0))
    add('vocals','gh5_vocal_note',7,struct.pack('>IHB',500,100,60))
    add('vocalphrase','gh5_vocal_phrase',4,struct.pack('>2I',0,1000))
    add('vocallyrics','gh5_vocal_lyric',36,struct.pack('>I',500)+b'la'+bytes(30))
    return struct.pack('>4I',game,qbkey(key),len(rows),qbkey('note'))+bytes(12)+b''.join(rows)
def pak(data):
    return struct.pack('>8I',qbkey('.note'),64,len(data),0,qbkey('songs/track.note'),0,0,0)+struct.pack('>8I',0x2cb3ef3b,0,0,0,0,0,0,0),data
class V24(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.r=Path(t.name)
 def test_pcm16_endian_and_different_stems(self):
    raw=struct.pack('>4h',1,2,3,4)*16
    stems,_=recover_bank(fsb([('mix',4,16,raw)],flags=1),['guitar','bass'])
    for name,expected in [('guitar',(1,2)),('bass',(3,4))]:
        p=self.r/(name+'.wav');p.write_bytes(stems[name])
        with wave.open(str(p),'rb') as w:self.assertEqual(w.readframes(1),struct.pack('<2h',*expected))
 def test_pcm8_odd_wave_padding(self):
    stems,_=recover_bank(fsb([('song',1,3,b'abc')],codec=1),['song','crowd'])
    p=self.r/'song.wav';p.write_bytes(stems['song'])
    from song_audit import verify_audio
    self.assertEqual(verify_audio(p)['channels'],1)
 def test_named_samples_and_bad_codec(self):
    rows=[('guitar',1,16,bytes(32)),('bass',2,16,bytes(64))]
    self.assertEqual(set(recover_bank(fsb(rows),['guitar','bass'])[0]),{'guitar','bass'})
    with self.assertRaises(ValueError):recover_bank(fsb(rows,codec=15),['guitar','bass'])
 def test_mpeg(self):
    raw=frame()*3;s,_=recover_bank(fsb([('song',2,3456,raw)],codec=11),['song','crowd']);self.assertEqual(s['song'],raw)
 def test_note_both_versions_and_split(self):
    p=self.r/'track_song.pak.xen';c=self.r/'track_song.pab.xen'
    for game in (0x40a000d2,0x40c001a3):
        h,b=pak(note(game=game));p.write_bytes(h);c.write_bytes(chunk(b))
        q=read_qb(p,'track');out=self.r/'notes.mid';stats=convert_chart(q,out)
        self.assertEqual(stats['VOCALS']['pitched_notes'],1);self.assertEqual(compare_source(q,out)['onsets_compared'],13)
        c.unlink();self.assertRaises(ValueError,pak_entries,p)
 def test_bad_note_lengths(self):
    h,b=pak(note()[:-1]);p=self.r/'track_song.pak.xen';p.write_bytes(h+b)
    with self.assertRaises(ValueError):read_qb(p,'track')
 def src(self,root,title='Song'):
    root.mkdir(parents=True);ini=root/'song.ini';ini.write_text('[SongInfo]\nchecksum=track\nartist=Band\ntitle='+title+'\n')
    h,b=pak(note());(root/'track_song.pak.xen').write_bytes(h);(root/'track_song.pab.xen').write_bytes(b)
    for i,ch in [(1,8),(2,6),(3,4)]:
        (root/f'track_{i}.fsb.xen').write_bytes(fsb([('mix',ch,48000*2,bytes(48000*2*ch*2))]))
    return ini
 def test_full_real_pipeline_synthetic_assets(self):
    src=self.r/'src';self.src(src);dst=self.r/'out'
    results=batch(src,dst,workers=1);self.assertEqual(results[0]['status'],'warning',results)
    out=Path(results[0]['output']);self.assertEqual(len(check_song(out)['audio']),9)
    self.assertTrue(verify_existing(out,results[0]['fingerprint']));self.assertFalse(audit(out)['issues'])
    (out/'guitar.wav').write_bytes(b'damaged');self.assertFalse(verify_existing(out,results[0]['fingerprint']))
 def test_retry_excludes_previously_successful(self):
    src=self.r/'src';self.src(src/'good','Good');self.src(src/'bad','Bad')
    broken=src/'bad'/'track_song.pab.xen';saved=broken.read_bytes().replace(b'la'+bytes(30),b'lo'+bytes(30));broken.unlink()
    dst=self.r/'out';results=batch(src,dst,workers=1);self.assertEqual(sorted(r['status'] for r in results),['failed','warning'])
    old=json.loads((dst/'_GH2YARG/latest_report.json').read_text())['report'];before=Path(old).read_bytes()
    broken.write_bytes(saved);retry=batch(src,dst,workers=1,retry_report=old)
    self.assertEqual(len(retry),1);self.assertEqual(retry[0]['status'],'warning');self.assertEqual(Path(old).read_bytes(),before)
 def test_damaged_vocals_held(self):
    class Broken(Complete):
        def get(self,k,required=True):
            if k=='song_vocals':return [500,100,60,900]
            if k=='vocals_phrases':return [0,0,1000]
            return super().get(k,required)
    q=Broken();p=self.r/'notes.mid';stats=convert_chart(q,p,recover_partial=True)
    self.assertEqual(len(stats['review_reasons']),3);self.assertEqual(compare_source(q,p,True)['onsets_compared'],4)
