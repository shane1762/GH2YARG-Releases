"""Persistent opt-in per-user incremental library import. No network or elevated privileges."""
from __future__ import annotations
import argparse, configparser, hashlib, json, os, shutil, sqlite3, stat, tempfile, time, traceback
from pathlib import Path
from collections import Counter
from archive_scan import ARCHIVES, discover, extract_members, safe_path, gh_asset_kind, orphan_root
from batch_engine import atomic_json,source_info,title_key,index_titles,verified_title
from preflight_index import Index as PreflightIndex, source_identity, differences, source_date, gh_match
from gh2yarg import convert_song, source_metadata
from dlc_recovery import Index as RecoveryIndex, RecoveryFailure, identity
from organizer import run as organize, content_hashes, ancillary_hashes
from song_audit import metadata
from process_lock import ProcessLock,BusyError
from health import Health
from recovery import policy
from yarg_refresh import prepare as prepare_refresh, running as yarg_running
VERSION='2.9'
PARTIAL=('.part','.crdownload','.download','.tmp','.partial','.aria2','.opdownload','.!qb')
CORE_MARKERS={'song.ini','notes.mid','notes.chart','gh2yarg_manifest.json','gh2yarg_organized.json'}
class Changed(RuntimeError):pass
def canon(p):return os.path.normcase(str(Path(p).resolve()))
def linked(p):
    try:
        st=p.lstat();return p.is_symlink() or bool(getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024))
    except OSError:return True
def transient(n):return n.lower().endswith(PARTIAL)
def config(path):
    x=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    roots=x.get('watch_folders',[])
    if not isinstance(roots,list) or not roots or not all(isinstance(p,str) and p.strip() for p in roots):raise ValueError('Choose one or more watch folders')
    if not isinstance(x.get('output'),str) or not x['output'].strip():raise ValueError('Choose the YARG output folder')
    roots=list(dict.fromkeys(canon(p) for p in roots));dst=canon(x['output'])
    if any(Path(p).is_relative_to(Path(dst)) for p in roots):raise ValueError('Watch folder cannot be inside or equal to the YARG output folder')
    group=x.get('group','artist');drums=x.get('drums','keep')
    if group not in ('artist','album','flat') or drums not in ('keep','four','five'):raise ValueError('Invalid organizer/drum selection')
    settle=int(x.get('settle_seconds',30));interval=int(x.get('interval_seconds',5))
    if not 1<=settle<=3600 or not 1<=interval<=300:raise ValueError('Invalid monitoring interval or settle time')
    backup=canon(x['backup']) if x.get('backup') else ''
    if backup and not Path(backup).is_dir():raise ValueError('Backup directory does not exist')
    if backup and any(Path(p).is_relative_to(Path(backup)) for p in roots):raise ValueError('A watch folder cannot be inside or equal to its repair backup folder')
    scope=hashlib.sha256(json.dumps({'roots':sorted(roots),'output':dst,'group':group,'drums':drums},sort_keys=True).encode()).hexdigest()[:20]
    days=int(x.get('health_days',7))
    if not 1<=days<=90:raise ValueError('Health check interval must be 1-90 days')
    return {'auto_repair':bool(x.get('auto_repair',False)),'deep_audio':bool(x.get('deep_audio',False)),'health_days':days,'health_enabled':bool(x.get('health_enabled',True)),'auto_refresh':bool(x.get('auto_refresh',False)),'watch_folders':roots,'output':dst,'group':group,'drums':drums,'settle_seconds':settle,'interval_seconds':interval,'include_existing':bool(x.get('include_existing',False)),'backup':backup,'scope':scope}
def excluded(p,dst,state_dir,extra=()):
    return (p.is_relative_to(dst) or p.is_relative_to(state_dir) or any(p.is_relative_to(x) for x in extra) or p.name.casefold()=='_gh2yarg' or p.name.casefold().startswith('.gh2yarg-') or linked(p))
