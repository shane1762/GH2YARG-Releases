"""GHWTDE PC QB/FSB4 -> ordinary MIDI and MP3 song folders. Python 3.10+."""
from pathlib import Path
import argparse, bisect, configparser, hashlib, json, math, re, shutil, struct, tempfile, zipfile, zlib, time, os, uuid
from collections import Counter

def qbkey(s): return zlib.crc32(s.lower().replace('/','\\').encode()) ^ 0xffffffff
def u32(b,p): return struct.unpack_from('>I',b,p)[0]
def ints(b,p,n):
    if n>len(b)//4 or p<0 or p+4*n>len(b): raise ValueError('Invalid QB array bounds')
    return list(struct.unpack_from('>'+str(n)+'I',b,p))
def unpack_chnk(raw,limit=256*1024**2):
    """Bounded big-endian CHNK/raw-DEFLATE container."""
    data=bytearray();pos=0
    while True:
        if raw[pos:pos+4]!=b'CHNK' or pos+28>len(raw):raise ValueError('Invalid CHNK header')
        h,n,nxt,_,size,offset=ints(raw,pos+4,6)
        if h<28 or n==0 or pos+h+n>len(raw) or size==0 or size>limit-len(data) or offset!=len(data):
            raise ValueError('Invalid CHNK bounds or decompressed size')
        d=zlib.decompressobj(-15)
        try:chunk=d.decompress(raw[pos+h:pos+h+n],size+1)
        except zlib.error as e:raise ValueError('Invalid CHNK DEFLATE data') from e
        if len(chunk)!=size or not d.eof or d.unused_data or d.unconsumed_tail:raise ValueError('CHNK decompressed length mismatch')
        data.extend(chunk)
        if nxt==0xffffffff:return bytes(data)
        if nxt<h+n or pos+nxt>=len(raw):raise ValueError('Invalid next CHNK offset')
        pos+=nxt
def chart_companion(p):
    target=p.name.lower().replace('_song.pak','_song.pab')
    matches=[x for x in p.parent.iterdir() if x.is_file() and x.name.lower()==target]
    if len(matches)>1:raise ValueError('Ambiguous split PAK/PAB companion')
    if matches and (matches[0].is_symlink() or getattr(matches[0].lstat(),'st_file_attributes',0)&1024):raise ValueError('Linked PAB companion rejected')
    return matches[0] if matches else None
def pak_entries(p):
    def decode(path):
        raw=path.read_bytes()
        return unpack_chnk(raw) if raw.startswith(b'CHNK') else raw
    b=decode(p)
    def parse(raw,minimum=0):
        result={};ranges=[]
        for off in range(0,min(len(b),0x100000),32):
            typ,rel,size,_,name,base,_,flags=ints(b,off,8)
            if typ==0x2cb3ef3b:
                if minimum and any(a<minimum for a,z in ranges):raise ValueError('Split PAK payload overlaps header')
                if minimum and any(z>a2 for (a,z),(a2,z2) in zip(sorted(ranges),sorted(ranges)[1:])):raise ValueError('Overlapping PAK payloads')
                return result
            start=off+rel
            if not typ or start+size>len(raw):raise ValueError('Unsupported PAK header or missing split PAB')
            if not size:continue
            if minimum and start<minimum:raise ValueError('Split PAK payload overlaps header')
            if minimum and name in result:raise ValueError('Duplicate PAK entry checksum')
            result[name]=raw[start:start+size];ranges.append((start,start+size))
        raise ValueError('PAK terminator not found')
    try:return parse(b)
    except ValueError as original:
        companion=chart_companion(p)
        if companion is None:raise
        try:return parse(b+decode(companion),len(b))
        except ValueError as e:raise ValueError(str(original)+'; split PAB: '+str(e)) from e

