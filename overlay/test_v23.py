import json,struct,tempfile,unittest,zipfile,zlib
from pathlib import Path
from unittest.mock import patch
from gh2yarg import unpack_chnk,pak_entries,QB,qbkey,convert_chart,extract_bank,convert_song
from fsb_variants import recover_bank
from audio_formats import header,inspect_mp3
from test_v21 import Complete,audio
from batch_engine import verify_existing
from validate import check_song
def frame(h=b'\xff\xfb\x94\x00'):
 n=header(h)[0];return h+bytes(n-len(h))
def bank(entries,kind=4,flags=0):
 # entries: sample label, channels, raw MPEG data, number of samples, rate, mode
 base=bytearray(48 if kind==4 else 24);base[:4]=f'FSB{kind}'.encode()
 length=80 if kind==4 else 64;hs=[];payload=[]
 for label,ch,data,ns,rate,mode in entries:
    h=bytearray(length);struct.pack_into('<H',h,0,length);h[2:2+len(label)]=label.encode()
    struct.pack_into('<II',h,32,ns,len(data));struct.pack_into('<II',h,48,mode,rate);struct.pack_into('<H',h,62,ch)
    hs.append(h);payload.append(data)
 struct.pack_into('<5I',base,4,len(entries),sum(map(len,hs)),sum(map(len,payload)),0x40000 if kind==4 else 0x30000,flags)
 return bytes(base)+b''.join(hs)+b''.join(payload)
def entry(name,ch,raw,frames=3,rate=48000,mode=0x200):return name,ch,raw,frames*1152,rate,mode
def chunk(data,offset=0,nxt=0xffffffff):
 c=zlib.compressobj(wbits=-15);b=c.compress(data)+c.flush()
 if nxt is None:nxt=28+len(b)
 return b'CHNK'+struct.pack('>6I',28,len(b),nxt,0,len(data),offset)+b
