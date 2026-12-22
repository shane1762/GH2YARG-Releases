"""YARG folder integrity checks and exact-hash recovery. Offline, standard library."""
from manifest_audio import audio_hashes
import configparser,hashlib,json,re,struct,os
from pathlib import Path
from audio_formats import inspect_mp3
from midi_tools import read,notes,drum_layout
AUDIO_EXT={'.ogg','.opus','.mp3','.wav','.flac','.m4a','.aac'}
PLAYABLE={'song','guitar','bass','rhythm','keys','drums','drums_1','drums_2','drums_3','drums_4','vocals','vocals_1','vocals_2','vocals_3'}
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024**2),b''):h.update(b)
    return h.hexdigest()
def ogg_table():
    out=[]
    for i in range(256):
        r=i<<24
        for _ in range(8):r=((r<<1)^0x04c11db7 if r&0x80000000 else r<<1)&0xffffffff
        out.append(r)
    return out
OGG_TABLE=ogg_table()
def ogg_crc(data):
    r=0;table=OGG_TABLE
    for b in data:r=((r<<8)&0xffffffff)^table[(r>>24)^b]
    return r
def ogg_check(path):
    streams={};pages=0;codecs=set()
    with path.open('rb') as f:
        while True:
            h=f.read(27)
            if not h:break
            if len(h)!=27 or h[:4]!=b'OggS' or h[4]!=0:raise ValueError(f'Invalid Ogg header at page {pages+1}')
            l=f.read(h[26])
            if len(l)!=h[26]:raise ValueError('Truncated Ogg segment table')
            body=f.read(sum(l))
            if len(body)!=sum(l):raise ValueError('Truncated Ogg page payload')
            crc=int.from_bytes(h[22:26],'little')
            if ogg_crc(h[:22]+b'\0'*4+h[26:]+l+body)!=crc:raise ValueError(f'Ogg CRC mismatch at page {pages+1}')
            serial,seq=struct.unpack_from('<II',h,14);flags=h[5]
            if serial in streams:
                prev,eos=streams[serial]
                if eos or seq!=(prev+1)&0xffffffff:raise ValueError('Invalid Ogg page sequence')
            elif not flags&2:raise ValueError('Ogg stream missing beginning-of-stream')
            else:
                if body.startswith(b'\x01vorbis'):codecs.add('Vorbis')
                elif body.startswith(b'OpusHead'):codecs.add('Opus')
                elif body.startswith(b'\x7fFLAC'):codecs.add('FLAC')
                else:raise ValueError('Unsupported Ogg identification packet')
            streams[serial]=(seq,bool(flags&4));pages+=1
    if not pages or not all(x[1] for x in streams.values()):raise ValueError('Empty Ogg or missing end-of-stream')
    return {'check':'page CRC, sequence and EOS','codec':', '.join(sorted(codecs)),'pages':pages}
def verify_audio(p):
    if p.stat().st_size==0:raise ValueError('Empty audio file')
    ext=p.suffix.lower()
    if ext in ('.ogg','.opus'):return ogg_check(p)
    if ext=='.mp3':
        data=p.read_bytes()
        if data.startswith(b'ID3'):
            if len(data)<10 or any(x&128 for x in data[6:10]):raise ValueError('Invalid ID3 header')
            n=0
            for x in data[6:10]:n=(n<<7)|x
            data=data[10+n+(10 if data[5]&16 and data[3]==4 else 0):]
        if len(data)>=128 and data[-128:-125]==b'TAG':data=data[:-128]
        return {'check':'MPEG frame headers and boundaries',**inspect_mp3(data)}
    if ext=='.wav':
        data=p.read_bytes()
        if len(data)<12 or data[:4]!=b'RIFF' or data[8:12]!=b'WAVE' or int.from_bytes(data[4:8],'little')+8!=len(data):raise ValueError('Invalid WAV RIFF length/header')
        pos=12;fmt=False;payload=False
        while pos+8<=len(data):
            kind=data[pos:pos+4];n=int.from_bytes(data[pos+4:pos+8],'little');pos+=8
            if pos+n>len(data):raise ValueError('Truncated WAV chunk')
            if kind==b'fmt ':fmt=n>=16
            if kind==b'data':payload=n>0
            pos+=n+(n&1)
        if not fmt or not payload or pos!=len(data):raise ValueError('Missing or malformed WAV chunks')
        import wave
        with wave.open(str(p),'rb') as w:
            channels,width,rate,frames=w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes()
            if not frames or not rate or len(w.readframes(frames))!=frames*channels*width:raise ValueError('Invalid WAV PCM data')
        return {'check':'RIFF structure and PCM frame count','codec':'WAV','channels':channels,'sample_rate':rate,'seconds':frames/rate}
    # No false corruption verdict for codecs not fully handled by this validator.
    with p.open('rb') as f:h=f.read(16)
    if ext=='.flac' and h[:4]!=b'fLaC':raise ValueError('Invalid FLAC signature')
    if ext=='.m4a' and h[4:8]!=b'ftyp':raise ValueError('Invalid M4A signature')
    if ext=='.aac' and not(h[:3]==b'ID3' or len(h)>1 and h[0]==255 and h[1]&240==240):raise ValueError('Invalid AAC signature')
    return {'check':'signature only; codec not fully validated','codec':ext[1:].upper(),'limited':True}