def candidates(root,dst,state_dir,extra=(),onerror=None):
    """Discover archives and song roots without opening archives during polling."""
    seen=set()
    if excluded(root,dst,state_dir,extra):return
    for current,dirs,files in os.walk(root,followlinks=False,onerror=onerror):
        folder=Path(current)
        dirs[:]=sorted(d for d in dirs if not excluded(folder/d,dst,state_dir,extra) and not transient(d))
        if any(n.lower() in CORE_MARKERS for n in files) and not dst.is_relative_to(folder) and not state_dir.is_relative_to(folder) and not any(x.is_relative_to(folder) for x in extra):
            key=canon(folder)
            if key not in seen:seen.add(key);yield folder,'folder'
            # A song root owns its content; do not separately import embedded files.
            dirs[:]=[];continue
        if any(gh_asset_kind(n) in ('chart','bank') for n in files):
            package=orphan_root(folder/next(n for n in files if gh_asset_kind(n) in ('chart','bank')))
            if not package.is_relative_to(root):package=folder
            if not excluded(package,dst,state_dir,extra) and not dst.is_relative_to(package) and not state_dir.is_relative_to(package) and not any(x.is_relative_to(package) for x in extra):
                key=canon(package)
                if key not in seen:seen.add(key);yield package,'folder'
        for n in sorted(files):
            p=folder/n
            if p.suffix.lower() in ARCHIVES and not transient(n) and not excluded(p,dst,state_dir,extra):
                key=canon(p)
                if key not in seen:seen.add(key);yield p,'archive'
def snapshot_signature(path,kind):
    """Metadata-only poll signature; actual copies validated before import."""
    rows=[];ready=True
    if linked(path):raise Changed('Path is inaccessible or linked')
    if kind=='archive':
        s=path.stat();rows=[(path.name.casefold(),s.st_size,s.st_mtime_ns)]
        ready=s.st_size>0 and not any(path.with_name(path.name+suf).exists() for suf in PARTIAL)
    else:
        for base,dirs,files in os.walk(path,followlinks=False):
            p=Path(base)
            for d in dirs:
                if linked(p/d):raise Changed('Song folder contains a linked directory')
                if transient(d):ready=False
            for n in sorted(files):
                f=p/n
                if linked(f):raise Changed('Song folder contains a linked file')
                s=f.stat();rows.append((f.relative_to(path).as_posix(),s.st_size,s.st_mtime_ns))
                if transient(n):ready=False
        if not rows:ready=False
    sig=hashlib.sha256(json.dumps([sorted(rows),ready],separators=(',',':')).encode()).hexdigest()
    return sig,ready,sum(r[1] for r in rows)
def copy_snapshot(path,kind,target,signature):
    pre,ready,size=snapshot_signature(path,kind)
    if pre!=signature or not ready:raise Changed('Download changed before copying')
    if shutil.disk_usage(target.parent).free<size+32*1024**2:raise OSError('Insufficient temporary disk space')
    if kind=='archive':shutil.copy2(path,target)
    else:shutil.copytree(path,target)
    post,ready,_=snapshot_signature(path,kind)
    if post!=signature or not ready:raise Changed('Download changed during copying')
    # Verify the copied snapshot's file list and sizes, including archive bytes.
    copied,ok,_=snapshot_signature(target,kind)
    if copied!=signature or not ok:raise Changed('Copied snapshot did not match stable source')
class LibraryIndex:
    """Index metadata only; verify exact files on candidate matches under output lock."""
    def __init__(self,root):
        self.root=Path(root);self.entries={};self.last=0
    def key(self,folder):
        sec=metadata(folder/'song.ini')[0]['song']
        return tuple(' '.join(sec.get(k,'').casefold().split()) for k in ('artist','name'))
    def add(self,folder):
        try:self.entries.setdefault(self.key(folder),set()).add(folder)
        except Exception:pass
    def refresh(self):
        self.entries={}
        for base,dirs,files in os.walk(self.root,followlinks=False):
            p=Path(base);dirs[:]=[d for d in dirs if d!='_GH2YARG' and not d.startswith('.gh2yarg-') and not linked(p/d)]
            if 'song.ini' in files and not linked(p/'song.ini'):self.add(p)
        self.last=time.monotonic()
    def find(self,stage,hashes):
        if not self.last or time.monotonic()-self.last>300:self.refresh()
        for p in sorted(self.entries.get(self.key(stage),())):
            try:
                if linked(p) or any(linked(q) for q in p.rglob('*')):continue
                if content_hashes(p)==hashes and ancillary_hashes(p)==ancillary_hashes(stage):return p
            except OSError:continue
        return None
