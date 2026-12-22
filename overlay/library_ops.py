"""Verified, reversible folder transactions. No destructive deletion of backed-up songs."""
import os, json, time, uuid, hashlib, shutil, tempfile
from pathlib import Path
from song_audit import sha,audit,expected_hashes
from organizer import repair_hashes,recover_metadata
from batch_engine import atomic_json
from process_lock import OutputLock
from yarg_refresh import running
def linked(p):
    try:return p.is_symlink() or bool(getattr(p.lstat(),'st_file_attributes',0)&1024)
    except OSError:return True
def tree_hash(p):
    if linked(p):raise ValueError('Missing or linked song')
    if p.is_file():return 'file-sha256:'+sha(p)
    if not p.is_dir():raise ValueError('Missing song directory')
    entries=[]
    for x in sorted(p.rglob('*')):
        if linked(x):raise ValueError('Linked song content')
        rel=x.relative_to(p).as_posix()
        if x.is_file():entries.append((rel,sha(x)))
        elif x.is_dir():entries.append((rel,None))
        else:raise ValueError('Unsupported special file')
    return hashlib.sha256(json.dumps(entries,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
def identity(p):
    from song_audit import metadata
    from duplicates import norm
    if p.is_file():
        from sng import extract
        with tempfile.TemporaryDirectory(prefix='gh2yarg-identity-') as t:
            extract(p,Path(t));return identity(Path(t))
    s=metadata(p/'song.ini')[0]['song'];return norm(s['artist'])+'|'+norm(s['name'])
def audit_song(p):
    if p.is_file():
        from sng import extract
        with tempfile.TemporaryDirectory(prefix='gh2yarg-audit-') as t:
            extract(p,Path(t));return audit(Path(t))
    return audit(p)
class Vault:
    def __init__(self,root,check=running):
        self.root=Path(root).absolute()
        if self.root==self.root.parent or not self.root.is_dir() or linked(self.root) or any(linked(p) for p in self.root.parents):raise ValueError('Select a normal library folder, not drive root or linked path')
        # Outside selected library; never a YARG song folder in the active tree.
        h=hashlib.sha256(os.path.normcase(str(self.root.resolve())).encode()).hexdigest()[:12]
        self.home=self.root.parent/('.gh2yarg-vault-'+h);self.home.mkdir(exist_ok=True)
        if linked(self.home):raise ValueError('Vault path is linked')
        self.control=self.root/'_GH2YARG';self.control.mkdir(exist_ok=True)
        if linked(self.control):raise ValueError('Library control path is linked')
        self.check=check
    def safe(self,p,exists=True):
        p=Path(p).absolute()
        if p==self.root or not p.is_relative_to(self.root) or '_GH2YARG' in p.relative_to(self.root).parts or any(x.startswith('.gh2yarg-') for x in p.relative_to(self.root).parts):
            raise ValueError('Path is not a song within selected library')
        if p.resolve()!=p or any(linked(q) for q in p.parents if q.is_relative_to(self.root)):raise ValueError('Linked or noncanonical song path')
        if exists and (linked(p) or not (p.is_dir() or p.is_file() and p.suffix.lower()=='.sng')):raise ValueError('Song folder or SNG missing or linked')
        if exists and p.is_dir() and any(x.parent!=p for x in p.rglob('song.ini')):raise ValueError('Nested song folder; refusing to move parent')
        return p
    def idle(self):
        if self.check() is not False:raise ValueError('Close YARG before changing existing songs (process status must be confirmed)')
    def write(self,tx,record):atomic_json(tx/'journal.json',record)
    def history(self):
        rows=[]
        for tx in sorted(self.home.iterdir()):
            if not tx.is_dir() or linked(tx):continue
            try:
                r=json.loads((tx/'journal.json').read_text());r['id']=tx.name;rows.append(r)
            except Exception:continue
        return sorted(rows,key=lambda r:r['created'],reverse=True)
    def create(self,kind,p,before,after=None,preferred=None):
        tx=self.home/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:12]);tx.mkdir()
        r={'schema':1,'kind':kind,'path':str(p),'before':before,'after':after,'preferred':str(preferred) if preferred else None,'state':'prepared','created':time.time()}
        self.write(tx,r);return tx,r
    def recover_one(self,tx,r):
        p=self.safe(r['path'],False);old=tx/'original';stage=tx/'stage'
        # A prepared operation never discards data. Infer attempted moves by
        # path+fingerprint rather than trusting a write that may have been interrupted.
        if r['state'] in ('committed','undone','aborted','conflict'):return
        if r['state']=='undoing':
            # Any moved replacement is retained in "undone-replacement".
            saved=tx/'undone-replacement'
            if p.exists() and tree_hash(p)==r['before'] and not old.exists():r['state']='undone'
            elif not p.exists() and old.exists() and tree_hash(old)==r['before']:
                old.rename(p);r['state']='undone'
            elif p.exists() and old.exists() and tree_hash(old)==r['before'] and tree_hash(p)==r.get('after') and not saved.exists():
                p.rename(saved);old.rename(p);r['state']='undone'
            else:r['state']='conflict'
        elif old.exists():
            if tree_hash(old)!=r['before']:r['state']='conflict'
            elif not p.exists():
                old.rename(p);r['state']='aborted'
            elif r['after'] and tree_hash(p)==r['after']:r['state']='committed'
            else:r['state']='conflict'
        elif p.exists() and tree_hash(p)==r['before']:r['state']='aborted'
        else:r['state']='conflict'
        self.write(tx,r)
        if r['state']=='aborted' and stage.is_dir() and not linked(stage):shutil.rmtree(stage)
    def recover(self):
        self.idle()
        for row in self.history():
            if row['state'] not in ('committed','undone','aborted','conflict'):self.recover_one(self.home/row['id'],row)
    def repair(self,p,refs,cache):
        self.idle();p=self.safe(p)
        if not p.is_dir():raise ValueError('In-place repair requires a loose song folder')
        before=tree_hash(p);a=audit(p)
        if not a['issues']:return {'status':'healthy','path':str(p)}
        # Stage first, exact backed-up bytes only; no guessing damaged notes.
        tx,r=self.create('repair',p,before);stage=tx/'stage'
        try:
            shutil.copytree(p,stage)
            if tree_hash(stage)!=before:raise ValueError('Source changed while staging')
            expected=expected_hashes(stage);fixes=repair_hashes(stage,expected,refs,cache)
            if 'song.ini' not in expected:fixes+=recover_metadata(stage,refs)
            if not fixes or audit(stage)['issues']:raise ValueError('No complete verified repair available')
            r['after']=tree_hash(stage);r['repairs']=fixes;self.write(tx,r)
            self.idle()
            if tree_hash(p)!=before:raise ValueError('Song changed during repair')
            p.rename(tx/'original');r['state']='original_moved';self.write(tx,r)
            stage.rename(p);r['state']='committed';self.write(tx,r)
            return {'status':'repaired','path':str(p),'id':tx.name,'repairs':fixes}
        except Exception as e:
            self.recover_one(tx,r);return {'status':'failed','path':str(p),'reason':str(e),'id':tx.name}
    def replace_incomplete(self,p,replacement):
        """Caller owns library lock. Journaled swap with standard repair undo."""
        from duplicates import profile
        from preflight_index import can_replace
        self.idle();p=self.safe(p)
        if not p.is_dir() or identity(p)!=identity(replacement):raise ValueError('Replacement identity mismatch')
        before=tree_hash(p);new_hash=tree_hash(replacement)
        if audit(p)['issues'] or audit(replacement)['issues'] or not can_replace(profile(p),profile(replacement)):raise ValueError('Replacement no longer qualifies')
        tx,r=self.create('repair',p,before,new_hash);stage=tx/'stage'
        try:
            shutil.copytree(replacement,stage)
            if tree_hash(stage)!=new_hash:raise ValueError('Replacement changed while staging')
            self.idle()
            if tree_hash(p)!=before:raise ValueError('Original changed while staging')
            p.rename(tx/'original');r['state']='original_moved';self.write(tx,r)
            stage.rename(p);r['state']='committed';self.write(tx,r)
            return tx.name
        except Exception:
            self.recover_one(tx,r);raise
    def archive(self,p,preferred,before,preferred_hash):
        self.idle();p=self.safe(p);preferred=self.safe(preferred)
        if p==preferred or p.is_relative_to(preferred) or preferred.is_relative_to(p):raise ValueError('Preferred and alternate must be distinct song folders')
        if identity(p)!=identity(preferred):raise ValueError('Songs do not have matching artist and title')
        if tree_hash(preferred)!=preferred_hash or tree_hash(p)!=before:raise ValueError('Library has changed since selection; refresh dashboard')
        if audit_song(preferred)['issues']:raise ValueError('Preferred version failed validation')
        tx,r=self.create('archive',p,before,preferred=preferred)
        try:
            self.idle()
            if tree_hash(preferred)!=preferred_hash or tree_hash(p)!=before:raise ValueError('Library changed before archive')
            p.rename(tx/'original');r['state']='committed';self.write(tx,r);return {'status':'archived','path':str(p),'id':tx.name}
        except Exception:
            self.recover_one(tx,r);raise
    def undo(self,ident):
        self.idle()
        if not isinstance(ident,str) or Path(ident).name!=ident or ident in ('.','..'):raise ValueError('Invalid transaction ID')
        tx=self.home/ident
        if linked(tx):raise ValueError('Transaction is linked or missing')
        r=json.loads((tx/'journal.json').read_text());p=self.safe(r['path'],False);old=tx/'original'
        if r['state']!='committed' or tree_hash(old)!=r['before']:raise ValueError('Transaction unavailable or backup changed')
        if r['kind']=='repair':
            if not p.exists() or tree_hash(p)!=r['after']:raise ValueError('Current song changed; will not overwrite')
        elif p.exists():raise ValueError('Original path is occupied; will not overwrite')
        self.idle();r['state']='undoing';self.write(tx,r)
        self.recover_one(tx,r)
        if r['state']!='undone':raise ValueError('Undo needs manual review')
        return {'status':'undone','path':str(p),'id':ident}
class Lock:
    def __init__(self,vault):self.lock=OutputLock(vault.control)
    def __enter__(self):self.lock.acquire();return self
    def __exit__(self,*a):self.lock.release()
def index_backups(paths):
    from song_audit import AUDIO_EXT
    found={}
    for root in paths:
        if not root:continue
        root=Path(root)
        if not root.is_dir() or linked(root):continue
        for base,dirs,files in os.walk(root,followlinks=False):
            p=Path(base);dirs[:]=[d for d in dirs if d!='_GH2YARG' and not d.startswith('.gh2yarg-') and not linked(p/d)]
            for n in files:
                f=p/n
                if not linked(f) and (n.lower() in ('song.ini','notes.mid','notes.chart') or f.suffix.lower() in AUDIO_EXT):found.setdefault(n.casefold(),[]).append(f)
    return found
