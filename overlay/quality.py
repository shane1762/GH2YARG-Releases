"""Evidence-based chart coverage and technical comparison; no musical-quality claims."""
import re
DIFFS=('easy','medium','hard','expert')
CORE=('GUITAR','BASS','DRUMS','VOCALS')
ALIASES={'GUITAR':('GUITAR','PART GUITAR','T1 GEMS'),'BASS':('BASS','PART BASS','PART RHYTHM'),'DRUMS':('DRUMS','PART DRUMS'),'VOCALS':('VOCALS','PART VOCALS')}
def chart_inventory(path):
    """Read playable note rows from common CH text-chart sections, excluding markers."""
    out={};section=None
    for line in path.read_text(encoding='utf-8-sig',errors='replace').splitlines():
        m=re.fullmatch(r'\s*\[([^\]]+)\]\s*',line)
        if m:
            sec=m[1];match=re.fullmatch(r'(Easy|Medium|Hard|Expert)(Single|DoubleBass|DoubleRhythm|Drums|Keyboard|GHLGuitar|GHLBass)',sec,re.I)
            section=None
            if match:
                d,i=match.groups();inst={'single':'GUITAR','doublebass':'BASS','doublerhythm':'RHYTHM','drums':'DRUMS','keyboard':'KEYS','ghlguitar':'GUITAR 6','ghlbass':'BASS 6'}[i.lower()]
                section=(inst,d.lower());out.setdefault(inst,{'gems':{k:0 for k in DIFFS}})['gems'][d.lower()]=0
            continue
        if section:
            m=re.match(r'^\s*\d+\s*=\s*N\s+(\d+)\s+\d+\s*$',line)
            inst,d=section
            if m:
                n=int(m[1]);allowed={0,1,2,3,4,5,32} if inst=='DRUMS' else ({0,1,2,3,4,7,8} if inst.endswith(' 6') else {0,1,2,3,4,7})
                if n in allowed:out[inst]['gems'][d]+=1
    return out
def assess(p):
    tracks=p.get('tracks',{});unknown=bool(tracks.get('inventory_error')) or p.get('chart_inventory_unknown',False)
    instruments={};missing=[];empty=[];gaps=[];covered=0;issues=[]
    for inst in CORE:
        entry=next((tracks[k] for k in ALIASES[inst] if k in tracks),None)
        if unknown:
            instruments[inst]={'state':'unknown','counts':{}};continue
        if inst=='VOCALS':
            n=(entry or {}).get('notes',(entry or {}).get('pitched_notes',0))
            state='present' if n else ('empty' if entry is not None else 'absent')
            instruments[inst]={'state':state,'counts':{'notes':n}}
            covered+=bool(n)
        else:
            counts=(entry or {}).get('gems',(entry or {}).get('note_on_counts',{}))
            counts={d:int(counts.get(d,0)) for d in DIFFS}
            state='present' if any(counts.values()) else ('empty' if entry is not None else 'absent')
            instruments[inst]={'state':state,'counts':counts}
            covered+=sum(n>0 for n in counts.values())
            if state=='present':gaps.extend(f'{inst} {d}' for d,n in counts.items() if not n)
        if state=='absent':missing.append(inst)
        elif state=='empty':empty.append(inst)
    audio=p.get('audio',{});playable=[k for k,v in audio.items() if v.get('bytes',0)>0 and not k.startswith(('preview.','crowd.'))]
    if not playable:issues.append('No non-empty song/instrument audio files detected')
    if any(v.get('bytes',0)==0 for v in audio.values()):issues.append('Empty audio file detected')
    if unknown:issues.append('Chart inventory unavailable; coverage unknown')
    val=p.get('validation',{});warnings=p.get('validation_warnings',[])
    if warnings:issues.extend(warnings)
    vox=next((tracks[k] for k in ALIASES['VOCALS'] if k in tracks),{})
    for k in ('unpaired_note_onsets','unpaired_lyric_onsets','notes_outside_phrases'):
        if vox.get(k,0):issues.append(f'Vocals: {k.replace("_"," ")} = {vox[k]}')
    if p.get('integrity')=='failed':issues.append('Manifest integrity failed')
    return {'instruments':instruments,'missing_instruments':missing,'empty_instruments':empty,'missing_difficulties':gaps,'coverage_slots':None if unknown else covered,'coverage_total':13,'audio_files':len(playable),'audio_stems':sorted(playable),'technical_issues':list(dict.fromkeys(issues)),'integrity':p.get('integrity','not verified'),'timing_ms':val.get('maximum_error_ms'),'additional_tracks':sorted(k for k in tracks if k not in {a for aliases in ALIASES.values() for a in aliases} and k!='inventory_error')}