class QB:
    def __init__(self,b,name,qs):
        self.b=b;self.name=name;self.qs=qs
    def array(self,p):
        typ,n=ints(self.b,p,2)
        if typ==0x10000: return []
        if not n:return []
        if n>len(self.b)//4:raise ValueError('Invalid QB count')
        ptr=p+8 if n==1 else u32(self.b,p+8)
        a=ints(self.b,ptr,n)
        if typ==0x10100:return a
        if typ==0x10c00:return [self.array(x) for x in a]
        if typ==0x10a00:return [self.record(x) for x in a]
        raise ValueError(f'Unsupported QB array {typ:#x}')
    def record(self,p):
        if u32(self.b,p)!=0x100:raise ValueError('Invalid struct')
        p=u32(self.b,p+4);out=[]
        while p:
            typ,key,value,nxt=ints(self.b,p,4)
            if typ in (0x10100,0x00810000):out.append(value)
            elif typ in (0x11a00,0x11c00,0x009a0000,0x009c0000):out.append(self.qs[value])
            elif typ in (0x10400,0x00840000):
                end=value
                while end+2<=len(self.b) and self.b[end:end+2]!=b'\0\0':end+=2
                out.append(self.b[value:end].decode('utf-16-be'))
            elif typ in (0x10300,0x00830000):
                end=self.b.index(0,value);out.append(self.b[value:end].decode('latin1'))
            else:raise ValueError(f'Unsupported struct type {typ:#x}')
            if nxt and nxt<=p:raise ValueError('Cyclic QB struct')
            p=nxt
        return out
    def text_rows(self,s):
        """Salvage independently verified text records, never invent missing labels."""
        signature=struct.pack('>II',0x200c00,qbkey(self.name+'_'+s))
        p=self.b.find(signature)
        while p!=-1 and p%4:p=self.b.find(signature,p+1)
        if p<0:return [],0
        a=u32(self.b,p+12);typ,n=ints(self.b,a,2)
        if typ==0x10000 or not n:return [],0
        if typ!=0x10a00:raise ValueError('Unsupported text record array')
        offsets=ints(self.b,a+8 if n==1 else u32(self.b,a+8),n)
        rows=[];bad=0
        for off in offsets:
            try:
                fields=self.record(off)
                if len(fields)!=2 or not isinstance(fields[0],int) or not isinstance(fields[1],str):
                    raise ValueError('Invalid text row shape')
                rows.append(tuple(fields))
            except (ValueError,KeyError,TypeError,IndexError,UnicodeError):bad+=1
        return rows,bad
    def get(self,s,required=True):
        signature=struct.pack('>II',0x200c00,qbkey(self.name+'_'+s))
        p=self.b.find(signature)
        while p!=-1 and p%4:p=self.b.find(signature,p+1)
        if p<0:
            if required:raise ValueError('Missing QB section '+s)
            return []
        return self.array(u32(self.b,p+12))

def read_qb(p,checksum):
    entries=pak_entries(p); fallback=None; names=[checksum.lower(),p.name.lower().split('_song')[0]]
    names += [s[1:] for s in names if s.startswith(('a','b','c'))]
    for name in dict.fromkeys(names):
        b=entries.get(qbkey(f'songs/{name}.mid.qb'))
        if b is None:continue
        qs=entries.get(qbkey(f'songs/{name}.mid.qs'),b'')
        qs=qs or entries.get(qbkey(f'songs/{name}.mid.qs.en'),b'')
        strings={}
        for table in [v for v in entries.values() if v.startswith((b'\xff\xfe',b'\xfe\xff'))]:
            try:lines=table.decode('utf-16').splitlines()
            except UnicodeError:lines=table.decode('utf-16',errors='replace').splitlines()
            for line in lines:
                if '\ufffd' in line:continue
                m=re.match(r'^([0-9a-fA-F]{8})\s+"(.*)"$',line)
                if m:strings[int(m[1],16)]=m[2]
        q=QB(b,name,strings)
        try:
            if q.get('fretbars',False):return q
        except (ValueError,struct.error):pass
        fallback=q
    from note_chart import NoteChart
    for name in dict.fromkeys(names):
        note=entries.get(qbkey(f'songs/{name}.note')) or entries.get(qbkey(name+'.note'))
        if note is None:
            candidates=[v for v in entries.values() if len(v)>=28 and v[:4] in (b'\x40\xa0\x00\xd2',b'\x40\xc0\x01\xa3') and u32(v,4)==qbkey(name)]
            if len(candidates)>1:raise ValueError('Ambiguous compiled NOTE chart')
            if candidates:note=candidates[0]
        if note is not None:
            strings={}
            for table in entries.values():
                if table.startswith((b'\xff\xfe',b'\xfe\xff')):
                    for line in table.decode('utf-16',errors='replace').splitlines():
                        m=re.match(r'^([0-9a-fA-F]{8})\s+"(.*)"$',line)
                        if m and '\ufffd' not in line:strings[int(m[1],16)]=m[2]
            return NoteChart(note,name,strings)
    if fallback is not None:return fallback
    raise ValueError('No supported World Tour mid.qb or GH5/WoR NOTE in PAK')

# Standard MIDI format 1; PPQ 960 preserves sub-millisecond timing.
PPQ=960
def vlq(n):
    if n<0:raise ValueError('Negative delta')
    out=[n&127];n>>=7
    while n:out.insert(0,(n&127)|128);n>>=7
    return bytes(out)
def meta(t,s):
    if isinstance(s,str):s=s.encode('utf-8')
    return bytes((255,t))+vlq(len(s))+s
def track(events,name):
    events=[(0,-10,meta(3,name))]+events
    out=bytearray();last=0
    for tick,order,msg in sorted(events,key=lambda v:(v[0],v[1])):
        out.extend(vlq(tick-last)+msg);last=tick
    out.extend(b'\x00\xff\x2f\x00')
    return b'MTrk'+struct.pack('>I',len(out))+out
