"""Native desktop catalog and reversible duplicate management worker.
No UI/browser dependency, network access or automatic modification of songs.
"""
import argparse,hashlib,json,os,sqlite3,time,stat,contextlib
from collections import defaultdict
from pathlib import Path
from batch_engine import atomic_json
from catalog import metadata,cover
from duplicates import norm,compare
from health import Health,linked,MARKERS,OutputLockContext
from process_lock import OutputLock,ProcessLock,BusyError
from quality import assess,chart_inventory,recommend
from library_ops import Vault
from maintenance import perform
from yarg_refresh import running
from catalog_index import InventoryCache,create_index,query,index_groups

SHA=lambda x: isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdefABCDEF' for c in x)
def read(p):
    try:return json.loads(Path(p).read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return {}
def root_path(p):
    p=Path(p).absolute()
    if not p.is_dir() or p==p.parent or any(linked(x) for x in [p,*p.parents]) or p.resolve()!=p:raise ValueError('Choose a normal, existing song library folder (not a drive root or linked folder).')
    return p

def paths(root):
    for base,dirs,files in os.walk(root,followlinks=False):
        p=Path(base);dirs[:]=[d for d in dirs if d.casefold()!='_gh2yarg' and not d.casefold().startswith('.gh2yarg-') and not linked(p/d)]
        # Do not let a parent marked as a song hide nested songs.
        if any(f.casefold() in MARKERS for f in files):yield p
        for f in files:
            if f.lower().endswith('.sng') and not linked(p/f):yield p/f

def signature(p):
    """Fast stat fingerprint. Read each entry's stat once; archive still hashes live bytes."""
    p=Path(p);entries=[];latest=0
    def add(rel,s):
        nonlocal latest
        if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&1024:raise ValueError('Linked song content')
        latest=max(latest,s.st_mtime_ns);entries.append((rel,s.st_size,s.st_mtime_ns,stat.S_ISDIR(s.st_mode)))
    top=p.stat(follow_symlinks=False)
    if stat.S_ISLNK(top.st_mode) or getattr(top,'st_file_attributes',0)&1024:raise ValueError('Linked song')
    if stat.S_ISDIR(top.st_mode):
        pending=[(p,'')]
        while pending:
            folder,prefix=pending.pop()
            with os.scandir(folder) as children:
                for child in children:
                    rel=os.path.join(prefix,child.name);st=child.stat(follow_symlinks=False);add(rel,st)
                    if stat.S_ISDIR(st.st_mode):pending.append((child.path,rel))
    else:add('.',top)
    entries.sort(key=lambda x:Path(x[0]).parts)
    return hashlib.sha256(json.dumps(entries,ensure_ascii=True).encode()).hexdigest(),latest

def basic(p,art_dir):
    if p.is_dir():
        m=metadata(p);art=cover(p);q={};stems=[];audio={}
        try:
            chart=next((p/n for n in ('notes.mid','notes.chart') if (p/n).is_file() and not linked(p/n)),None)
            if chart:
                from native_midi import inventory
                tracks=inventory(chart) if chart.suffix=='.mid' else chart_inventory(chart)
                audio={f.name:{'bytes':f.stat().st_size} for f in p.iterdir() if f.is_file() and not linked(f) and f.suffix.lower() in ('.mp3','.ogg','.opus','.wav','.flac','.m4a','.aac')};q=assess({'tracks':tracks,'audio':audio});stems=list(audio)
        except Exception:pass
        return {**m,'art':art,'quality':q,'drums':m.get('drum_flag','Not checked'),'stems':stems}
    # Parse package header only, never unpack the audio for browsing.
    try:
        from sng_preview import preview
        m,art,stems=preview(p,art_dir)
        return {**m,'art':art,'quality':{},'drums':m.get('drum_flag','Not checked'),'stems':stems}
    except Exception:return {'artist':'Unknown artist','title':p.stem,'album':'','charter':'','year':'','art':'','quality':{},'drums':'Not checked','stems':[]}

def profile_variant(row,prof=None):
    q=row['quality'] or {};p=prof or {}
    return {'folder':row['path'],'artist':row['artist'],'title':row['title'],'status':row['status'],'drum_layout':row['drums'],'quality':q,'audio':p.get('audio',{}),'stems':row['stems'],'integrity':p.get('integrity','not checked'),'chart_sha256':p.get('chart_sha256'),'tree_hash':p.get('tree_hash'),'source_game':p.get('source_game','unknown'),'chart_format':p.get('chart_format','unknown'),'tracks':p.get('tracks',{}),'chart_details':p.get('chart_details',{}),'chart_date':p.get('chart_date',{}),'signal':p.get('signal',{}),'art':row['art'],'reason':row['reason'],'warnings':row['warnings']}

def eligible(v):return bool(v.get('tree_hash')) and v.get('status') in ('healthy','warning') and v.get('integrity')!='failed'
def alternate(v):return bool(v.get('tree_hash')) and v.get('status') in ('healthy','warning','failed')
def exact(a,b):
    if not eligible(a) or not eligible(b) or not SHA(a.get('chart_sha256')) or a['chart_sha256']!=b.get('chart_sha256') or a.get('drum_layout')!=b.get('drum_layout'):return False
    x={k:v.get('sha256') for k,v in a.get('audio',{}).items()};y={k:v.get('sha256') for k,v in b.get('audio',{}).items()}
    return bool(x) and all(SHA(v) for v in x.values()) and x==y

def make_groups(rows,profiles,include_pairs=True):
    grouped=defaultdict(list)
    for r in rows:
        if r['artist']=='Unknown artist' or not norm(r['artist']) or not norm(r['title']):continue
        grouped[norm(r['artist'])+'|'+norm(r['title'])].append(r)
    out=[]
    for k,members in sorted(grouped.items()):
        if len(members)<2:continue
        vs=[profile_variant(r,profiles.get(r['path'])) for r in members]
        valid=[i for i,v in enumerate(vs) if eligible(v) and v['quality'].get('integrity') is not None]
        rec={}
        for mode in ('any','gh','rb'):
            if valid:
                try:rec[mode]=valid[recommend([vs[i] for i in valid],mode)]
                except Exception:rec[mode]=valid[0]
            else:rec[mode]=None
        for i,v in enumerate(vs):
            v['eligible']=eligible(v);v['alternate']=alternate(v)
            v['differences_from_first']=[]
            if include_pairs and i and v['chart_sha256'] and vs[0]['chart_sha256']:
                try:v['differences_from_first']=compare(vs[0],v)
                except Exception:pass
        # Full comparison works for arbitrary variants; cap pairs for huge malformed groups.
        pairs={}
        if include_pairs and len(vs)<=20:
            for i,a in enumerate(vs):
                for j,b in enumerate(vs):
                    if i==j or not a['chart_sha256'] or not b['chart_sha256']:continue
                    try:pairs[f'{i}:{j}']=compare(a,b)
                    except Exception:pass
        out.append({'key':k,'artist':vs[0]['artist'],'title':vs[0]['title'],'variants':vs,'recommended':rec,'pairs':pairs,'verified':sum(v['alternate'] for v in vs)})
    return out

def get_monitor_audit(health,root):
    h=read(health/'health.json')
    try:
        if Path(h['source']).resolve()==root:return {str(Path(r['source']).resolve()):r for r in h['results']},float(h.get('updated') or 0)
    except (KeyError,ValueError,TypeError):pass
    return {},0

def build(root,home,health,out,mode='quick',progress=None,stop=None,indexed=False):
    root=root_path(root);home=Path(home);home.mkdir(parents=True,exist_ok=True);health=Path(health);out=Path(out)
    key=hashlib.sha256(os.path.normcase(str(root)).encode()).hexdigest()[:20];cache=home/key;cache.mkdir(exist_ok=True);art_dir=cache/'art';art_dir.mkdir(exist_ok=True)
    last_report=[None,0.0]
    def report(phase,done,total,message=''):
        now=time.monotonic()
        if progress and (phase!=last_report[0] or now-last_report[1]>=.25 or phase=='complete'):
            atomic_json(Path(progress),{'phase':phase,'done':done,'total':total,'message':message});last_report[:]=[phase,now]
    def stopped():return stop and Path(stop).exists()
    started=time.monotonic()
    with ProcessLock(cache/'catalog.lock'),contextlib.closing(InventoryCache(cache,root)) as store:
        try:
            hstat=(health/'health.json').stat();stamp=str(health.resolve())+'|'+str(hstat.st_mtime_ns)+'|'+str(hstat.st_size)
        except OSError:stamp=''
        changed_monitor=bool(stamp and stamp!=store.get_state('monitor_stamp'))
        ma,mt=get_monitor_audit(health,root) if changed_monitor else ({},0)
        records={};rows=[];profiles={};report('inventory',0,0,'Finding song folders and SNG files')
        found=[]
        for p in paths(root):
            if stopped():raise InterruptedError('Catalog refresh stopped safely')
            found.append(p)
            if len(found)%200==0:report('inventory',len(found),0,'Finding song folders and SNG files')
        total=len(found)
        for i,p in enumerate(found):
            if stopped():break
            name=str(p);entry=store.get(name);changed=False
            try:sig,latest=signature(p)
            except (OSError,ValueError):sig=None;latest=0
            if not sig or entry.get('signature')!=sig:
                entry={'signature':sig,'basic':basic(p,art_dir)};changed=True;store.misses+=1
            elif not entry.get('basic'):entry['basic']=basic(p,art_dir);changed=True;store.misses+=1
            else:store.hits+=1
            # Preserve only direct audit with matching stat signature; cached monitor
            # health is informative, but archive still rechecks *all* bytes.
            audit=entry.get('audit') if sig else None
            if changed_monitor:
                monitor=ma.get(name) if sig and latest<=int(mt*1e9) else None
                if monitor:entry['monitor_audit']=monitor;changed=True
                elif entry.pop('monitor_audit',None):changed=True
            elif not stamp and entry.pop('monitor_audit',None):changed=True
            monitor=entry.get('monitor_audit') if sig else None
            if not audit and monitor:audit=monitor
            if audit and audit.get('profile') and 'chart_date' not in audit['profile']:audit=None
            store.put(name,entry,changed)
            if mode!='quick':records[name]=entry
            row={**entry['basic'],'path':name,'sng':p.is_file(),'status':'unchecked','reason':'','warnings':[]}
            if audit:
                prof=audit.get('profile') or {};row.update({'status':audit.get('status','unchecked'),'reason':audit.get('reason',''),'warnings':audit.get('warnings',[])})
                if prof:
                    profiles[name]=prof;row.update({'artist':prof.get('artist',row['artist']),'title':prof.get('title',row['title']),'quality':prof.get('quality',row['quality']),'drums':prof.get('drum_layout',row['drums']),'stems':list(prof.get('audio',{}))})
            rows.append(row)
            if i%25==0:report('inventory',i+1,total,p.name)
        if stopped():raise InterruptedError('Catalog refresh stopped safely')
        if changed_monitor or not stamp:store.set_state('monitor_stamp',stamp)
        if mode in ('duplicates','all','pending'):
            counts=defaultdict(int)
            for r in rows:counts[norm(r['artist'])+'|'+norm(r['title'])]+=1
            targets=[r for r in rows if mode=='all' or (r['artist']!='Unknown artist' and counts[norm(r['artist'])+'|'+norm(r['title'])]>1 and (mode!='pending' or r['status']=='unchecked' or not (profiles.get(r['path']) or {}).get('tree_hash')))]
            # Separate private audit cache; no changes to monitor queue or health DB.
            db=sqlite3.connect(':memory:');auditor=Health(db,key,root,cache)
            try:
                for i,r in enumerate(targets):
                    if stopped():break
                    p=Path(r['path']);report('audit',i,len(targets),p.name)
                    if not records[r['path']]['signature']:continue
                    control=root/'_GH2YARG';control.mkdir(exist_ok=True)
                    # Recheck the directory before acquiring shared library output lock.
                    if linked(control):raise ValueError('Linked library control directory')
                    deadline=time.monotonic()+30
                    while True:
                        if stopped():break
                        try:
                            with OutputLockContext(control):
                                before,_=signature(p);a=auditor.inspect(p);after,_=signature(p)
                            if before!=after:raise ValueError('Song changed during verification')
                            if records[r['path']]['signature']!=after:records[r['path']]['basic']=basic(p,art_dir)
                            records[r['path']]['signature']=after;records[r['path']]['audit']=a;store.put(r['path'],records[r['path']])
                            r.update({'status':a['status'],'reason':a.get('reason',''),'warnings':a.get('warnings',[])})
                            prof=a.get('profile') or {};profiles.pop(r['path'],None)
                            if prof:profiles[r['path']]=prof;r.update({'artist':prof['artist'],'title':prof['title'],'quality':prof['quality'],'drums':prof['drum_layout'],'stems':list(prof['audio'])})
                            break
                        except BusyError:
                            if time.monotonic()>deadline:raise RuntimeError('Library is busy importing; retry verification after current job finishes.')
                            time.sleep(.5)
                        except (OSError,ValueError) as e:r.update({'status':'unchecked','reason':str(e)});records[r['path']].pop('audit',None);records[r['path']].pop('monitor_audit',None);store.put(r['path'],records[r['path']]);profiles.pop(r['path'],None);break
            finally:db.close()
        # Preserve inventory for yet-unverified songs and partial audit results.
        rows.sort(key=lambda r:(r['artist'].casefold(),r['title'].casefold(),r['path']))
        groups=make_groups(rows,profiles,include_pairs=not indexed);data={'schema':1,'root':str(root),'updated':time.time(),'stopped':bool(stopped())}
        store.finish()
        if indexed:
            report('index',0,len(rows),'Building searchable desktop index');idx=out.with_suffix('.sqlite3');stats=create_index(idx,rows,groups,profiles,root);data.update({'indexed':True,'index':str(idx),'analytics':stats,'performance':{'cached':store.hits,'parsed':store.misses,'seconds':round(time.monotonic()-started,3)}})
        else:data.update({'rows':rows,'groups':groups})
        if indexed:
            try:
                from care_center import history,cross_title
                data['history']=history(home.parent,root,data['analytics'])
                data['cross_title_count']=len(cross_title(profiles.values()))
                from audio_match import candidates
                atomic_json(cache/'cross-title.json',{'root':str(root),'groups':cross_title(profiles.values()),'encoding_variants':candidates(profiles.values())})
            except (OSError,sqlite3.Error):pass
        atomic_json(out,data);report('complete',len(rows),len(rows),'Verification stopped safely' if stopped() else 'Library ready')
        return data

def choices_to_plan(snapshot,selection):
    """Validate explicit selection against current immutable desktop snapshot."""
    if snapshot.get('schema')!=1 or selection.get('schema')!=1 or Path(selection['root']).resolve()!=Path(snapshot['root']).resolve():raise ValueError('Snapshot belongs to another library')
    groups={g['key']:g for g in snapshot['groups']};out=[];seen=set();preferred=set()
    for c in selection['groups']:
        g=groups[c['key']];vs={v['folder']:v for v in g['variants']};p=vs[c['preferred']]
        if not eligible(p) or p['tree_hash']!=c['preferred_hash']:raise ValueError('Preferred version not verified or changed; refresh')
        preferred.add(p['folder']);alts=[]
        for a in c['alternates']:
            v=vs[a['path']]
            if not alternate(v) or v['tree_hash']!=a['hash'] or v['folder']==p['folder'] or v['folder'] in seen:raise ValueError('Alternate not verified, changed or repeated; refresh')
            seen.add(v['folder']);alts.append({'path':v['folder'],'hash':v['tree_hash']})
        if alts:out.append({'preferred':{'path':p['folder'],'hash':p['tree_hash']},'alternates':alts})
    if not out or seen & preferred:raise ValueError('Empty or conflicting archive selection')
    return {'schema':1,'root':snapshot['root'],'groups':out}

def suggestions(snapshot,mode='any',best=False):
    from chart_dates import drum_family,choose_partition
    out=[];skipped=[]
    for g in snapshot['groups']:
        vs=g['variants']
        if best:
            partitions=defaultdict(list)
            for i,v in enumerate(vs):partitions[drum_family(v)].append(i)
            for family,indices in partitions.items():
                if len(indices)<2:continue
                if any(not alternate(vs[i]) for i in indices):
                    skipped.append({'key':g['key'],'reason':'Not all '+family+' variants verified'});continue
                i=choose_partition(vs,indices,eligible,exact,mode)
                if i is None:
                    skipped.append({'key':g['key'],'reason':'Equal or uncertain '+family+' versions; choose manually'});continue
                p=vs[i]
                # Unknown drum layouts are never discarded merely for sharing a title.
                alts=[{'path':vs[j]['folder'],'hash':vs[j]['tree_hash']} for j in indices if j!=i and (family!='unknown' or exact(p,vs[j]))]
                if alts:out.append({'key':g['key'],'preferred':p['folder'],'preferred_hash':p['tree_hash'],'alternates':alts})
        else:
            i=g['recommended'].get(mode)
            if i is None:continue
            p=vs[i]
            alts=[{'path':v['folder'],'hash':v['tree_hash']} for j,v in enumerate(vs) if i!=j and exact(p,v)]
            if alts:out.append({'key':g['key'],'preferred':p['folder'],'preferred_hash':p['tree_hash'],'alternates':alts})
    return {'schema':1,'root':snapshot['root'],'groups':out,'skipped':skipped,'best':best}

def manage(root,monitor_home,action,snapshot=None,selection=None,ident=None,home=None,check=running):
    root=root_path(root);monitor_home=Path(monitor_home);home=Path(home);home.mkdir(parents=True,exist_ok=True);cfg=read(monitor_home/'config.json')
    matches=bool(cfg.get('output')) and Path(cfg['output']).resolve()==root
    if not matches:cfg={'output':str(root)}
    action_home=monitor_home if matches else home
    if action=='archive':
        doc=read(snapshot);chosen=read(selection)
        if doc.get('indexed'):doc['groups']=index_groups(doc['index'],[g['key'] for g in chosen['groups']])
        plan=choices_to_plan(doc,chosen);
        if Path(plan['root']).resolve()!=root:raise ValueError('Selected library has changed')
        target=home/('archive-plan-'+str(time.time_ns())+'.json');atomic_json(target,plan)
        result=perform(cfg,action_home,'archive',plan=target,check=check)
    else:result=perform(cfg,action_home,action,ident=ident,check=check)
    if action in ('archive','undo'):
        with (home/'actions.jsonl').open('a',encoding='utf-8') as f:
            for row in result.get('results',[]):f.write(json.dumps({'time':time.time(),'event':'native '+action,'state':row.get('status'),'path':row.get('path'),'message':row.get('reason','Library operation completed')},ensure_ascii=False)+'\n')
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--home',required=True);p.add_argument('--health',required=True);p.add_argument('--out',required=True);p.add_argument('--mode',choices=['quick','duplicates','all','pending'],default='quick');p.add_argument('--progress');p.add_argument('--stop');p.add_argument('--action',choices=['archive','history','undo','suggest','suggest-best']);p.add_argument('--snapshot');p.add_argument('--selection');p.add_argument('--id');p.add_argument('--preference',choices=['any','gh','rb'],default='any');p.add_argument('--indexed',action='store_true');p.add_argument('--query');a=p.parse_args()
    try:
        if a.query:
            doc=read(a.snapshot)
            if not doc.get('indexed'):raise ValueError('Desktop index not available')
            atomic_json(Path(a.out),query(doc['index'],read(a.query)))
        elif a.action in ('suggest','suggest-best'):
            doc=read(a.snapshot)
            if doc.get('indexed'):doc['groups']=index_groups(doc['index'])
            atomic_json(Path(a.out),suggestions(doc,a.preference,best=a.action=='suggest-best'))
        elif a.action:atomic_json(Path(a.out),manage(a.root,Path(a.health).parent,a.action,a.snapshot,a.selection,a.id,a.home))
        else:build(a.root,a.home,a.health,a.out,a.mode,a.progress,a.stop,a.indexed)
        return 0
    except Exception as e:
        atomic_json(Path(a.out),{'error':str(e)});return 1
if __name__=='__main__':raise SystemExit(main())
