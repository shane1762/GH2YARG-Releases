"""Bounded FSB5 PCM/MPEG extraction. Unknown codecs and role mappings fail closed."""
import io, struct, wave
from fsb_variants import role, demux
from audio_formats import inspect_mp3
RATES=(4000,8000,11000,11025,16000,22050,24000,32000,44100,48000,96000)
def parse(b,allow_decoder_metadata=False):
    if len(b)<60 or b[:4]!=b'FSB5':raise ValueError('Invalid FSB5 header')
    version,count,hs,ns,ds,codec=struct.unpack_from('<6I',b,4)
    start={0:64,1:60}.get(version)
    if start is None or not 1<=count<=32 or hs<8*count or start+hs+ns+ds>len(b):raise ValueError('Invalid FSB5 table bounds')
    if any(b[start+hs+ns+ds:]):raise ValueError('Unexpected trailing FSB5 data')
    flags=struct.unpack_from('<I',b,32)[0] if version==1 else 0
    p=start;entries=[]
    for i in range(count):
        if p+8>start+hs:raise ValueError('Truncated FSB5 sample')
        mode=struct.unpack_from('<Q',b,p)[0];p+=8
        frames=mode>>34;offset=((mode>>7)&0x7ffffff)*32
        ch=(1,2,6,8)[(mode>>5)&3];idx=(mode>>1)&15
        rate=RATES[idx] if idx<len(RATES) else 0
        more=mode&1
        while more:
            if p+4>start+hs:raise ValueError('Truncated FSB5 metadata')
            meta=struct.unpack_from('<I',b,p)[0];p+=4
            more=meta&1;length=(meta>>1)&0xffffff;typ=meta>>25
            if p+length>start+hs:raise ValueError('Invalid FSB5 metadata bounds')
            if typ==1 and length==1:ch=b[p]
            elif typ==2 and length==4:rate=struct.unpack_from('<I',b,p)[0]
            elif typ==3 and length==8:pass # authored loop, not used in full song playback
            elif not allow_decoder_metadata or typ in (1,2,3):raise ValueError(f'Unsupported FSB5 metadata type {typ}')
            p+=length
        if not frames or not 1<=ch<=16 or not 4000<=rate<=192000 or offset>=ds or (entries and offset<=entries[-1][0]):raise ValueError('Invalid FSB5 sample dimensions')
        entries.append((offset,frames,rate,ch))
    if p!=start+hs:raise ValueError('FSB5 sample headers length mismatch')
    names=b[start+hs:start+hs+ns];raw=b[start+hs+ns:start+hs+ns+ds]
    if entries[0][0]!=0:raise ValueError('Unexpected initial FSB5 data offset')
    result=[]
    for i,(offset,frames,rate,ch) in enumerate(entries):
        label=''
        if ns:
            if ns<count*4:raise ValueError('Truncated FSB5 names table')
            n=struct.unpack_from('<I',names,i*4)[0]
            if not count*4<=n<ns:raise ValueError('Invalid FSB5 name offset')
            label=names[n:names.index(0,n)].decode('utf-8')
        end=entries[i+1][0] if i+1<count else ds
        result.append((label,frames,rate,ch,raw[offset:end]))
    return codec,flags,result
def wav_bytes(raw,rate,ch,width):
    dest=io.BytesIO()
    with wave.open(dest,'wb') as w:
        w.setparams((ch,width,rate,0,'NONE','not compressed'));w.writeframes(raw)
    b=dest.getvalue()
    # RIFF requires an alignment byte after an odd-sized data chunk.
    if len(b)%2:b=b[:4]+struct.pack('<I',len(b)-7)+b[8:]+b'\0'
    return b
def streams(codec,flags,frames,rate,ch,raw):
    if codec in (1,2,3,4):
        width=codec
        if flags&~1 or (flags and width!=2):raise ValueError('Unsupported FSB5 PCM flags')
        size=frames*ch*width
        if len(raw)<size or len(raw)-size>31 or any(raw[size:]):raise ValueError('FSB5 PCM sample length mismatch')
        raw=raw[:size]
        if flags&1 and width>1:raw=b''.join(raw[i:i+width][::-1] for i in range(0,len(raw),width))
        layout=[2]*(ch//2)+([1] if ch%2 else [])
        if len(layout)==1:return [wav_bytes(raw,rate,ch,width)],'wav'
        results=[];start=0;stride=ch*width
        for n in layout:
            # Slice each channel in C rather than looping over every sample.
            out=bytearray(frames*n*width)
            for j in range(n*width):out[j::n*width]=raw[start+j::stride]
            results.append(wav_bytes(out,rate,n,width));start+=n*width
        return results,'wav'
    if codec==11:
        # Only accept an unambiguous complete MPEG frame layout.
        found={}
        for align in (0,0x40,0x60):
            try:r=demux(raw,ch,rate,frames,align,allow_tail=True)
            except ValueError:continue
            key=tuple(bytes(x) for x in r);found[key]=r
        if len(found)!=1:raise ValueError('Unsupported or ambiguous FSB5 MPEG framing')
        return list(found.values())[0],'mp3'
    raise ValueError(f'Unsupported FSB5 codec {codec}')
def recover_bank(data,names):
    codec,flags,entries=parse(data);found={};durations={};reason=None;extension=None
    for label,frames,rate,ch,raw in entries:
        blocks,ext=streams(codec,flags,frames,rate,ch,raw);extension=ext
        if len(entries)==1 and len(blocks)==len(names):targets=names
        elif len(blocks)==1:
            name=role(label,names)
            if len(entries)==1 and list(names)==['song','crowd'] and name is None:
                name='bank3_unassigned';reason='Bank 3 has one unidentified stream; retained for review'
            if not name or name in found:raise ValueError('Ambiguous FSB5 stem name: '+label)
            targets=[name]
        else:raise ValueError('Unsupported FSB5 stem layout')
        for n,b in zip(targets,blocks):
            found[n]=b;durations[n]=frames/rate if ext=='wav' else inspect_mp3(b)['seconds']
    if set(found)!=set(names):
        if list(names)==['song','crowd'] and set(found) in ({'song'},{'crowd'},{'bank3_unassigned'}):
            if 'song' not in found:reason=reason or 'Backing audio missing'
        else:raise ValueError('FSB5 sample names do not cover required stems')
    if max(durations.values())-min(durations.values())>.001:raise ValueError('Unequal FSB5 stem durations')
    return found,{'durations':durations,'review_reason':reason,'warning':f'FSB5 codec {codec} extracted as {extension.upper()}','extension':extension}