def import_item(path,kind,signature,settings,stop=lambda:False,library_index=None):
    """One stable package, potentially containing mixed GHWTDE/native songs."""
    from chart_dates import gh_date
    results=[];dest=Path(settings['output']);target_family='four' if settings.get('drums')=='four' else 'five'
    with PreflightIndex(dest) as preflight, tempfile.TemporaryDirectory(prefix='gh2yarg-monitor-import-') as t:
        tmp=Path(t);snap=tmp/path.name;copy_snapshot(path,kind,snap,signature)
        cache=tmp/'archives';cache.mkdir()
        items=discover(snap,dest,cache,native_orphans=True,gh_recovery=True);recovery_index=RecoveryIndex(items)
        for num,item in enumerate(items):
            if stop():return {'results':results,'interrupted':True}
            source=str(path)
            origin=item.get('origin',item['path'])
            if origin.startswith(str(snap)):source+=origin[len(str(snap)):]
            else:source+='::'+Path(item['path']).name
            if item.get('error'):
                results.append({'source':source,'status':'failed','reason':item['error']});continue
            if item.get('skip'):
                results.append({'source':source,'status':'skipped','reason':item['skip']});continue
            try:
                ident=source_identity(item)
                if ident:
                    prior,pr=gh_match(preflight,title_key(*ident),source_date(item),target_family)
                    if prior:
                        results.append({'source':source,'song':' - '.join(ident),'status':'excluded','already_in_library':True,'output':str(prior),'reason':'Already in library before conversion','existing_comparison':differences(pr),'route':'GHWTDE'});continue
                with tempfile.TemporaryDirectory(prefix='item-',dir=tmp) as w:
                    work=Path(w)
                    recovery=None;review_reason=None;info=None
                    if item.get('gh_orphan'):folder=work
                    elif item['member']:
                        extract_members(Path(item['path']),item['members'],work);folder=work.joinpath(*safe_path(item['member']).parts).parent
                    else:folder=Path(item['path']).parent
                    ini=folder/'song.ini';gh=bool(item.get('gh_orphan'));c=None
                    if ini.is_file():
                        try:c,_=source_metadata(ini);gh=c.has_section('SongInfo')
                        except Exception:gh=any(gh_asset_kind(a['name']) in ('chart','bank') for a in item.get('gh_assets',[]))
                    route='SNG' if item.get('container')=='SNG' else 'native'
                    if gh:
                        if c is not None and identity(c):
                            sec=c['SongInfo'];key=title_key(sec.get('artist'),sec.get('title'))
                            prior,pr=gh_match(preflight,key,gh_date(c),target_family)
                            if prior:
                                results.append({'source':source,'song':sec.get('artist')+' - '+sec.get('title'),'status':'excluded','output':str(prior),'reason':'Same artist and song title already present in library','route':'GHWTDE'});continue
                        try:
                            if c is None:raise ValueError('Missing or unreadable song.ini')
                            info=source_info(ini)
                            if not identity(c):raise ValueError('Missing reliable artist or title metadata')
                        except Exception:
                            recovered=recovery_index.recover(item,ini if ini.is_file() else None,work/'recovery')
                            if not recovered:raise
                            ini,recovery,review_reason=recovered;c,_=source_metadata(ini);info=source_info(ini)
                        sec=c['SongInfo'];key=title_key(sec.get('artist'),sec.get('title'))
                        prior,pr=gh_match(preflight,key,gh_date(c),target_family)
                        if prior:
                            results.append({'source':source,'song':sec.get('artist','Unknown')+' - '+sec.get('title','Unknown'),'status':'excluded','output':str(prior),'reason':'Same artist and song title already present in library','route':'GHWTDE'});continue
                        name,fp,_=info;native=work/'converted';native.mkdir()
                        stats,folder=convert_song(ini,native,destination=native/'song',fingerprint=fp,hold_dir=dest/'_GH2YARG'/'held-monitor',recover_partial=True,source_recovery=recovery,review_reason=review_reason)
                        if stats.get('_held'):
                            results.append({'source':source,'song':name,'status':'held','held_path':str(folder),'route':'GHWTDE','recovery':recovery,**stats['_held']});continue
                        route='GHWTDE'
                    rows=organize(folder,dest,group=settings['group'],drums=settings['drums'],backup=settings.get('backup') or None,origin_override=source,library_index=library_index,exclude_title=False)
                    if not rows:raise ValueError('No song found in selected candidate')
                    for r in rows:
                        if r.get('output') and r['status'] in ('organized','repaired','duplicate'):preflight.add(Path(r['output']))
                        results.append({'source':source,'song':r.get('song'),'status':r['status'],'output':r.get('output'),'reason':r.get('reason'),'warnings':r.get('warnings',[]),'repairs':r.get('repairs',[]),'route':route,'drums':r.get('drums',{}),'recovery':recovery})
            except BusyError:raise
            except RecoveryFailure as e:results.append({'source':source,'status':'failed','reason':str(e),'code':e.code,'recovery':e.details})
            except Exception as e:results.append({'source':source,'status':'failed','reason':str(e),'traceback':traceback.format_exc()})
    return {'results':results,'interrupted':False}