def rank(p,drum_preference='any'):
    q=p['quality'];mode=p.get('drum_layout','unknown')
    match=(drum_preference=='gh' and mode.startswith('Guitar Hero')) or (drum_preference=='rb' and (mode.startswith('Rock Band') or mode.startswith('4-lane')))
    # Integrity failures are never recommended over intact candidates.
    return (q['integrity']!='failed',bool(q['audio_files']),q['coverage_slots'] is not None, bool(match) if drum_preference!='any' else True,q['coverage_slots'] if q['coverage_slots'] is not None else -1,q['integrity']=='verified',-len(q['technical_issues']),q['audio_files'])
def recommend(variants,preference='any'):
    if not variants:return None
    scores=[rank(v,preference) for v in variants];top=max(scores);indices=[i for i,s in enumerate(scores) if s==top]
    dates=[variants[i].get('chart_date',{}).get('date') for i in indices]
    return max(indices,key=lambda i:variants[i]['chart_date']['date']) if all(dates) else indices[0]

def partial_gh_profile(ini,origin,reason):
    """Inventory independently of audio/conversion success; no playable output."""
    from gh2yarg import source_metadata,read_qb
    from duplicates import hashfile,norm
    cfg,_=source_metadata(ini)
    if not cfg.has_section('SongInfo'):return None
    s=cfg['SongInfo'];artist=s.get('artist','Unknown');title=s.get('title',ini.parent.name)
    p={'artist':artist,'title':title,'key':norm(artist)+'|'+norm(title),'drum_layout':'Guitar Hero 5-lane (target)','source_game':s.get('GameCategory','unknown'),'chart_format':'.pak.xen','chart_sha256':None,'tracks':{},'audio':{},'folder':origin,'integrity':'failed','validation_warnings':[reason]}
    charts=[x for x in ini.parent.rglob('*') if x.is_file() and x.name.lower().endswith(('_song.pak.xen','_song.pak'))]
    p['source_audio_banks']=[x.name for x in ini.parent.rglob('*') if x.is_file() and x.name.lower().endswith('.fsb.xen') and 'preview' not in x.name.lower()]
    if len(charts)!=1:p['tracks']['inventory_error']='Missing or ambiguous chart PAK'
    else:
        p['chart_sha256']=hashfile(charts[0])
        try:
            q=read_qb(charts[0],s.get('checksum',''))
            for inst,stem in [('GUITAR','song_'),('BASS','song_rhythm_'),('DRUMS','song_drum_')]:
                counts={};found=False;absent=[]
                for diff in DIFFS:
                    try:a=q.get(stem+diff)
                    except ValueError as e:
                        if str(e).startswith('Missing QB section'):absent.append(diff);continue
                        raise
                    found=True
                    if len(a)%2:raise ValueError('Odd QB note array')
                    mask=127 if inst=='DRUMS' else 63
                    counts[diff]=sum(((v>>16)&mask).bit_count() for v in a[1::2])
                if found:p['tracks'][inst]={'gems':counts,'missing_qb_sections':absent}
            try:a=q.get('song_vocals')
            except ValueError as e:
                if not str(e).startswith('Missing QB section'):raise
            else:
                if len(a)%3:raise ValueError('Odd QB vocal array')
                p['tracks']['VOCALS']={'notes':sum(n!=2 for n in a[2::3])}
        except Exception as e:p['tracks']['inventory_error']=str(e)
    from chart_dates import gh_date
    p['chart_date']=gh_date(cfg)
    p['quality']=assess(p)
    return p