def metadata(path):
    raw=path.read_bytes();repairs=[]
    try:s=raw.decode('utf-8-sig')
    except UnicodeDecodeError:s=raw.decode('cp1252');repairs.append('Normalized Windows-1252 metadata to UTF-8')
    c=configparser.ConfigParser(interpolation=None,strict=True)
    try:c.read_string(s)
    except configparser.DuplicateOptionError:
        # Exact repeated keys are safe, conflicting values are not silently selected.
        section='';seen={}
        for line in s.splitlines():
            m=re.match(r'^\s*\[([^\]]+)\]',line)
            if m:section=m[1].casefold();continue
            m=re.match(r'^\s*([^;#=]+?)\s*=\s*(.*)$',line)
            if m:
                k=(section,m[1].strip().casefold());v=m[2].strip()
                if k in seen and seen[k]!=v:raise ValueError('Conflicting duplicate metadata key: '+k[1])
                seen[k]=v
        c=configparser.ConfigParser(interpolation=None,strict=False);c.read_string(s);repairs.append('Removed repeated identical metadata keys')
    if not c.has_section('song'):raise ValueError('Missing [song] metadata section')
    for k in ('artist','name'):
        if not c['song'].get(k,'').strip():raise ValueError('Missing required song metadata: '+k)
    return c,repairs
def expected_hashes(folder):
    # Organizer manifests take precedence, GH2YARG originals also supported.
    p=folder/'gh2yarg_organized.json'
    if p.is_file():
        m=json.loads(p.read_text(encoding='utf-8'));x=m['hashes']
    elif (folder/'gh2yarg_manifest.json').is_file():
        m=json.loads((folder/'gh2yarg_manifest.json').read_text(encoding='utf-8'))
        x={'notes.mid':m['midi_sha256'],'song.ini':m['ini_sha256'],**audio_hashes(m)}
    else:return {}
    for n,h in x.items():
        if Path(n).name!=n or '/' in n or '\\' in n or n in ('.','..') or not re.fullmatch('[0-9a-f]{64}',h):raise ValueError('Invalid manifest filename or hash')
    return x
def audit(folder):
    issues=[];warnings=[];audio={};repairs=[]
    def issue(code,file,detail):issues.append({'code':code,'file':file,'detail':str(detail)})
    try:c,repairs=metadata(folder/'song.ini')
    except Exception as e:c=None;issue('METADATA','song.ini',e)
    cfiles=[x for x in folder.iterdir() if x.is_file() and x.name.lower() in ('notes.mid','notes.chart')]
    if len(cfiles)!=1:issue('CHART','notes.mid/notes.chart','Expected exactly one chart; found '+str(len(cfiles)))
    elif cfiles[0].suffix.lower()=='.mid':
        try:
            _,tracks=read(cfiles[0])
            instrument_tracks=[t for t in tracks if t['name'].upper().startswith(('PART ','HARM')) or t['name'].upper()=='T1 GEMS']
            if not instrument_tracks:raise ValueError('No recognized instrument tracks')
            for t in instrument_tracks:notes(t['events'])
            if c is not None and drum_layout(tracks,c['song'])=='conflict':warnings.append('Conflicting drum layout metadata and chart markers; automatic remap withheld')
        except Exception as e:issue('CHART',cfiles[0].name,e)
    else:
        from quality import chart_inventory
        try:
            tracks=chart_inventory(cfiles[0])
            if not tracks:raise ValueError('No recognized chart instrument sections')
            warnings.append('Text chart: section inventory only; full syntax not validated')
        except Exception as e:issue('CHART',cfiles[0].name,e)
    for p in sorted(folder.iterdir()):
        if p.is_file() and p.suffix.lower() in AUDIO_EXT:
            try:
                info=verify_audio(p);audio[p.name]=info
                if info.get('limited'):warnings.append(p.name+': signature check only')
            except Exception as e:issue('AUDIO',p.name,e)
    if not any(Path(n).stem.lower() in PLAYABLE for n in audio):issue('AUDIO','song/stems','No validated playable audio stem')
    try:
        expected=expected_hashes(folder)
        for n,h in expected.items():
            p=folder/n
            if not p.is_file() or sha(p)!=h:issue('HASH',n,'Missing or differs from recorded SHA-256')
    except Exception as e:expected={};issue('MANIFEST','manifest',e)
    return {'issues':issues,'warnings':warnings,'audio':audio,'metadata_repairs':repairs,'expected':expected,'metadata':dict(c['song']) if c else {}}