class Monitor:
    def __init__(self,settings,home,importer=import_item):
        self.cfg=settings;self.home=Path(home).resolve();self.home.mkdir(parents=True,exist_ok=True);self.scope=settings['scope'];self.library_index=LibraryIndex(settings['output']);self.importer=(lambda *args:import_item(*args,library_index=self.library_index)) if importer is import_item else importer
        self.db=sqlite3.connect(self.home/'queue.sqlite3',timeout=10)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS roots(scope TEXT,root TEXT,PRIMARY KEY(scope,root));
          CREATE TABLE IF NOT EXISTS jobs(scope TEXT,path TEXT,kind TEXT,signature TEXT,ready INTEGER,first_seen REAL,observations INTEGER,state TEXT,attempts INTEGER,next_attempt REAL,message TEXT,results TEXT,updated REAL,PRIMARY KEY(scope,path));
        ''')
        self.db.execute("UPDATE jobs SET state='waiting',first_seen=0,observations=0,message='Recovered interrupted import; output duplicates will be checked' WHERE scope=? AND state='processing'",(self.scope,));self.db.commit()
        self.online=[];self.problems=[];self.active=None
        self.health=Health(self.db,self.scope,settings['output'],self.home,settings['health_days']*86400 if settings['health_enabled'] else 0,settings.get('deep_audio',False))
        self.refresh_file=self.home/('refresh-'+self.scope+'.json');self.refresh_last=0;self.maintenance_last=0;self.update_last=0;self.repair_refs=None;self.repair_refs_at=0
        self.db.execute('CREATE TABLE IF NOT EXISTS auto_repair(scope TEXT,path TEXT,checked REAL,PRIMARY KEY(scope,path))');self.db.commit()
    def close(self):self.db.close()
    def stop(self):return (self.home/'stop.request').exists()
    def paused(self):return (self.home/'pause.request').exists()
    def journal(self,event,**info):
        with (self.home/'events.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'time':time.time(),'scope':self.scope,'event':event,**info},ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
    def row(self,path):return self.db.execute('SELECT * FROM jobs WHERE scope=? AND path=?',(self.scope,path)).fetchone()
    def save_job(self,path,**changes):
        if not changes:return
        keys=list(changes)
        self.db.execute('UPDATE jobs SET '+','.join(k+'=?' for k in keys)+' WHERE scope=? AND path=?',(*[changes[k] for k in keys],self.scope,path));self.db.commit()
    def scan(self,now):
        observed=set();self.online=[];self.problems=[]
        dst=Path(self.cfg['output']);initial=self.cfg['include_existing']
        extra=tuple([Path(self.cfg['backup'])] if self.cfg.get('backup') else [])
        # Scheduled backups may live in a watched Downloads subtree. Never treat their content as new songs.
        from care_center import read
        care=read(self.home.parent/'schedule-settings.json')
        if care.get('backup') and isinstance(care['backup'],str):
            b=Path(canon(care['backup']))
            if b!=dst and not any(Path(r).is_relative_to(b) for r in self.cfg['watch_folders']):extra=(*extra,b)
        for raw in self.cfg['watch_folders']:
            root=Path(raw)
            if not root.is_dir():self.problems.append('Watch folder unavailable: '+raw);continue
            self.online.append(raw)
            baseline=self.db.execute('SELECT 1 FROM roots WHERE scope=? AND root=?',(self.scope,raw)).fetchone() is None
            errors=[]
            try:
                for p,kind in candidates(root,dst,self.home,extra,errors.append):
                    key=canon(p)
                    if key in observed:continue
                    try:sig,ready,_=snapshot_signature(p,kind)
                    except (OSError,Changed) as e:
                        self.problems.append(str(p)+': '+str(e));continue
                    observed.add(key);r=self.row(key)
                    if r is None:
                        state='ignored' if baseline and not initial else 'waiting'
                        self.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(self.scope,key,kind,sig,int(ready),now,1,state,0,0,'Existing at first scan' if state=='ignored' else 'Waiting for stable download','[]',now))
                    elif r['signature']!=sig or r['state']=='missing':
                        self.db.execute("UPDATE jobs SET kind=?,signature=?,ready=?,first_seen=?,observations=1,state='waiting',attempts=0,next_attempt=0,message='Source changed; waiting for stability',results='[]',updated=? WHERE scope=? AND path=?",(kind,sig,int(ready),now,now,self.scope,key))
                    elif r['state']=='waiting':
                        obs=r['observations']+1;first=r['first_seen'] or now
                        state='queued' if ready and obs>=2 and now-first>=self.cfg['settle_seconds'] else 'waiting'
                        self.db.execute('UPDATE jobs SET observations=?,first_seen=?,state=?,message=?,updated=? WHERE scope=? AND path=?',(obs,first,state,'Ready to import' if state=='queued' else 'Waiting for stable download',now,self.scope,key))
                if errors:self.problems.extend(raw+': '+str(e) for e in errors)
                else:self.db.execute('INSERT OR IGNORE INTO roots VALUES(?,?)',(self.scope,raw))
            except OSError as e:self.problems.append(raw+': '+str(e))
            self.db.commit()
        # Mark vanished unfinished jobs only under currently available watch roots.
        for r in self.db.execute("SELECT path,state FROM jobs WHERE scope=? AND state IN ('waiting','queued','retry')",(self.scope,)).fetchall():
            if r['path'] not in observed and any(Path(r['path']).is_relative_to(Path(root)) for root in self.online) and not Path(r['path']).exists():
                self.save_job(r['path'],state='missing',message='Source missing; will wait for reappearance',updated=now)
        return observed
    def report(self,phase,now=None):
        counts=dict(self.db.execute('SELECT state,COUNT(*) FROM jobs WHERE scope=? GROUP BY state',(self.scope,)).fetchall())
        recent=[]
        for r in self.db.execute('SELECT path,kind,state,attempts,message,results,updated FROM jobs WHERE scope=? ORDER BY updated DESC,path LIMIT 250',(self.scope,)):
            d=dict(r);d['results']=json.loads(d['results'])[:50];recent.append(d)
        # Current package may take minutes; status timestamp is not a liveness guarantee.
        def read_status(p):
            try:return json.loads(p.read_text())
            except Exception:return {}
        health_summary=read_status(self.home/'health'/'summary.json')
        if health_summary.get('output')!=self.cfg['output']:health_summary={}
        refresh_status=read_status(self.refresh_file)
        atomic_json(self.home/'status.json',{'version':VERSION,'pid':os.getpid(),'phase':phase,'updated':time.time() if now is None else now,'counts':counts,'active':self.active,'online':self.online,'problems':self.problems,'output':self.cfg['output'],'recent':recent,'scope':self.scope,'health':health_summary,'refresh':refresh_status})
    def retry_failed(self,now):
        self.db.execute("UPDATE jobs SET state='waiting',observations=0,first_seen=?,attempts=0,next_attempt=0,message='Manual retry requested',updated=? WHERE scope=? AND state IN ('failed','retry')",(now,now,self.scope));self.db.commit()
    def maintain(self,now):
        # Never mutate an active game library or when Windows detection fails.
        if now-self.maintenance_last<15:return
        self.maintenance_last=now
        if yarg_running() is not False:return
        from library_ops import Vault,Lock,index_backups
        root=Path(self.cfg['output'])
        if not root.is_dir():return
        h=hashlib.sha256(os.path.normcase(str(root.resolve())).encode()).hexdigest()[:12]
        exists=(root.parent/('.gh2yarg-vault-'+h)).is_dir()
        from care_center import read,safe_backup
        settings=read(self.home.parent/'schedule-settings.json')
        scheduled=settings.get('enabled') and canon(settings.get('root',''))==canon(root) and settings.get('repair')
        auto=(self.cfg.get('auto_repair') and self.cfg.get('backup')) or scheduled
        if not exists and not auto:return
        v=Vault(root)
        with Lock(v):
            v.recover()
            if not auto:return
            row=self.db.execute("SELECT h.path,h.checked FROM health h LEFT JOIN auto_repair a ON h.scope=a.scope AND h.path=a.path WHERE h.scope=? AND h.result IS NOT NULL AND json_extract(h.result,'$.status')='failed' AND (a.checked IS NULL OR a.checked<h.checked) ORDER BY h.checked LIMIT 1",(self.scope,)).fetchone()
            if not row:return
            p=Path(row['path'])
            if self.repair_refs is None or now-self.repair_refs_at>300:
                sources=[self.cfg.get('backup'),root]
                if scheduled:
                    try:
                        _,store=safe_backup(root,settings['backup'])
                        sources.append(store/'objects')
                    except (OSError,ValueError):pass
                self.repair_refs=index_backups(sources);self.repair_refs_at=now
            result=v.repair(p,self.repair_refs,{}) if p.is_dir() else {'status':'skipped','reason':'Packaged songs are not repaired in-place','path':str(p)}
            self.db.execute('INSERT OR REPLACE INTO auto_repair VALUES(?,?,?)',(self.scope,str(p),row['checked']));self.db.commit();self.journal('automatic_repair',**result)
            if result['status']=='repaired':
                self.db.execute('UPDATE health SET due=0 WHERE scope=? AND path=?',(self.scope,str(p)));self.db.commit()
                if self.cfg['auto_refresh']:atomic_json(self.refresh_file,{'state':'pending','message':'Verified automatic repair published'})
    def tick(self,now=None,max_jobs=4):
        now=time.time() if now is None else now
        retry=self.home/'retry.request'
        if retry.exists():retry.unlink(missing_ok=True);self.retry_failed(now)
        observed=self.scan(now)
        include=self.home/'include.request'
        if include.exists():
            include.unlink(missing_ok=True)
            self.db.execute("UPDATE jobs SET state='waiting',observations=0,first_seen=?,attempts=0,next_attempt=0,message='Existing files explicitly queued',updated=? WHERE scope=? AND state='ignored'",(now,now,self.scope));self.db.commit()
        if self.stop():self.report('stopped',now);return 0
        if self.paused():self.report('paused',now);return 0
        ready=self.db.execute("SELECT * FROM jobs WHERE scope=? AND state IN ('queued','retry') AND ready=1 AND next_attempt<=? ORDER BY updated,path",(self.scope,now)).fetchall()
        count=0
        for r in ready:
            if count>=max_jobs or self.stop() or self.paused():break
            key=r['path']
            if key not in observed:continue
            self.active=key
            self.save_job(key,state='processing',attempts=r['attempts']+1,message='Validating and importing staged snapshot',updated=now);self.report('importing')
            try:
                outcome=self.importer(Path(key),r['kind'],r['signature'],self.cfg,lambda:self.stop() or self.paused())
                rows=outcome['results'];states=Counter(x['status'] for x in rows)
                try:self.health.queue_paths([x.get('output') for x in rows if x['status'] in ('organized','repaired')])
                except Exception as e:self.journal('health_queue_error',message=str(e))
                if self.cfg['auto_refresh'] and (states['organized'] or states['repaired']):atomic_json(self.refresh_file,{'state':'pending','message':'New songs added'})
                if outcome.get('interrupted'):state='waiting';msg='Paused or stopped safely; will resume when active';attempts=r['attempts'];next_time=0
                elif states['failed']:
                    state,attempts,next_time,advice=policy([x.get('reason','') for x in rows if x['status']=='failed'],r['attempts']+1,now)
                    msg=f"{states['failed']} song(s) failed; "+advice
                elif states['organized'] or states['repaired']:state='imported';msg=f"{states['organized']+states['repaired']} song(s) added; {states['held']} held for review";attempts=r['attempts']+1;next_time=0
                elif states['held']:state='held';msg=f"{states['held']} song(s) held for instrument/lyric review";attempts=r['attempts']+1;next_time=0
                elif states['excluded']:state='excluded';msg='Same artist and title already present';attempts=r['attempts']+1;next_time=0
                elif states['duplicate']:state='duplicate';msg='Already imported, verified identical output';attempts=r['attempts']+1;next_time=0
                else:state='skipped';msg='No supported song found';attempts=r['attempts']+1;next_time=0
                self.save_job(key,state=state,attempts=attempts,next_attempt=next_time,message=msg,results=json.dumps(rows,ensure_ascii=False),updated=time.time())
                self.journal('job',path=key,state=state,message=msg,results=rows)
            except Changed as e:
                self.save_job(key,state='waiting',observations=0,first_seen=now,attempts=r['attempts'],next_attempt=0,message=str(e),updated=now)
            except BusyError as e:
                self.save_job(key,state='retry',attempts=r['attempts'],next_attempt=now+15,message=str(e),updated=now)
            except Exception as e:
                state,attempts,next_time,advice=policy([str(e)],r['attempts']+1,now)
                self.save_job(key,state=state,attempts=attempts,next_attempt=next_time,message=str(e)+' | '+advice,updated=now)
                self.journal('error',path=key,state=state,message=str(e),traceback=traceback.format_exc())
            finally:self.active=None;count+=1;self.report('monitoring')
        if not self.stop() and not self.paused():
            h=self.home/'health.request';force=h.exists()
            if force:h.unlink(missing_ok=True)
            try:self.health.tick(now,force,max_songs=8,budget_seconds=2.0,should_yield=lambda:self.stop() or self.paused())
            except Exception as e:self.journal('health_error',message=str(e))
            # Process small backup units only after imports; never idle-lock the library.
            if count==0 and not ready:
                try:
                    from scheduled_care import configured
                    configured(self.home,Path(self.cfg['output']),now,lambda:self.stop() or self.paused())
                except BusyError:pass
                except Exception as e:
                    from scheduled_care import task_status
                    task_status(self.home,state='attention',message=str(e))
            try:self.maintain(now)
            except BusyError:pass
            except Exception as e:self.journal('maintenance_error',message=str(e))
            refresh_request=self.home/'refresh.request'
            if refresh_request.exists():
                refresh_request.unlink(missing_ok=True);atomic_json(self.refresh_file,{'state':'pending','message':'Manual refresh requested'})
            if self.refresh_file.exists() and now-self.refresh_last>=15:
                try:
                    pending=json.loads(self.refresh_file.read_text())
                    if pending.get('state')=='pending':
                        result=prepare_refresh();atomic_json(self.refresh_file,result);self.journal('refresh',**result)
                    self.refresh_last=now
                except Exception as e:self.journal('refresh_error',message=str(e))
        if not self.stop() and not self.paused() and now-self.update_last>=900:
            self.update_last=now
            # Releases are staged only. Never restart the running worker here.
            if os.name=='nt' and (self.home.parent/'desktop-current.json').is_file():
                try:
                    from app_update import run_check,read
                    if read(self.home.parent/'update-settings.json').get('enabled'):run_check(self.home.parent)
                    # Daily monitor health trend is independent of desktop visits.
                    from care_center import history
                    h=read(self.home/'health'/'summary.json')
                    if h.get('output')==self.cfg['output']:
                        c=h.get('counts',{});checked=sum(c.values());total=self.db.execute('SELECT count(*) FROM health WHERE scope=?',(self.scope,)).fetchone()[0]
                        history(self.home.parent,self.cfg['output'],{'total':total,'checked':checked,'statuses':c,'groups':h.get('duplicate_groups',0)},now)
                except Exception as e:self.journal('update_error',message=str(e))
        self.report('stopped' if self.stop() else 'paused' if self.paused() else 'monitoring')
        return count
def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--clear-stop',action='store_true');p.add_argument('--once',action='store_true');p.add_argument('--validate-config',action='store_true');a=p.parse_args()
    path=Path(a.config).resolve();home=path.parent;home.mkdir(parents=True,exist_ok=True)
    if a.validate_config:
        try:config(path);return 0
        except Exception as e:print(str(e));return 2
    try:
        with ProcessLock(home/'monitor.lock'):
            if a.clear_stop:(home/'stop.request').unlink(missing_ok=True)
            m=None
            try:
                m=Monitor(config(path),home);m.journal('started')
                while not m.stop():
                    m.tick()
                    if a.once:break
                    until=time.monotonic()+m.cfg['interval_seconds']
                    while time.monotonic()<until and not m.stop():time.sleep(min(.5,max(0,until-time.monotonic())))
                m.report('stopped');m.journal('stopped')
            except Exception as e:
                atomic_json(home/'status.json',{'version':VERSION,'phase':'fatal','pid':os.getpid(),'updated':time.time(),'message':str(e)})
                with (home/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'time':time.time(),'event':'fatal','message':str(e),'traceback':traceback.format_exc()})+'\n')
                return 1
            finally:
                if m:m.close()
    except BusyError:return 0
    return 0
if __name__=='__main__':raise SystemExit(main())

