"""Checked MPEG-only FSB3/4 variants; no transcoding or guessed stem assignments."""
import struct,re
from audio_formats import header,inspect_mp3
ROLES={'guitar':('guitar','guitarlead','leadguitar'),'bass':('bass','bassguitar','rhythm'),'vocals':('vocals','vocal','vocallead'),
       'song':('song','backing','backingtrack','backing_track','music'),'crowd':('crowd',),
       **{f'drums_{i}':(f'drums_{i}',f'drum_{i}',f'drums{i}',f'drum{i}') for i in range(1,5)}}
def role(name,expected):
    stem=name.lower().rsplit('.',1)[0]
    found=[n for n in expected if any(stem==a or stem.endswith('_'+a) for a in ROLES[n])]
    return found[0] if len(found)==1 else None

def samples(data,require_mpeg=True):
    kind=data[:4]
    if kind not in (b'FSB3',b'FSB4'):raise ValueError('Unsupported FSB bank signature: '+repr(kind))
    start=24 if kind==b'FSB3' else 48
    if len(data)<start:raise ValueError('Truncated FSB header')
    count,headers,size,version,flags=struct.unpack_from('<5I',data,4)
    if kind==b'FSB3' and version not in (0x30000,0x30001) or kind==b'FSB4' and version!=0x40000:raise ValueError('Unsupported FSB version')
    minimum=64 if version==0x30000 else 80
    if not 1<=count<=32 or flags&2 or headers<minimum*count or start+headers+size>len(data):raise ValueError('Invalid/unsupported FSB sample table')
    if flags&0x10 and require_mpeg:raise ValueError('Non-interleaved FSB variant not supported')
    h=start;p=start+headers;end=p+size;out=[]
    for i in range(count):
        if h+minimum>start+headers:raise ValueError('Truncated FSB sample header')
        length=struct.unpack_from('<H',data,h)[0]
        if length<minimum or h+length>start+headers:raise ValueError('Invalid FSB sample header length')
        name=data[h+2:h+32].split(b'\0',1)[0].decode('latin1')
        ns,bytes_=struct.unpack_from('<II',data,h+32)
        mode,rate=struct.unpack_from('<II',data,h+48);channels=struct.unpack_from('<H',data,h+62)[0]
        if require_mpeg and not mode&0x200:raise ValueError('FSB sample is not declared MPEG')
        if not ns or not bytes_ or p+bytes_>end or not 1<=channels<=16 or rate not in (8000,11025,12000,16000,22050,24000,32000,44100,48000):
            raise ValueError('Invalid FSB sample dimensions')
        out.append((name,ns,rate,channels,mode,data[p:p+bytes_]))
        p+=bytes_;h+=length
    if p!=end or h!=start+headers:raise ValueError('FSB sample sizes do not match declared table')
    return kind.decode(),flags,out

def demux(data,channels,rate,ns,flags,mode=0x200,allow_tail=False):
    # FMOD multichannel MPEG uses pairs, with an optional last mono channel.
    if mode&0x400 and mode&0x800:raise ValueError('Conflicting FSB mono/stereo layout')
    if mode&0x800 and channels%2:raise ValueError('Invalid all-stereo FSB channel count')
    layout=[1]*channels if mode&0x400 else [2]*(channels//2)+([1] if channels%2 else [])
    outputs=[bytearray() for _ in layout]
    alignment=16 if channels>2 and flags&0x60 else 4 if flags&0x40 else 2 if flags&0x20 else 1
    p=0;total=0
    while p<len(data):
        if allow_tail and len(data)-p<=31 and not any(data[p:]):break
        group=[];frame_samples=None
        for ch in layout:
            n,r,_,s,c=header(data,p)
            if r!=rate or c!=ch or p+n>len(data) or (frame_samples is not None and s!=frame_samples):raise ValueError('FSB MPEG frame layout/rate/truncation mismatch')
            frame_samples=s;group.append(data[p:p+n]);p+=n
            pad=(-n)%alignment
            if p+pad>len(data) or any(data[p:p+pad]):raise ValueError('Invalid FSB MPEG alignment padding')
            p+=pad
        for target,frame in zip(outputs,group):target.extend(frame)
        total+=frame_samples
    if not total or abs(total-ns)>1152:raise ValueError(f'FSB declared sample count differs from MPEG data ({ns} vs {total})')
    for s in outputs:inspect_mp3(s)
    return outputs

def recover_bank(data,names):
    kind,flags,entries=samples(data);found={};reason=None
    if len(entries)==1:
        label,ns,rate,ch,mode,raw=entries[0]
        streams=demux(raw,ch,rate,ns,flags,mode)
        if len(streams)==len(names):found=dict(zip(names,streams))
        elif list(names)==['song','crowd'] and len(streams)==1:
            identified=role(label,names)
            if identified=='song':found={'song':streams[0]}
            elif identified=='crowd':
                found={'crowd':streams[0]};reason='Bank 3 contains only the identified crowd stream; backing audio missing'
            else:
                found={'bank3_unassigned':streams[0]};reason='Bank 3 contains a single unidentified stream; audio retained without guessing its role'
        else:raise ValueError('FSB channel layout does not identify all requested stems')
    else:
        for label,ns,rate,ch,mode,raw in entries:
            target=role(label,names)
            if target is None or target in found or ch not in (1,2):raise ValueError('Ambiguous or unsupported named FSB sample: '+label)
            found[target]=demux(raw,ch,rate,ns,flags,mode)[0]
        if set(found)!=set(names):
            if list(names)==['song','crowd'] and set(found)=={'song'}:pass
            else:raise ValueError('Named FSB samples do not cover required stem layout')
    durations={k:inspect_mp3(v)['seconds'] for k,v in found.items()}
    if max(durations.values())-min(durations.values())>0.001:raise ValueError('Unequal sample durations in FSB bank')
    return found,{'durations':durations,'review_reason':reason,'warning':kind+' expanded MPEG extraction ('+', '.join(found)+')'}