class Clock:
    def __init__(self,bars,sigs):
        if len(bars)<2 or bars[0]!=0 or any(a>=b for a,b in zip(bars,bars[1:])):raise ValueError('Invalid fretbars')
        self.bars=bars; self.ticks=[]; self.steps=[];self.events=[]
        sm={min(bars,key=lambda b:abs(b-s[0])):(s[1],s[2]) for s in sigs}
        tick=0;den=4
        for i,b in enumerate(bars):
            if b in sm:
                num,den=sm[b];self.events.append((tick,0,meta(0x58,bytes([num,int(math.log2(den)),24,8]))))
            self.ticks.append(tick);step=PPQ*4//den;self.steps.append(step)
            if i+1<len(bars):
                tempo=round((bars[i+1]-b)*1000*den/4)
                self.events.append((tick,1,meta(0x51,tempo.to_bytes(3,'big'))))
            tick+=step
    def tick(self,ms):
        i=min(len(self.bars)-2,max(0,bisect.bisect_right(self.bars,ms)-1))
        return self.ticks[i]+round((ms-self.bars[i])*self.steps[i]/(self.bars[i+1]-self.bars[i]))
def addnote(ev,c,t,l,n,v=100):
    a=c.tick(t); b=max(a+1,c.tick(t+l))
    ev.extend([(a,3,bytes([0x90,n,v])),(b,0,bytes([0x80,n,0]))])
def marker(ev,c,t,l,n):
    addnote(ev,c,t,l,n)

def vocal_rows(q,recover_partial=False):
    try:a=q.get('song_vocals',False)
    except (ValueError,KeyError,TypeError,struct.error) as e:
        if not recover_partial:raise
        return [],'Unreadable vocal note table: '+str(e)
    rows=list(zip(a[::3],a[1::3],a[2::3]))
    usable=[r for r in rows if all(isinstance(i,int) for i in r) and 0<=r[0]<=86400000 and 0<=r[1]<=65535 and 0<=r[2]<=127]
    bad=len(rows)-len(usable)
    if len(a)%3 or bad:
        if not recover_partial:raise ValueError('Invalid vocal note array')
        return usable,f'Damaged vocal note table: {bad} invalid rows, {len(a)%3} trailing values; retained {len(usable)} complete rows'
    return rows,None
