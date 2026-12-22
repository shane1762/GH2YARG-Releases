"""Independent reader for the format-1 MIDI output. No game runtime required."""
from collections import Counter, defaultdict
from pathlib import Path
import json, struct, hashlib, configparser, sys

def read_midi(path):
    raw=path.read_bytes()
    assert raw[:4]==b'MThd'
    size,fmt,num,ppq=struct.unpack_from('>IHHH',raw,4)
    assert size==6 and fmt==1 and ppq>0
    pos=14; tracks={}
    for _ in range(num):
        assert raw[pos:pos+4]==b'MTrk'
        end=pos+8+struct.unpack_from('>I',raw,pos+4)[0];pos+=8
        assert end<=len(raw)
        tick=0;active=defaultdict(list);notes=[];metas=[];name=None;terminated=False
        def delta():
            nonlocal pos
            out=0
            for _ in range(4):
                b=raw[pos];pos+=1;out=(out<<7)|(b&127)
                if not b&128:return out
            raise ValueError('Invalid VLQ')
        while pos<end:
            tick+=delta();status=raw[pos];pos+=1
            if status==255:
                typ=raw[pos];pos+=1;n=delta()
                data=raw[pos:pos+n];pos+=n
                metas.append((tick,typ,data))
                if typ==3:name=data.decode()
                if typ==47:
                    assert pos==end and n==0
                    terminated=True
            elif status in (0x80,0x90):
                note,vel=raw[pos:pos+2];pos+=2
                if status==0x90 and vel:active[note].append(tick)
                else:
                    assert active[note], ('Unmatched note-off',name,note,tick)
                    start=active[note].pop(0);assert tick>start
                    notes.append((start,tick,note))
            else:raise ValueError(f'Unexpected status {status:#x}')
        assert terminated and not any(active.values()) and name and name not in tracks
        tracks[name]=(notes,metas)
    assert pos==len(raw)
    return ppq,tracks

def check_song(folder,audio_names=None):
    ppq,tracks=read_midi(folder/'notes.mid')
    required={'TEMPO','PART GUITAR','PART BASS','PART DRUMS','PART VOCALS','EVENTS'}
    assert required<=tracks.keys()
    assert any(typ==0x51 for _,typ,_ in tracks['TEMPO'][1])
    assert any(typ==0x58 for _,typ,_ in tracks['TEMPO'][1])
    report={'midi_format':1,'ppq':ppq,'tracks':{},'audio':{},'warnings':[],'gameplay_test':'not performed'}
    for inst in ['GUITAR','BASS','DRUMS']:
        notes,_=tracks['PART '+inst]
        counts={};groups={}
        for i,diff in enumerate(['easy','medium','hard','expert']):
            base=60+12*i
            playable={base+j for j in (range(6) if inst=='DRUMS' else range(-1,5))}
            if inst=='DRUMS' and i==3:playable.add(95)
            gems=[(a,n) for a,b,n in notes if n in playable]
            counts[diff]=len(gems);groups[diff]=len(set(a for a,n in gems))
        report['tracks'][inst]={'gems':counts,'note_groups':groups,'star_power_phrases':sum(n==116 for _,_,n in notes)}
    notes,meta=tracks['PART VOCALS'];pitched=[(a,b,n) for a,b,n in notes if 36<=n<=84]
    phrases=[(a,b) for a,b,n in notes if n==105]
    lyric_ticks={a for a,t,d in meta if t==5};note_ticks={a for a,b,n in pitched}
    missing=note_ticks-lyric_ticks
    orphans=lyric_ticks-note_ticks
    outside=[a for a,b,n in pitched if not any(x<=a<y for x,y in phrases)]
    report['tracks']['VOCALS']={'notes':len(pitched),'phrases':len(phrases),'lyric_events':sum(t==5 for _,t,_ in meta),'unpaired_note_onsets':len(missing),'unpaired_lyric_onsets':len(orphans),'notes_outside_phrases':len(outside),'pitch_range':[min(n for a,b,n in pitched),max(n for a,b,n in pitched)] if pitched else []}
    if missing or orphans or outside:report['warnings'].append('Some vocal events do not pair exactly or lie outside phrases; inspect in-game.')
    cfg=configparser.ConfigParser();cfg.read(folder/'song.ini',encoding='utf-8')
    assert cfg.has_section('song')
    standard=['drums_1','drums_2','drums_3','drums_4','guitar','bass','vocals','song','crowd']
    if audio_names is None and (folder/'gh2yarg_manifest.json').is_file():
        try:
            manifest=json.loads((folder/'gh2yarg_manifest.json').read_text(encoding='utf-8'))
            if manifest.get('audio_layout')=='backing_only' and set(manifest.get('audio_sha256',{}))==set(standard[:-1]):audio_names=tuple(standard[:-1])
        except (OSError,ValueError,TypeError):pass
    if audio_names is not None and not set(standard[:7])<=set(audio_names):raise ValueError('Required instrument stem missing')
    for name in ([k for k in standard+['bank3_unassigned'] if k in audio_names] if audio_names is not None else standard):
        files=[folder/(name+ext) for ext in ('.mp3','.wav') if (folder/(name+ext)).is_file()]
        if len(files)!=1:raise ValueError('Missing or ambiguous audio stem '+name)
        raw=files[0].read_bytes()
        if files[0].suffix=='.mp3':
            from audio_formats import inspect_mp3
            info=inspect_mp3(raw)
        else:
            from song_audit import verify_audio
            info=verify_audio(files[0])
        report['audio'][name]={**info,'sha256':hashlib.sha256(raw).hexdigest()}
    return report

