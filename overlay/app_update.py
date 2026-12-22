"""Opt-in local release channel. No remote endpoint or unsigned network downloads.
The user explicitly trusts a dedicated release folder, not their Downloads directory.
Future releases are ZIP payloads with a version/size/SHA256 manifest alongside them.
"""
import argparse,hashlib,json,os,re,shutil,subprocess,sys,tempfile,time,zipfile,uuid
from pathlib import Path,PurePosixPath
from process_lock import ProcessLock,BusyError
from batch_engine import VERSION,atomic_json
from health import linked
ROOT=Path(__file__).resolve().parent
def version(v):
    if not re.fullmatch(r'[0-9]{1,4}\.[0-9]{1,4}',str(v)):raise ValueError('Invalid release version')
    return tuple(map(int,v.split('.')))
def appname(v):version(v);return 'DesktopApp-'+v
def read(p):
    try:return json.loads(Path(p).read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return {}
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def require_payload(p,v):
    for f in ('offline_start.py','app_update.py','Launcher.ps1','runtime/python.exe','runtime/pythonw.exe','batch_engine.py'):
        if not (p/f).is_file() or linked(p/f):raise ValueError('Missing payload file '+f)
    if not re.search(r"(?m)^VERSION=['\"]"+re.escape(v)+r"['\"]", (p/'batch_engine.py').read_text(encoding='utf-8-sig')):raise ValueError('Payload version mismatch')
def selfcheck(p):
    exe=p/'runtime/python.exe' if os.name=='nt' else Path(sys.executable)
    r=subprocess.run([str(exe),str(p/'offline_start.py'),'--self-check'],cwd=p,capture_output=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if r.returncode:raise ValueError('Candidate self-check failed: '+r.stderr.decode(errors='replace')[-500:])
def install(source,base,v=VERSION):
    target=base/appname(v)
    if target.exists():
        require_payload(target,v);return target
    tmp=base/('.desktop-stage-'+uuid.uuid4().hex)
    try:
        shutil.copytree(source,tmp,ignore=shutil.ignore_patterns('__pycache__'));require_payload(tmp,v);tmp.rename(target)
    finally:
        if tmp.exists():shutil.rmtree(tmp,ignore_errors=True)
    return target
def initialize(base,source=ROOT):
    base.mkdir(parents=True,exist_ok=True)
    with ProcessLock(base/'app-update.lock'):
        target=install(source,base)
        cur=read(base/'desktop-current.json')
        if not cur.get('version') or version(cur['version'])<version(VERSION):
            atomic_json(base/'desktop-current.json',{'version':VERSION,'previous':cur.get('version')})
        return target
def unpack(zip_path,dst):
    with zipfile.ZipFile(zip_path) as z:
        seen=set();total=0
        for i in z.infolist():
            name=i.filename;parts=PurePosixPath(name).parts
            if not parts or name.startswith('/') or '\\' in name or any(x in ('.','..') or ':' in x or x.endswith((' ','.')) or x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))} for x in parts) or (i.external_attr>>16)&0o170000==0o120000:raise ValueError('Unsafe update archive entry')
            key='/'.join(parts).casefold()
            if key in seen:raise ValueError('Duplicate archive path')
            seen.add(key);total+=i.file_size
            if len(seen)>5000 or total>300*1024**2:raise ValueError('Update package exceeds limits')
        z.extractall(dst)
def check(base,validator=selfcheck):
    cur=read(base/'desktop-current.json');current=cur.get('version',VERSION)
    cfg=read(base/'update-settings.json')
    if cfg.get("enabled") and cfg.get("channel")=="github":
        return check_remote(base,cur,validator)
    if not cfg.get('enabled') or not cfg.get('folder'):return {'state':'disabled','message':'No trusted release folder configured.'}
    folder=Path(cfg['folder']).absolute()
    if not folder.is_dir() or any(linked(p) for p in (folder,*folder.parents)):raise ValueError('Trusted release folder unavailable or linked')
    offers=[]
    for m in folder.glob('GH2YARG_*.release.json'):
        if linked(m) or m.stat().st_size>16384:continue
        d=read(m)
        try:
            v=d['version']
            if version(v)<=version(current) or v==cur.get('blocked'):continue
            if d.get('package')!='GH2YARG_v'+v+'.update.zip':continue
            offers.append((version(v),d))
        except (KeyError,ValueError,TypeError):continue
    if cur.get('pending'):return {'state':'staged','message':'A verified update is ready for the next launch.','version':current}
    if not offers:return {'state':'current','message':'No newer release in trusted folder.','version':current}
    d=max(offers,key=lambda x:x[0])[1];v=d['version'];src=folder/d['package'];target=base/appname(v)
    if linked(src) or not src.is_file() or src.stat().st_size!=d.get('size') or src.stat().st_size>150*1024**2:raise ValueError('Update package missing, incomplete or too large')
    return stage_offer(base,cur,d,lambda payload:shutil.copy2(src,payload),validator)
