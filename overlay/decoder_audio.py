"""Offline fallback via pinned bundled vgmstream. Validate bank and decoded WAV independently."""
import os, shutil, subprocess, tempfile, wave
from pathlib import Path
from fsb_variants import role
from fsb5 import wav_bytes
ROOT=Path(__file__).resolve().parent
CODECS={5:'PCM float',6:'DSP ADPCM',7:'IMA ADPCM',8:'VAG',9:'HEVAG',10:'XMA',12:'CELT',13:'ATRAC9',14:'xWMA',15:'Vorbis',16:'FADPCM',17:'Opus'}
OLD_FLAGS={0x00400000:'IMA ADPCM',0x00800000:'VAG',0x01000000:'XMA',0x02000000:'DSP ADPCM',0x08000000:'CELT'}
LIMIT=512*1024**2
def executable():
    p=ROOT/'tools'/'vgmstream'/'vgmstream-cli.exe'
    if not p.is_file():raise ValueError('Bundled vgmstream decoder unavailable')
    return p

def run_decoder(args):
    exe=executable()
    flags={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
    try:p=subprocess.run([str(exe),*map(str,args)],cwd=str(exe.parent),capture_output=True,timeout=180,**flags)
    except subprocess.TimeoutExpired as e:raise ValueError('Alternate decoder timed out') from e
    if p.returncode:raise ValueError('vgmstream rejected bank: '+(p.stderr or p.stdout).decode('utf-8',errors='replace')[-400:])
def decode(bank,subsong,frames,rate,channels,pair=None):
    output=bank.parent/'decoded.wav';output.unlink(missing_ok=True)
    args=['-i','-s',subsong,'-W',1]
    if pair is not None:args+=['-2',pair]
    run_decoder(args+['-o',output,bank])
    if not output.is_file() or output.stat().st_size>frames*channels*2+65536:raise ValueError('Decoded WAV exceeds declared frame size')
    with wave.open(str(output),'rb') as w:
        if w.getnchannels()!=channels or w.getsampwidth()!=2 or w.getframerate()!=rate or w.getnframes()!=frames:raise ValueError('Decoded WAV does not match declared rate, channels and sample count')
        pcm=w.readframes(frames)
    if len(pcm)!=frames*channels*2:raise ValueError('Truncated decoded WAV')
    return wav_bytes(pcm,rate,channels,2)
def layout(data,names):
    if data[:4]==b'FSB5':
        from fsb5 import parse
        codec,flags,rows=parse(data,allow_decoder_metadata=True)
        if codec not in CODECS:raise ValueError('Not an approved alternate FSB5 codec')
        kind=CODECS[codec];entries=[(label,n,r,ch) for label,n,r,ch,_ in rows]
        # Only codecs with simple channel-pair layouts may be split by position.
        positional=codec in (5,6,7,12,16)
    else:
        from fsb_variants import samples
        _,flags,rows=samples(data,require_mpeg=False)
        kinds=[]
        for label,n,r,ch,mode,raw in rows:
            matching=[v for k,v in OLD_FLAGS.items() if mode&k]
            if mode&0x200 or len(matching)>1:raise ValueError('Ambiguous or MPEG FSB3/4 mode')
            if not matching:
                if not (mode&0x18) or mode&0x06000000:raise ValueError('Unknown FSB3/4 codec')
                matching=['PCM']
            kinds+=matching
        if len(set(kinds))!=1:raise ValueError('Mixed FSB3/4 codecs')
        kind=kinds[0];entries=[(label,n,r,ch) for label,n,r,ch,_,_ in rows]
        positional=kind in ('PCM','IMA ADPCM','DSP ADPCM','CELT') and not rows[0][4]&0x400
    plan=[];reason=None
    for i,(label,frames,rate,ch) in enumerate(entries,1):
        if frames*ch*2>LIMIT or frames/rate>3600:raise ValueError('Decoded stream exceeds resource limits')
        if len(entries)==1 and ch==2*len(names) and positional:
            plan.extend((name,i,frames,rate,2,j) for j,name in enumerate(names))
        elif ch in (1,2):
            target=role(label,names)
            if target is None and len(entries)==1 and list(names)==['song','crowd']:
                target='bank3_unassigned';reason='Single unidentified backing/crowd stream; review required'
            if not target or any(target==x[0] for x in plan):raise ValueError('Unidentified or conflicting alternate codec stem: '+label)
            plan.append((target,i,frames,rate,ch,None))
        else:raise ValueError('Multichannel codec has no verified stem ordering: '+kind)
    covered={x[0] for x in plan}
    if covered!=set(names):
        if list(names)==['song','crowd'] and covered in ({'song'},{'crowd'},{'bank3_unassigned'}):
            if 'song' not in covered:reason=reason or 'Backing audio missing'
        else:raise ValueError('Alternate codec stem coverage incomplete')
    durations={name:frames/rate for name,_,frames,rate,_,_ in plan}
    if max(durations.values())-min(durations.values())>.001:raise ValueError('Unequal alternate codec stem durations')
    return kind,plan,durations,reason
def recover_bank(data,names):
    kind,plan,durations,reason=layout(data,names)
    expected=sum(n*ch*2 for _,_,n,_,ch,_ in plan)
    if expected>LIMIT:raise ValueError('Decoded bank exceeds resource limits')
    found={}
    with tempfile.TemporaryDirectory(prefix='gh2yarg-decoder-') as t:
        root=Path(t)
        if shutil.disk_usage(root).free<len(data)+expected+32*1024**2:raise ValueError('Insufficient space for decoded bank')
        bank=root/'bank.fsb';bank.write_bytes(data)
        for name,i,n,r,ch,pair in plan:found[name]=decode(bank,i,n,r,ch,pair)
    return found,{'durations':durations,'review_reason':reason,'warning':f'{kind} extracted via bundled vgmstream as PCM16 WAV','extension':'wav'}