def convert_chart(q,out,recover_partial=False):
    c=Clock(q.get('fretbars'),q.get('timesig'));tracks=[track(c.events,'TEMPO')];stats={};last=0
    if getattr(q,'warnings',[]):stats['chart_warnings']=list(q.warnings)
    if getattr(q,'review_reasons',[]):stats['review_reasons']=list(q.review_reasons)
    for instrument,stem,star in [('GUITAR','song_',''),('BASS','song_rhythm_','rhythm_'),('DRUMS','song_drum_','drum_')]:
        ev=[];counts={};flags=0
        if instrument!='DRUMS':ev.append((0,1,meta(1,'[ENHANCED_OPENS]')))
        for i,diff in enumerate(['easy','medium','hard','expert']):
            a=q.get(stem+diff,not recover_partial);base=60+12*i;counts[diff]=0
            if len(a)%2:raise ValueError('Odd note array')
            for t,val in zip(a[::2],a[1::2]):
                mask=(val>>16)&0x7f; length=val&0xffff
                if not mask:continue
                last=max(last,t+length);counts[diff]+=1
                if instrument=='DRUMS':
                    # GH bit5 kick, bit0 green, bit4 orange; five-lane MIDI mapping.
                    for bit,offset in [(0,5),(1,1),(2,2),(3,3),(4,4),(5,0),(6,-1)]:
                        if mask&(1<<bit):addnote(ev,c,t,min(max(length,1),40),base+offset)
                else:
                    for bit in range(6):
                        if mask&(1<<bit):addnote(ev,c,t,max(length,1),base+(bit if bit<5 else -1))
                    # Force exact authored HOPO/strum status, not inferred timing.
                    addnote(ev,c,t,1,base+(5 if mask&64 else 6));flags+=bool(mask&64)
        for row in q.get(star+'expert_star',False):
            if len(row)>=2:marker(ev,c,row[0],row[1],116)
        if instrument!='DRUMS':
            for row in q.get(star+'expert_tapping',False):
                if len(row)>=2:marker(ev,c,row[0],row[1],104)
        tracks.append(track(ev,'PART '+instrument));stats[instrument]={'note_groups_by_difficulty':counts,'hopo_events':flags}
    # GH vocals use (time ms, duration ms, pitch), 2 = glide, 26 = talkie.
    vox,damage=vocal_rows(q,recover_partial)
    if damage:stats.setdefault('review_reasons',[]).append(damage)
    pitched=[n for t,l,n in vox if n not in (2,26)]
    shift=0
    while pitched and max(pitched)+shift>84:shift-=12
    if pitched and min(pitched)+shift<36:raise ValueError('Vocal range cannot fit standard MIDI vocal range')
    try:
        lyrics={t:s.replace('\\L','') for t,s in q.get('lyrics',bool(vox))}
    except (ValueError,KeyError,TypeError,AttributeError) as e:
        if not recover_partial:raise
        lyrics={}
        try:
            rows,bad=q.text_rows('lyrics')
            lyrics={t:s.replace('\\L','') for t,s in rows}
        except (ValueError,KeyError,AttributeError,TypeError):bad=0
        stats.setdefault('review_reasons',[]).append('Unreadable authored lyric data: '+str(e)+f'; retained {len(lyrics)} readable lyric events')
    if recover_partial and vox and not lyrics:
        stats.setdefault('review_reasons',[]).append('No usable authored lyric text')
    # Older charts can have lyric events a few milliseconds away from their note.
    # Move only unambiguous, unpaired lyric events, never the actual vocal note.
    note_times={t for t,l,n in vox if n!=2}
    adjustments=[]
    for t in sorted(set(lyrics)-note_times):
        possible=sorted((abs(t-n),n) for n in note_times if n not in lyrics and abs(t-n)<=40)
        if possible and (len(possible)==1 or possible[0][0]<possible[1][0]):
            dist,n=possible[0];lyrics[n]=lyrics.pop(t);adjustments.append(dist)
    ev=[];talkies=0;glides=0
    for i,(t,l,n) in enumerate(vox):
        last=max(last,t+l)
        if n==2:
            # Tie to following destination pitch, preserving slide marker.
            if i+1<len(vox) and vox[i+1][2] not in (2,26):
                nxt=vox[i+1][0]
                if nxt not in lyrics:lyrics[nxt]='+'
                glides+=1
            continue
        if n==26:
            talkies+=1;n=60
            lyrics[t]=lyrics.get(t,'')+'#'
        else:n+=shift
        addnote(ev,c,t,l,n)
    # Convert GH syllable join syntax (leading '=') to trailing '-' on prior syllable.
    ordered=[]
    for t,s in sorted(lyrics.items()):
        if s.startswith('=') and ordered:
            pt,ps=ordered[-1];ordered[-1]=(pt,ps if ps.endswith('-') else ps+'-');s=s[1:]
        ordered.append((t,s))
    for t,s in ordered:ev.append((c.tick(t),2,meta(5,s)))
    try:
        phrase_data=q.get('vocals_phrases',False)
        phrases=phrase_data[::2]
        if len(phrase_data)%2 or any(not isinstance(v,int) or v<0 for v in phrases) or any(a>=b for a,b in zip(phrases,phrases[1:])):
            raise ValueError('Invalid authored phrase boundaries')
    except (ValueError,KeyError,TypeError,struct.error) as e:
        if not recover_partial:raise
        phrases=[];stats.setdefault('review_reasons',[]).append('Unreadable authored vocal phrase boundaries: '+str(e))
    if not phrases and vox:
        if not recover_partial:raise ValueError('No vocal phrase data for authored vocal notes')
        stats.setdefault('review_reasons',[]).append('Missing authored vocal phrase boundaries')
    if phrases and phrases[-1]<last:phrases.append(last+200)
    if not vox and not phrases:stats.setdefault('chart_warnings',[]).append('Source has no authored vocal notes or phrases; instrumental charts retained without invented vocals.')
    phrase_count=0
    for a,b in zip(phrases,phrases[1:]):
        if any(a<=t<b and n!=2 for t,l,n in vox):
            marker(ev,c,a,b-a,105);phrase_count+=1
    tracks.append(track(ev,'PART VOCALS'))
    stats['VOCALS']={'pitched_notes':len(pitched),'talkies':talkies,'glides':glides,'lyrics':len(ordered),'phrases':phrase_count,'octave_shift':shift,'lyric_onsets_aligned':len(adjustments),'max_lyric_alignment_ms':max(adjustments,default=0),'source_pitch_range':[min(pitched),max(pitched)] if pitched else []}
    events=[]
    try:
        sections=q.get('guitar_markers',False)
        if any(len(row)!=2 or not isinstance(row[0],int) or not isinstance(row[1],str) for row in sections):raise ValueError('Invalid practice section row')
    except (ValueError,KeyError,TypeError) as e:
        try:sections,bad=q.text_rows('guitar_markers')
        except (ValueError,KeyError,AttributeError,TypeError):sections=[];bad=0
        stats.setdefault('chart_warnings',[]).append('Optional practice section labels unavailable: '+str(e)+f'; retained {len(sections)} readable labels')
    for t,s in sections:
        s=s.replace('\\L','').replace('\\u[m]','')
        if 'ENDOFSONG' in s.upper():continue
        events.append((c.tick(t),2,meta(1,'[section '+s+']')))
    events.append((c.tick(last+200),2,meta(1,'[end]')))
    tracks.append(track(events,'EVENTS'))
    out.write_bytes(b'MThd'+struct.pack('>IHHH',6,1,len(tracks),PPQ)+b''.join(tracks))
    stats['last_chart_ms']=last; stats['section_count']=len(events)-1
    return stats