if __name__=='__main__':
    print(json.dumps(check_song(Path(sys.argv[1])),indent=2))

def compare_source(q,path,recover_partial=False):
    """Reconstruct wall-clock times from emitted MIDI tempo events independently."""
    import bisect
    ppq,tracks=read_midi(path)
    tempos=[(t,int.from_bytes(b,'big')) for t,typ,b in tracks['TEMPO'][1] if typ==0x51]
    ticks=[t for t,b in tempos];ms=[0.]
    for (t,b),(t2,b2) in zip(tempos,tempos[1:]):ms.append(ms[-1]+(t2-t)*b/ppq/1000)
    def milliseconds(t):
        i=max(0,bisect.bisect_right(ticks,t)-1)
        return ms[i]+(t-ticks[i])*tempos[i][1]/ppq/1000
    errors=[]
    for inst,stem in [('GUITAR','song_'),('BASS','song_rhythm_'),('DRUMS','song_drum_')]:
        for i,d in enumerate(['easy','medium','hard','expert']):
            base=60+12*i;a=q.get(stem+d,not recover_partial)
            expected=sorted(set(t for t,v in zip(a[::2],a[1::2]) if (v>>16)&(127 if inst=='DRUMS' else 63)))
            pitches={base+j for j in (range(6) if inst=='DRUMS' else range(-1,5))}
            if inst=='DRUMS' and i==3:pitches.add(95)
            actual=sorted({t for t,e,n in tracks['PART '+inst][0] if n in pitches})
            if len(expected)!=len(actual):raise ValueError(f'{inst} {d} onset count mismatch ({len(expected)} vs {len(actual)})')
            errors.extend(abs(t-milliseconds(t2)) for t,t2 in zip(expected,actual))
    from gh2yarg import vocal_rows
    vox,_=vocal_rows(q,recover_partial)
    expected=sorted(t for t,l,n in vox if n!=2)
    actual=sorted(t for t,e,n in tracks['PART VOCALS'][0] if 36<=n<=84)
    if len(expected)!=len(actual):raise ValueError('Vocal onset count mismatch')
    errors.extend(abs(t-milliseconds(t2)) for t,t2 in zip(expected,actual))
    out={'onsets_compared':len(errors),'maximum_error_ms':round(max(errors,default=0),4)}
    if out['maximum_error_ms']>2:raise ValueError(f'Source/MIDI timing error: {out}')
    return out