def check_remote(base,cur,validator=selfcheck,fetch=None):
    from remote_release import offer,download,NoRelease
    if cur.get('pending'):return {'state':'staged','message':'A verified update is ready for the next launch.','version':cur['version']}
    fetch=fetch or download
    try:found=offer(cur.get('version',VERSION),cur.get('blocked'),version,fetch)
    except NoRelease as e:return {'state':'not-published','message':str(e),'version':cur.get('version',VERSION)}
    if not found:return {'state':'current','message':'GitHub release channel is up to date.','version':cur.get('version',VERSION)}
    d,url=found
    return stage_offer(base,cur,d,lambda payload:fetch(url,d['size'],payload),validator)
def stage_offer(base,cur,d,copy,validator):
    from release_signature import verify
    verify(d)
    v=d['version'];current=cur.get('version',VERSION);target=base/appname(v)
    tmp=Path(tempfile.mkdtemp(prefix='.update-',dir=base))
    try:
        payload=tmp/'package.zip';copy(payload)
        if payload.stat().st_size!=d.get('size') or digest(payload)!=d.get('sha256'):raise ValueError('Update checksum mismatch; current version retained')
        stage=tmp/'payload';stage.mkdir();unpack(payload,stage);require_payload(stage,v);validator(stage)
        if target.exists():
            # A crash may have occurred after rename but before the pointer write.
            # Compare complete payload bytes, never reuse a different target.
            def hashes(folder):
                return {p.relative_to(folder).as_posix():digest(p) for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
            if linked(target) or any(linked(p) for p in target.rglob('*')) or hashes(stage)!=hashes(target):raise ValueError('Existing version folder differs from verified payload')
            validator(target)
        else:stage.rename(target)
        atomic_json(base/'desktop-current.json',{'version':v,'previous':current,'pending':True})
        return {'state':'staged','version':v,'message':'Update verified. Next launch uses the new version; old version retained.'}
    finally:shutil.rmtree(tmp,ignore_errors=True)
def run_check(base):
    try:
        with ProcessLock(base/'app-update.lock'):r=check(base);atomic_json(base/'update-status.json',r);return r
    except BusyError:return {'state':'busy'}
    except Exception as e:
        r={'state':'error','message':str(e)};atomic_json(base/'update-status.json',r);return r
def launch(base):
    try:
        with ProcessLock(base/'desktop-launch.lock'):
            return launch_locked(base)
    except BusyError:
        return 0
def launch_locked(base):
    cfg=read(base/'update-settings.json')
    # Internet availability must never block starting the desktop. Its periodic
    # updater checks the feed after the window opens. Local checks are quick.
    if cfg.get('channel')!='github':run_check(base)
    cur=read(base/'desktop-current.json');v=cur.get('version',VERSION)
    marker=base/('.desktop-ready-'+uuid.uuid4().hex)
    def start(ver):
        p=base/appname(ver);require_payload(p,ver)
        env=dict(os.environ,GH2YARG_READY_FILE=str(marker))
        return subprocess.run([str(p/'runtime/pythonw.exe'),str(p/'offline_start.py'),'--installed'],cwd=p,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).returncode
    try:
        try:code=start(v)
        except Exception:code=1
        ready=marker.is_file()
        prev=cur.get('previous')
        rollback=bool(code and cur.get('pending') and prev and not ready)
        lock=ProcessLock(base/'app-update.lock')
        deadline=time.monotonic()+30
        while True:
            try:lock.acquire();break
            except BusyError:
                if time.monotonic()>=deadline:return code
                time.sleep(.2)
        try:
            latest=read(base/'desktop-current.json')
            if latest.get('version')==v and latest.get('pending'):
                if rollback:
                    atomic_json(base/'desktop-current.json',{'version':prev,'blocked':v})
                    atomic_json(base/'update-status.json',{'state':'rolled-back','message':'New app returned a startup error; previous desktop version restored.'})
                elif not code or ready:
                    latest.pop('pending',None);atomic_json(base/'desktop-current.json',latest)
        finally:lock.release()
        if rollback:return start(prev)
        return code
    finally:marker.unlink(missing_ok=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--base',required=True);p.add_argument('--check',action='store_true');p.add_argument('--launch',action='store_true');p.add_argument('--configure');a=p.parse_args();base=Path(a.base)
    if a.configure is not None:
        if a.configure and not Path(a.configure).is_dir():raise ValueError('Folder missing')
        atomic_json(base/'update-settings.json',{'enabled':bool(a.configure),'folder':a.configure});return 0
    if a.check:run_check(base);return 0
    if a.launch:return launch(base)
if __name__=='__main__':raise SystemExit(main())
