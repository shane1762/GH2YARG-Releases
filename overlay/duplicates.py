"""Title groups and content-aware chart/audio variant reporting."""
from manifest_audio import audio_files
import configparser, hashlib, json, re, unicodedata, csv, os
from pathlib import Path
from quality import assess, chart_inventory, recommend
def hashfile(p):
    from song_audit import sha
    return sha(p)
def norm(s):return ''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if c.isalnum())
def profile(folder):
    c=configparser.ConfigParser(interpolation=None,strict=False);c.read(folder/'song.ini',encoding='utf-8-sig');s=c['song']
    chart=next((folder/n for n in ('notes.mid','notes.chart') if (folder/n).is_file()),None)
    if not chart:raise ValueError('No notes.mid or notes.chart')
    mode='unknown'
    five=s.get('five_lane_drums','').lower();pro=s.get('pro_drums','').lower()
    if five in ('true','1','yes'):mode='Guitar Hero 5-lane'
    elif pro in ('true','1','yes'):mode='Rock Band-style pro drums'
    elif five in ('false','0','no'):mode='4-lane (explicit)'
    v={}
    try:v=json.loads((folder/'validation_report.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):pass
    manifest={}
    try:manifest=json.loads((folder/'gh2yarg_manifest.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):pass
    chart_hash=hashfile(chart)
    if manifest and manifest.get('midi_sha256')!=chart_hash:v={}
    tracks=v.get('tracks',{})
    if not tracks and chart.suffix=='.mid':
        try:
            from native_midi import inventory
            tracks=inventory(chart)
        except Exception as e:tracks={'inventory_error':str(e)}
    if not tracks and chart.suffix=='.chart':
        tracks=chart_inventory(chart)
    audio={}
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.suffix.lower() in ('.mp3','.ogg','.opus','.wav','.flac','.m4a','.aac'):
            audio[f.name.lower()]={'sha256':hashfile(f),'bytes':f.stat().st_size,**{k:val for k,val in v.get('audio',{}).get(f.stem,{}).items() if k!='sha256'}}
    p=dict(artist=s.get('artist','Unknown'),title=s.get('name',folder.name),key=norm(s.get('artist','Unknown'))+'|'+norm(s.get('name',folder.name)),drum_layout=mode,source_game=s.get('gh2yarg_source_game','unknown'),chart_format=chart.suffix,chart_sha256=chart_hash,tracks=tracks,audio=audio,folder=str(folder),validation=v.get('source_timing',{}),validation_warnings=v.get('warnings',[]))
    if manifest:
        expected=manifest.get('audio_sha256',{})
        p['integrity']='verified' if (manifest.get('midi_sha256')==chart_hash and manifest.get('ini_sha256')==hashfile(folder/'song.ini') and expected and all(audio.get(audio_files(manifest)[k],{}).get('sha256')==val for k,val in expected.items())) else 'failed'
    if (folder/'gh2yarg_organized.json').is_file():
        try:
            from song_audit import expected_hashes, sha
            expected=expected_hashes(folder)
            p['integrity']='verified' if expected and all((folder/k).is_file() and sha(folder/k)==h for k,h in expected.items()) else 'failed'
        except Exception:p['integrity']='failed'
    from compare_detail import details
    from chart_dates import authored
    p['chart_date']=authored(('song',s))
    p['chart_details']=details(chart,s)
    detected=p['chart_details'].get('detected_drums')
    if mode=='unknown' and detected in ('four','four-inferred','five','pro'):
        p['drum_layout']={'four':'4-lane (inferred)','four-inferred':'4-lane (inferred)','five':'Guitar Hero 5-lane (inferred)','pro':'Rock Band-style pro drums (inferred)'}[detected]
    p['quality']=assess(p)
    return p
def audio_hashes(p):return {k:v['sha256'] for k,v in p['audio'].items()}
def compare(a,b):
    d=[]
    if a.get('chart_date')!=b.get('chart_date'):
        d.append('Chart date: '+str(a.get('chart_date',{}).get('date','unknown'))+' vs '+str(b.get('chart_date',{}).get('date','unknown')))
    da,db=a.get('chart_details',{}),b.get('chart_details',{})
    if da.get('tempo_map_sha256') and db.get('tempo_map_sha256') and da['tempo_map_sha256']!=db['tempo_map_sha256']:d.append('Tempo or time-signature map differs')
    ta,tb=da.get('tracks',{}),db.get('tracks',{})
    for name in sorted(ta.keys()&tb.keys()):
        x,y=ta[name],tb[name]
        if x['pattern_sha256']!=y['pattern_sha256']:d.append(f"{name}: note timing/pitch/duration or markers differ ({x['notes_and_markers']} vs {y['notes_and_markers']} pairs)")
        if x['lyric_sha256']!=y['lyric_sha256']:d.append(f"{name}: lyrics/text timing or wording differs")
    for name in sorted(ta.keys()^tb.keys()):
        if name.startswith('HARM'):d.append(name+' harmony differs in availability')
    qa,qb=a.get('quality',{}),b.get('quality',{})
    if qa.get('coverage_slots')!=qb.get('coverage_slots'):d.append(f"Core difficulty coverage: {qa.get('coverage_slots')} vs {qb.get('coverage_slots')} of 13")
    for k,label in [('drum_layout','Drum layout'),('source_game','Source game'),('chart_format','Chart format')]:
        if a[k]!=b[k]:d.append(f'{label}: {a[k]} vs {b[k]}')
    if a['chart_sha256']!=b['chart_sha256']:d.append('Chart file content differs')
    for track in sorted(set(a['tracks'])|set(b['tracks'])):
        if track not in a['tracks']:d.append(f'{track} present only in this version')
        elif track not in b['tracks']:d.append(f'{track} absent in this version')
        elif a['tracks'][track]!=b['tracks'][track]:d.append(f'{track} statistics differ (see JSON)')
    ah,bh=audio_hashes(a),audio_hashes(b)
    for stem in sorted(set(ah)|set(bh)):
        if stem not in ah:d.append(f'Added stem: {stem}')
        elif stem not in bh:d.append(f'Missing stem: {stem}')
        elif ah[stem]!=bh[stem]:d.append(f'Audio content differs: {stem}')
    for stem in sorted(a.get('signal',{}).keys() & b.get('signal',{}).keys()):
        x,y=a['signal'][stem],b['signal'][stem]
        for key,label,threshold in [('duration_seconds','duration',.1),('leading_silence_ms','leading silence',50),('trailing_silence_ms','trailing silence',50),('peak_dbfs','peak dBFS',1),('rms_dbfs','RMS dBFS',1),('near_full_scale_sample_pct','near-full-scale sample %',.01)]:
            if isinstance(x.get(key),(int,float)) and isinstance(y.get(key),(int,float)) and abs(x[key]-y[key])>=threshold:d.append(f"{stem} {label}: {x[key]} vs {y[key]}")
    return d
def indexed_profiles(results,index,progress=None):
    """Reuse profiles computed by workers; verify only unrepresented candidates."""
    seen=set();keys=set()
    for r in results:
        if r.get('title_key'):keys.add(tuple(r['title_key']))
        p=r.get('profile')
        if p and p.get('folder'):seen.add(p['folder'])
    # Excluded rows may already carry a verified profile.
    for r in results:
        p=r.get('existing_profile')
        if p and p.get('folder') and p['folder'] not in seen:
            seen.add(p['folder']);yield p
    if index is not None:
        for i,k in enumerate(sorted(keys),1):
            if progress:progress('Checking alternate versions',i,len(keys),' | '.join(k))
            for _,p in index.matches(k,exclude=seen):
                seen.add(p['folder']);yield p

def report(results,dst,run,scan_existing=True,existing_profiles=(),progress=None,relevant_only=False):
    groups={}
    seen=set()
    for r in results:
        p=r.get('profile')
        if p:
            groups.setdefault(p['key'],[]).append({'source':r['source'],'status':r['status'],'fingerprint':r.get('fingerprint'),**p})
            seen.add(p.get('folder'))
    for p in existing_profiles:
        if p.get('folder') not in seen:
            groups.setdefault(p['key'],[]).append({'source':p['folder'],'status':'existing',**p});seen.add(p['folder'])
    if scan_existing:
        inspected=0
        for base,dirs,files in os.walk(dst,followlinks=False):
            f=Path(base)
            dirs[:]=sorted(d for d in dirs if d.casefold()!='_gh2yarg' and not (f/d).is_symlink())
            inspected+=1
            if progress:progress('Inspecting destination folders',inspected,None,str(f))
            if 'song.ini' not in files or str(f) in seen or (f/'song.ini').is_symlink():continue
            try:
                if relevant_only:
                    c=configparser.ConfigParser(interpolation=None,strict=False)
                    c.read(f/'song.ini',encoding='utf-8-sig');sec=c['song']
                    k=norm(sec.get('artist','Unknown'))+'|'+norm(sec.get('name',f.name))
                    if k not in groups:continue
                p=profile(f);groups.setdefault(p['key'],[]).append({'source':str(f),'status':'existing',**p})
            except Exception:pass
    out=[]
    for i,variants in enumerate(groups.values(),1):
        if progress:progress('Comparing song versions',i,len(groups),variants[0].get('title',''))
        if len(variants)<2:continue
        variants.sort(key=lambda x:(x['source'].casefold(),x['status']))
        base=variants[0]
        for p in variants:
            p['differences_from_first']=compare(base,p)
            p['identical_chart_and_audio']=bool(p['chart_sha256'] and p['audio'] and p.get('integrity')!='failed' and base.get('integrity')!='failed' and p['chart_sha256']==base['chart_sha256'] and audio_hashes(p)==audio_hashes(base) and p['drum_layout']==base['drum_layout'])
        from chart_dates import drum_family,choose_partition
        partitions={}
        for i,v in enumerate(variants):partitions.setdefault(drum_family(v),[]).append(i)
        def usable(v):return bool(v.get('fingerprint') and v['status'] in ('scanned','converted','warning','duplicate') and v.get('integrity')!='failed')
        def identical(a,b):return bool(a.get('chart_sha256') and a['chart_sha256']==b.get('chart_sha256') and a.get('audio') and audio_hashes(a)==audio_hashes(b) and a['drum_layout']==b['drum_layout'])
        auto=[]
        for fam,indices in partitions.items():
            candidates=[i for i in indices if usable(variants[i])]
            if len(candidates)<2:continue
            winner=choose_partition(variants,candidates,usable,identical)
            if winner is None:continue
            others=[i for i in candidates if i!=winner and (fam!='unknown' or identical(variants[winner],variants[i]))]
            if others:auto.append({'preferred':winner,'alternates':others})
        out.append({'auto_choices':auto,'artist':base['artist'],'title':base['title'],'variants':variants,'recommended':recommend(variants),'recommend_gh':recommend(variants,'gh'),'recommend_rb':recommend(variants,'rb')})
    if progress:progress('Writing duplicate reports',0,None,'')
    (run/'duplicates.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    with (run/'duplicates.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['Artist','Title','Status','Source','Folder','Drum layout','Source game','Chart format','Audio stems','Coverage slots / 13','Missing/empty instruments','Missing difficulties','Integrity','Recommended','Differences from first version'])
        for g in out:
            for i,v in enumerate(g['variants']):
                q=v['quality']
                row=[g['artist'],g['title'],v['status'],v['source'],v['folder'],v['drum_layout'],v['source_game'],v['chart_format'],', '.join(v['audio']),str(q['coverage_slots'] if q['coverage_slots'] is not None else 'unknown'),', '.join(q['missing_instruments']+q['empty_instruments']),', '.join(q['missing_difficulties']),q['integrity'],'yes' if i==g['recommended'] else 'no','; '.join(v['differences_from_first']) or 'Reference / same content']
                w.writerow(["'"+x if x.startswith(('=','+','-','@','\t','\r')) else x for x in row])
    return out

