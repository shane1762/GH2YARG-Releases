"""Incremental read-only audit queue, durable findings, offline duplicate review."""
import os,json,time,csv,tempfile,stat
from pathlib import Path
from collections import Counter
from song_audit import audit
from duplicates import profile, report as duplicate_report
from library_review import write_review
from batch_engine import atomic_json
from audio_diagnostics import analyze
from process_lock import OutputLock,BusyError
MARKERS={'song.ini','notes.mid','notes.chart','gh2yarg_organized.json','gh2yarg_manifest.json'}
def linked(p):
    try:return p.is_symlink() or bool(getattr(p.lstat(),'st_file_attributes',0)&1024)
    except OSError:return True
class Health:
    def __init__(self,db,scope,root,home,period=7*86400,decode=False):
        self.db=db;self.scope=scope;self.root=Path(root);self.home=Path(home)/'health';self.home.mkdir(exist_ok=True);self.period=period;self.decode=decode
        self.last_scan=0;self.last_report=0;self.changed=False;self.manual=self.home/('manual-'+scope+'.request')
        db.execute('CREATE TABLE IF NOT EXISTS health(scope TEXT,path TEXT,checked REAL NOT NULL,due REAL NOT NULL,result TEXT,PRIMARY KEY(scope,path))');db.commit()
    def inventory(self,now):
        if not self.root.is_dir() or linked(self.root):return
        found=set()
        for base,dirs,files in os.walk(self.root,followlinks=False):
            p=Path(base);dirs[:]=[x for x in dirs if x!='_GH2YARG' and not x.startswith('.gh2yarg-') and not linked(p/x)]
            if any(n.lower() in MARKERS for n in files):found.add(str(p))
            for n in files:
                if n.lower().endswith('.sng') and not linked(p/n):found.add(str(p/n))
        for p in found:self.db.execute('INSERT OR IGNORE INTO health VALUES(?,?,0,0,NULL)',(self.scope,p))
        for p, in self.db.execute('SELECT path FROM health WHERE scope=?',(self.scope,)).fetchall():
            if p not in found and not Path(p).exists():self.db.execute('DELETE FROM health WHERE scope=? AND path=?',(self.scope,p))
        self.db.commit();self.last_scan=now;self.changed=True
    def queue_paths(self,paths):
        """Schedule just-committed songs immediately, without rescanning the full library."""
        root=self.root.resolve()
        for raw in paths:
            if not isinstance(raw,str) or not raw:continue
            try:
                original=Path(raw).absolute()
                if linked(original) or any(linked(x) for x in original.parents if x!=root and x.is_relative_to(root)):continue
                p=original.resolve()
                if p==root or not p.is_relative_to(root) or not p.exists() or linked(p):continue
                if any(linked(x) for x in p.parents if x!=root and x.is_relative_to(root)):continue
                self.db.execute('INSERT OR IGNORE INTO health VALUES(?,?,0,0,NULL)',(self.scope,str(p)))
                self.db.execute('UPDATE health SET due=0 WHERE scope=? AND path=?',(self.scope,str(p)))
                self.changed=True
            except (OSError,ValueError):continue
        self.db.commit()
    def force(self,now):
        self.inventory(now);self.db.execute('UPDATE health SET due=0 WHERE scope=?',(self.scope,));self.db.commit()
    def inspect(self,path):
        def check(folder):
            if any(linked(x) for x in folder.rglob('*')):raise ValueError('Linked song contents; check manually')
            a=audit(folder);m=a.get('metadata',{});row={'source':str(path),'song':m.get('artist','Unknown')+' - '+m.get('name',path.stem),'audit':{k:v for k,v in a.items() if k!='expected'},'warnings':a['warnings'],'status':'failed' if a['issues'] else 'warning' if a['warnings'] else 'healthy'}
            if a['issues']:row['reason']='; '.join(i['file']+': '+i['detail'] for i in a['issues'])
            try:
                p=profile(folder);p['folder']=str(path);p['integrity']='failed' if a['issues'] else 'verified' if a['expected'] else 'structural check';p['quality']['integrity']=p['integrity'];p['audio_audit']=a['audio'];p['signal']={n:analyze(folder/n,info,self.decode) for n,info in a['audio'].items()}
                if self.decode:
                    from audio_match import fingerprint
                    for n,info in p['signal'].items():
                        if n.lower().startswith(('song.','guitar.','vocals.')):
                            fp=fingerprint(folder/n)
                            if fp:info['fingerprint']=fp
                from library_ops import tree_hash
                p['tree_hash']=tree_hash(path)
                row['profile']=p
            except Exception:pass
            return row
        try:
            if linked(path):raise ValueError('Linked or missing path')
            if path.is_file():
                from sng import extract
                with tempfile.TemporaryDirectory(prefix='gh2yarg-health-') as t:extract(path,Path(t));return check(Path(t))
            return check(path)
        except Exception as e:return {'source':str(path),'song':path.name,'status':'failed','reason':str(e)}
    def tick(self,now,force=False,max_songs=1,budget_seconds=None,should_yield=None):
        if force:self.manual.touch()
        if not self.period and not self.manual.exists():return
        if not self.root.is_dir():return
        try:
            if force:self.force(now)
            elif not self.last_scan or now-self.last_scan>300:self.inventory(now)
            jobs=self.db.execute('SELECT path FROM health WHERE scope=? AND due<=? ORDER BY due,path LIMIT ?',(self.scope,now,max_songs)).fetchall()
            if jobs:
                control=self.root/'_GH2YARG';control.mkdir(exist_ok=True)
                with OutputLockContext(control):
                    started=time.monotonic()
                    for index,(p,) in enumerate(jobs):
                        if index and ((budget_seconds is not None and time.monotonic()-started>=budget_seconds) or (should_yield and should_yield())):break
                        row=self.inspect(Path(p));self.db.execute('UPDATE health SET checked=?,due=?,result=? WHERE scope=? AND path=?',(now,now+(self.period or 7*86400),json.dumps(row,ensure_ascii=False),self.scope,p));self.db.commit();self.changed=True
            pending=self.db.execute('SELECT count(*) FROM health WHERE scope=? AND due<=?',(self.scope,now)).fetchone()[0]
            total=self.db.execute('SELECT count(*) FROM health WHERE scope=?',(self.scope,)).fetchone()[0]
            interval=300 if total>=10000 else 60
            if self.changed and (not self.last_report or now-self.last_report>=interval or not pending):self.publish(now,pending)
            if not pending:self.manual.unlink(missing_ok=True)
        except BusyError:return
    def publish(self,now,pending):
        rows=[json.loads(r[0]) for r in self.db.execute('SELECT result FROM health WHERE scope=? AND result IS NOT NULL ORDER BY path',(self.scope,))]
        counts=dict(Counter(r['status'] for r in rows));doc={'source':str(self.root),'operation':'health','scan_only':True,'counts':counts,'results':rows,'pending':pending,'updated':now}
        groups=duplicate_report(rows,self.root,self.home,scan_existing=False)
        write_review(self.home,doc,groups);atomic_json(self.home/'health.json',doc)
        atomic_json(self.home/'summary.json',{'counts':counts,'pending':pending,'duplicate_groups':len(groups),'updated':now,'output':str(self.root)})
        from dashboard import write_dashboard
        write_dashboard(self.home,doc,groups)
        self.changed=False;self.last_report=now
class OutputLockContext:
    def __init__(self,control):self.lock=OutputLock(control)
    def __enter__(self):return self.lock.acquire()
    def __exit__(self,*args):self.lock.release()