# PC FSB4 name-derived key + fixed-size MPEG-1 Layer III frame routing.
REVERSE=bytes(int(f'{i:08b}'[::-1],2) for i in range(256))
def bank_key(name):
    name=name.lower();name=name[1:] if name.startswith('adlc') else name
    x=0xffffffff;chars=[]
    for i in range(32):
        x^=qbkey(name[i%len(name)]);chars.append(name[x%len(name)])
    key=[]
    for i,ch in enumerate(chars[:-1]):
        x=(x^qbkey(ch))>>(i%4)
        if not x&255:break
        key.append(x&255)
    return bytes(key)
def clear_bank(p):
    b=p.read_bytes()
    if b[:4] in (b'FSB3',b'FSB4',b'FSB5'):return b
    k=bank_key(p.name.split('.')[0])
    if not k:raise ValueError('Empty bank key')
    rev=b.translate(REVERSE); repeated=(k*(len(b)//len(k)+1))[:len(b)]
    d=(int.from_bytes(rev,'little')^int.from_bytes(repeated,'little')).to_bytes(len(b),'little')
    if d[:4] not in (b'FSB3',b'FSB4',b'FSB5'):raise ValueError('Unsupported bank encryption or filename '+p.name)
    return d
def _legacy_bank(p,d,names,out,warnings=None):
    from audio_formats import split_interleaved, inspect_mp3
    if d[:4]!=b'FSB4':raise ValueError('Not a legacy FSB4 bank')
    if len(d)<128:raise ValueError(f'{p.name}: truncated FSB4 header')
    count,hsize,dsize=struct.unpack_from('<III',d,4)
    if count!=1 or hsize!=80:raise ValueError(f'{p.name}: unsupported FSB4 sample table count={count}, header={hsize}')
    nch=struct.unpack_from('<H',d,110)[0];rate=struct.unpack_from('<I',d,100)[0]
    if nch!=2*len(names):raise ValueError(f'{p.name}: expected {2*len(names)} channels, found {nch}; {rate} Hz')
    data=d[48+hsize:48+hsize+dsize]
    if len(data)!=dsize:raise ValueError(f'{p.name}: declared {dsize} payload bytes, actual {len(data)}')
    try:streams,repairs=split_interleaved(data,names,rate)
    except ValueError as e:raise ValueError(f'{p.name} [FSB4, {rate} Hz, {nch} channels, {dsize} bytes]: {e}') from e
    if warnings is not None:warnings.extend(f'{p.name}: {r}' for r in repairs)
    durations=[]
    for name,raw in zip(names,streams):
        durations.append(inspect_mp3(raw)['seconds'])
        (out/(name+'.mp3')).write_bytes(raw)
    if max(durations)-min(durations)>0.001:raise ValueError(f'{p.name}: unequal stem durations')
    return durations[0]

def extract_bank(p,names,out,warnings=None):
    d=clear_bank(p)
    try:return _legacy_bank(p,d,names,out,warnings)
    except ValueError as original:
        from fsb5 import recover_bank
        if d[:4]!=b'FSB5':from fsb_variants import recover_bank
        try:streams,info=recover_bank(d,names)
        except ValueError as e:
            from decoder_audio import recover_bank as alternate
            try:streams,info=alternate(d,names)
            except (ValueError,OSError,TimeoutError) as fallback:
                raise ValueError(str(original)+'; expanded audio route: '+str(e)+'; alternate decoder: '+str(fallback)) from fallback
        for name,stream in streams.items():(out/(name+'.'+info.get('extension','mp3'))).write_bytes(stream)
        if warnings is not None:warnings.append(p.name+': '+info['warning'])
        return info

def select_chart(files,key):
    """Prefer an exact checksum filename; never silently select differing alternates."""
    candidates=sorted((p for p in files if p.name.lower().endswith(('_song.pak.xen','_song.pak'))),key=lambda p:str(p).casefold())
    if not candidates:raise ValueError('Expected one chart PAK; found 0')
    if len(candidates)==1:return candidates[0]
    matches=[p for p in candidates if p.name.lower() in {f'{k}_song{ext}' for k in (key,'a'+key) for ext in ('.pak.xen','.pak')}]
    if len(matches)==1:
        # The chart must actually contain the checksum's QB, not just a matching name.
        q=read_qb(matches[0],key)
        if q.name not in (key,'a'+key):raise ValueError('Matching filename has different internal chart checksum')
        return matches[0]
    if matches and all(hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256(matches[0].read_bytes()).digest() for p in matches[1:]):
        return matches[0]
    raise ValueError(f'Ambiguous chart PAK: {len(candidates)} candidates, {len(matches)} checksum matches; review alternatives')
def source_metadata(ini):
    """Recover an unambiguous missing/wrong checksum without modifying source."""
    cfg=configparser.ConfigParser(interpolation=None)
    repairs=[]
    try:raw=ini.read_text(encoding='utf-8-sig')
    except UnicodeDecodeError:
        raw=ini.read_text(encoding='cp1252')
        repairs.append('Repaired song.ini decoding using Windows-1252 fallback')
    try:cfg.read_string(raw,source=str(ini))
    except configparser.DuplicateOptionError as e:
        if e.section!='SongInfo' or e.option!='modernstrobes':raise
        # The duplicate game-only lighting setting has no effect on conversion.
        lines=[];section='';seen=False
        for line in raw.splitlines():
            match=re.match(r'^\s*\[([^]]+)\]',line)
            if match:section=match[1]
            if section=='SongInfo' and re.match(r'^\s*modernstrobes\s*[:=]',line,re.I):
                if seen:continue
                seen=True
            lines.append(line)
        cfg=configparser.ConfigParser(interpolation=None)
        cfg.read_string('\n'.join(lines),source=str(ini))
        repairs.append('Repaired duplicate modernstrobes game-only lighting option')
    if not cfg.has_section('SongInfo'):return cfg,repairs
    sec=cfg['SongInfo'];key=sec.get('checksum','').strip().lower()
    files=[p for p in ini.parent.rglob('*') if p.is_file()]
    banksets={}
    for p in files:
        m=re.fullmatch(r'(.+)_([123])\.fsb\.xen',p.name.lower())
        if m:banksets.setdefault(m[1],set()).add(m[2])
    def complete(k):return any(banksets.get(x)=={'1','2','3'} for x in (k,'a'+k))
    if not key or not complete(key):
        candidates=[k for k,v in banksets.items() if v=={'1','2','3'}]
        charts=[p for p in files if p.name.lower().endswith(('_song.pak.xen','_song.pak'))]
        if len(candidates)==1 and len(charts)==1:
            candidate=candidates[0]
            try:read_qb(charts[0],candidate)
            except Exception:pass
            else:
                sec['checksum']=candidate
                repairs.append(f'Repaired checksum {key or "(missing)"} -> {candidate} from unique complete bank set and readable chart')
    return cfg,repairs

def convert_song(ini,out_root,*,destination=None,fingerprint=None,stage_notify=None,hold_dir=None,recover_partial=False,source_recovery=None,review_reason=None):
    if review_reason and hold_dir is None:raise ValueError('Unidentified source must be held for review')
    cfg,metadata_repairs=source_metadata(ini)
    if not cfg.has_section('SongInfo'):raise ValueError('Not a GHWTDE song.ini')
    s=cfg['SongInfo'];checksum=s.get('checksum','').lower()
    paks=[x for x in ini.parent.rglob('*') if x.is_file() and x.name.lower().endswith(('_song.pak.xen','_song.pak'))]
    chart=select_chart(paks,checksum)
    dest=out_root/re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',s.get('artist','Unknown')+' - '+s.get('title',checksum)).strip(' .')
    if destination is not None:dest=destination
    if dest.exists():raise FileExistsError('Output already exists: '+str(dest))
    out_root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.gh2yarg-',dir=out_root) as tmp:
        stage=Path(tmp)/'song';stage.mkdir()
        if stage_notify:stage_notify('chart')
        q=read_qb(chart,checksum)
        stats=convert_chart(q,stage/'notes.mid',recover_partial=recover_partial)
        if stage_notify:stage_notify('audio')
        audio={}; audio_files={}; warnings=list(metadata_repairs)+stats.pop('chart_warnings',[])
        if source_recovery:
            stats['source_recovery']=source_recovery
            warnings.extend(source_recovery.get('repairs',[]))
        if review_reason:stats.setdefault('review_reasons',[]).append(review_reason)
        if len(paks)>1:warnings.append('Selected checksum-matched chart PAK '+chart.name+'; alternative chart files preserved in source.')
        for k,names in [('1',['drums_1','drums_2','drums_3','drums_4']),('2',['guitar','bass','vocals']),('3',['song','crowd'])]:
            banks=[x for x in ini.parent.rglob('*') if x.name.lower() in (checksum+'_'+k+'.fsb.xen','a'+checksum+'_'+k+'.fsb.xen')]
            if len(banks)!=1:raise ValueError('Expected one bank '+k)
            dur=extract_bank(banks[0],names,stage,warnings)
            if isinstance(dur,dict):
                audio.update(dur['durations'])
                audio_files.update({n:n+'.'+dur.get('extension','mp3') for n in dur['durations']})
                if dur.get('review_reason'):stats.setdefault('review_reasons',[]).append(dur['review_reason'])
                if k=='3' and set(dur['durations'])=={'song'}:warnings.append('Source bank contains backing audio only; optional crowd stem omitted.')
            else:
                audio.update({name:dur for name in names});audio_files.update({name:name+'.mp3' for name in names})
        if max(audio.values())-min(audio.values())>0.05 or stats['last_chart_ms']/1000>min(audio.values())+0.1:
            message=f'Chart/audio duration mismatch: chart={stats["last_chart_ms"]/1000:.3f}s; stems={audio}'
            if hold_dir is None:raise ValueError(message)
            stats.setdefault('review_reasons',[]).append(message)
        if stage_notify:stage_notify('metadata')
        m=configparser.ConfigParser(interpolation=None);m['song']={'name':s.get('title',checksum),'artist':s.get('artist','Unknown'),'year':s.get('year',''),'genre':s.get('genre',''),'charter':cfg.get('ModInfo','Author',fallback='Unknown'),'five_lane_drums':'true','gh2yarg_source_game':s.get('GameCategory','unknown'),'song_length':str(round(max(audio.values())*1000)), 'diff_guitar':'0','diff_bass':'0','diff_drums':'0','diff_vocals':'0'}
        from chart_dates import gh_date
        authored_date=gh_date(cfg)
        if authored_date:m['song']['chart_date']=authored_date['date']
        for key,val in [('album',s.get('album')),('track',s.get('track')),('playlist_track',s.get('playlist_track'))]:
            if val:m['song'][key]=val
        for ext in ('.png','.jpg','.jpeg'):
            art=next((p for p in ini.parent.iterdir() if p.is_file() and p.stem.lower() in ('album','cover','artwork') and p.suffix.lower()==ext),None)
            if art:shutil.copyfile(art,stage/('album'+ext));break
        with (stage/'song.ini').open('w',encoding='utf-8') as f:m.write(f)
        stats['audio_seconds']=audio;stats['warnings']=warnings;stats['source_checksum']=checksum;stats['source_game']=s.get('GameCategory','unknown');stats['status']='converted; in-game test pending'
        (stage/'conversion_report.json').write_text(json.dumps(stats,indent=2),encoding='utf-8')
        if stage_notify:stage_notify('validation')
        from validate import check_song, compare_source
        validation=check_song(stage,audio_names=tuple(audio))
        validation['source_timing']=compare_source(q,stage/'notes.mid',recover_partial=recover_partial)
        validation['warnings'].extend(warnings)
        (stage/'validation_report.json').write_text(json.dumps(validation,indent=2),encoding='utf-8')
        if fingerprint:
            (stage/'gh2yarg_manifest.json').write_text(json.dumps({'schema':1,'source_fingerprint':fingerprint,'midi_sha256':hashlib.sha256((stage/'notes.mid').read_bytes()).hexdigest(),'ini_sha256':hashlib.sha256((stage/'song.ini').read_bytes()).hexdigest(),'audio_sha256':{k:v['sha256'] for k,v in validation['audio'].items()},**({'audio_files':audio_files} if any(v.endswith('.wav') for v in audio_files.values()) else {}),**({'audio_layout':'backing_only'} if set(audio)=={'drums_1','drums_2','drums_3','drums_4','guitar','bass','vocals','song'} else {})},indent=2),encoding='utf-8')
        missing=[i for i in ('GUITAR','BASS','DRUMS') if not any(validation['tracks'][i]['gems'].values())]
        if not validation['tracks']['VOCALS']['notes']:missing.append('VOCALS')
        reasons=list(stats.get('review_reasons',[]))
        if missing:reasons.append('Missing playable instruments: '+', '.join(missing))
        if hold_dir is not None and reasons:
            from duplicates import profile
            held=Path(hold_dir);held.mkdir(parents=True,exist_ok=True)
            # Non-playable archive in the report area, not a loose YARG song folder.
            target=held/(dest.name[:100]+'-'+uuid.uuid4().hex[:12]+'.zip')
            tmp=target.with_suffix('.tmp')
            stats['status']='held for review';stats['missing_instruments']=missing;stats['review_reasons']=reasons
            (stage/'conversion_report.json').write_text(json.dumps(stats,indent=2),encoding='utf-8')
            p=profile(stage);p['folder']=str(target)
            try:
                with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED) as archive:
                    for file in stage.iterdir():archive.write(file,file.name)
                os.replace(tmp,target)
            finally:tmp.unlink(missing_ok=True)
            stats['_held']={'missing_instruments':missing,'reason':'; '.join(reasons),'profile':p,'validation':validation['source_timing'],'warnings':validation['warnings']}
            return stats,target
        if stage_notify:stage_notify('publish')
        stage.rename(dest)
    return stats,dest
def extract_zip(p,root):
    with zipfile.ZipFile(p) as z:
        if sum(i.file_size for i in z.infolist())>10*1024**3:raise ValueError('ZIP too large')
        for i in z.infolist():
            dest=(root/i.filename).resolve()
            if not dest.is_relative_to(root.resolve()):raise ValueError('Unsafe ZIP member')
        z.extractall(root)
def batch(src,dst,notify=None):
    """Per-candidate progress and atomic incremental reports; no destructive overwrite."""
    src=src.resolve();dst=dst.resolve()
    if not src.exists():raise ValueError('Source does not exist')
    if src==dst or src.is_relative_to(dst):raise ValueError('Source must not be inside output')
    dst.mkdir(parents=True,exist_ok=True)
    reports=[];started=time.monotonic()
    def emit(kind,**fields):
        if notify:notify({'event':kind,**fields})
    def save():
        temp=dst/'.batch_report.tmp'
        temp.write_text(json.dumps(reports,indent=2,ensure_ascii=False),encoding='utf-8')
        temp.replace(dst/'batch_report.json')
    loose=[p for p in src.rglob('*') if p.is_file() and p.name.lower()=='song.ini' and not p.resolve().is_relative_to(dst)] if src.is_dir() else []
    archives=[p for p in src.rglob('*') if p.is_file() and p.suffix.lower()=='.zip' and not p.resolve().is_relative_to(dst)] if src.is_dir() else [src]
    candidates=[]
    emit('scan',message='Scanning folders and ZIP indexes…')
    for p in sorted(archives):
        try:
            with zipfile.ZipFile(p) as z:
                members=[i.filename for i in z.infolist() if not i.is_dir() and Path(i.filename).name.lower()=='song.ini']
            if members:candidates.append((p,members,None))
            else:candidates.append((p,[], 'No song.ini files in archive'))
        except Exception as e:candidates.append((p,[],str(e)))
    total=len(loose)+sum(max(1,len(m)) for p,m,e in candidates)
    emit('start',total=total)
    def add(r):
        reports.append(r);save()
        elapsed=time.monotonic()-started;done=len(reports)
        counts=dict(Counter(x['status'] for x in reports))
        emit('progress',done=done,total=total,counts=counts,elapsed=round(elapsed,1),eta=round(elapsed/done*max(0,total-done),1),result=r)
        if not notify: print(r['status'].capitalize()+': '+r['song']+(' — '+r['reason'] if 'reason' in r else ''),flush=True)
    def process(ini,origin):
        title=ini.parent.name
        emit('working',source=origin)
        try:
            c=configparser.ConfigParser(interpolation=None);c.read(ini,encoding='utf-8-sig')
            if not c.has_section('SongInfo'):
                add({'song':title,'source':origin,'status':'skipped','reason':'Not GHWTDE song.ini'});return
            title=c['SongInfo'].get('artist','Unknown')+' - '+c['SongInfo'].get('title',title)
            stats,out=convert_song(ini,dst)
            add({'song':out.name,'source':origin,'status':'converted','details':stats})
        except Exception as e:
            add({'song':title,'source':origin,'status':'skipped' if isinstance(e,FileExistsError) else 'failed','reason':str(e)})
    for ini in sorted(loose):process(ini,str(ini))
    for p,members,error in candidates:
        if error:
            add({'song':p.name,'source':str(p),'status':'skipped' if error.startswith('No song.ini') else 'failed','reason':error});continue
        emit('working',source=str(p))
        try:
            with tempfile.TemporaryDirectory() as t:
                root=Path(t);extract_zip(p,root)
                for member in members:process(root/member,f'{p}::{member}')
        except Exception as e:
            for member in members:
                origin=f'{p}::{member}'
                if not any(r.get('source')==origin for r in reports):
                    add({'song':Path(member).parent.name,'source':origin,'status':'failed','reason':str(e)})
    save();emit('finish',total=total,counts=dict(Counter(r['status'] for r in reports)))
    return reports
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source',type=Path);parser.add_argument('output',type=Path);parser.add_argument('--json-progress',action='store_true');args=parser.parse_args()
    notify=(lambda obj:print(json.dumps(obj,ensure_ascii=True),flush=True)) if args.json_progress else None
    result=batch(args.source,args.output,notify)
    if not notify:print(Counter(r['status'] for r in result))
    raise SystemExit(1 if not result or any(r['status']=='failed' for r in result) else 0)