class V23(unittest.TestCase):
 def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.r=Path(t.name)
 def test_chnk_two_chunks(self):
    self.assertEqual(unpack_chnk(chunk(b'abc',nxt=None)+chunk(b'def',3)),b'abcdef')
 def test_chnk_bad_offsets_and_size(self):
    with self.assertRaises(ValueError):unpack_chnk(chunk(b'abc',1))
    with self.assertRaises(ValueError):unpack_chnk(chunk(b'abc'),limit=2)
    with self.assertRaises(ValueError):unpack_chnk(chunk(b'abc')[:-1])
 def test_compressed_pak(self):
    h=struct.pack('>8I',123,64,4,0,456,0,0,0);end=struct.pack('>8I',0x2cb3ef3b,0,0,0,0,0,0,0)
    p=self.r/'song.pak';p.write_bytes(chunk(h+end+b'test'));self.assertEqual(pak_entries(p),{456:b'test'})
 def test_key_string_marker_resolves(self):
    b=bytearray(64);struct.pack_into('>II',b,8,0x100,16)
    struct.pack_into('>4I',b,16,0x10100,0,123,32)
    struct.pack_into('>4I',b,32,0x11a00,0,99,0)
    self.assertEqual(QB(b,'test',{99:'Verse'}).record(8),[123,'Verse'])
 def test_partial_text_records_preserve_valid(self):
    b=bytearray(180);struct.pack_into('>II',b,0,0x200c00,qbkey('test_guitar_markers'));struct.pack_into('>I',b,12,20)
    struct.pack_into('>III',b,20,0x10a00,2,32);struct.pack_into('>II',b,32,40,100)
    for a,key in [(40,1),(100,2)]:
        struct.pack_into('>II',b,a,0x100,a+8)
        struct.pack_into('>4I',b,a+8,0x10100,0,a*10,a+24)
        struct.pack_into('>4I',b,a+24,0x11a00,0,key,0)
    self.assertEqual(QB(bytes(b),'test',{1:'Verse'}).text_rows('guitar_markers'),([(400,'Verse')],1))
 def test_fsb3_interleaved(self):
    f=frame();raw=bank([entry('guitar',4,(f+f)*3)],kind=3)
    stems,info=recover_bank(raw,['guitar','bass']);self.assertEqual(stems['bass'],f*3);self.assertIn('FSB3',info['warning'])
 def test_fsb_mpeg_padded_mixed_bitrate(self):
    a=frame(b'\xff\xfb\x90\x00');b=frame(b'\xff\xfb\xb0\x00')
    def pad(f):return f+bytes((-len(f))%16)
    raw=bank([entry('guitar',4,(pad(a)+pad(b))*3,rate=44100)],flags=0x20)
    stems,_=recover_bank(raw,['guitar','bass']);self.assertEqual(stems['guitar'],a*3);self.assertEqual(stems['bass'],b*3)
 def test_fsb_bad_padding_rejected(self):
    a=frame(b'\xff\xfb\x90\x00');pad=bytes((-len(a))%16);raw=bank([entry('guitar',4,(a+b'\x01'+pad[1:]+a+pad)*3,rate=44100)],flags=0x20)
    with self.assertRaises(ValueError):recover_bank(raw,['guitar','bass'])
 def test_named_mono_and_stereo(self):
    mono=frame(b'\xff\xfb\x94\xc0');stereo=frame()
    raw=bank([entry('dlc3_bass.wav',1,mono*3),entry('dlc3_guitar.wav',2,stereo*3)])
    stems,_=recover_bank(raw,['guitar','bass']);self.assertEqual(inspect_mp3(stems['bass'])['channels'],1);self.assertEqual(stems['guitar'],stereo*3)
 def test_all_mono_interleaved(self):
    mono=frame(b'\xff\xfb\x94\xc0')
    stems,_=recover_bank(bank([entry('guitar',2,mono*6,mode=0x600)]),['guitar','bass'])
    self.assertEqual(stems['guitar'],mono*3)
 def test_single_bank3_backing_crowd_unknown(self):
    f=frame()
    for label,key,held in [('x_song.wav','song',False),('x_crowd.wav','crowd',True),('x_mix.wav','bank3_unassigned',True)]:
        stems,d=recover_bank(bank([entry(label,2,f*3)]),['song','crowd'])
        self.assertEqual(set(stems),{key});self.assertEqual(bool(d['review_reason']),held)
 def test_unknown_codec_and_ambiguous_samples_rejected(self):
    f=frame()
    for raw in [bank([entry('x_song.wav',2,f*3,mode=0)]),bank([entry('x_guitar.wav',2,f*3),entry('y_guitar.wav',2,f*3)])]:
        with self.assertRaises(ValueError):recover_bank(raw,['guitar','bass'])
 def test_optional_crowd_manifest_and_integrity(self):
    src=self.r/'source';src.mkdir();(src/'song.ini').write_text('[SongInfo]\nchecksum=track\nartist=Band\ntitle=Title\n');(src/'track_song.pak.xen').write_bytes(b'chart')
    for i in (1,2): (src/f'track_{i}.fsb.xen').write_bytes(b'bank')
    raw=frame()*100;(src/'track_3.fsb.xen').write_bytes(bank([entry('track_song.wav',2,raw,frames=100)]))
    def routed(p,names,out,warnings=None):
        return extract_bank(p,names,out,warnings) if str(p).endswith('_3.fsb.xen') else audio(p,names,out,warnings)
    with patch('gh2yarg.read_qb',return_value=Complete()),patch('gh2yarg.extract_bank',side_effect=routed):
        stats,out=convert_song(src/'song.ini',self.r/'out',hold_dir=self.r/'held',recover_partial=True,fingerprint='test')
    self.assertTrue(out.is_dir());self.assertFalse((out/'crowd.mp3').exists());self.assertTrue(verify_existing(out,'test'));self.assertEqual(len(check_song(out)['audio']),8)
