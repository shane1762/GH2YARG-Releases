"""Versioned, asynchronous monitor handover. Never terminate a conversion worker."""
import ctypes,json,os,re,shutil,subprocess,sys,time,uuid
from pathlib import Path
from batch_engine import atomic_json
from process_lock import ProcessLock,BusyError
ROOT=Path(__file__).resolve().parent
VERSION='2.9'
APP='MonitorApp-v29'
OLD=re.compile(r'MonitorApp-v(?:08|09|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28)$',re.I)

def read(path):
    try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return {}

def stage(source,base):
    target=base/APP
    if (target/'installed-v29.ok').is_file() and (target/'upgrade.py').is_file() and (target/'runtime/pythonw.exe').is_file():return target
    if target.exists():raise RuntimeError('Incomplete v2.9 monitor installation; see upgrade log.')
    tmp=base/(APP+'-'+uuid.uuid4().hex+'.tmp')
    try:
        shutil.copytree(source,tmp,ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('runtime/python.exe','runtime/pythonw.exe','monitor.py','Tray.ps1','upgrade.py'):
            if not (tmp/name).is_file():raise RuntimeError('Missing '+name)
        (tmp/'installed-v29.ok').write_text(VERSION);tmp.rename(target)
    finally:
        if tmp.exists():shutil.rmtree(tmp,ignore_errors=True)
    return target

def process_image(pid):
    if os.name!='nt':return None
    try:
        from ctypes import wintypes
        k=ctypes.WinDLL('kernel32',use_last_error=True);k.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD);k.OpenProcess.restype=wintypes.HANDLE;k.CloseHandle.argtypes=(wintypes.HANDLE,)
        k.QueryFullProcessImageNameW.argtypes=(wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD));k.QueryFullProcessImageNameW.restype=wintypes.BOOL
        h=k.OpenProcess(0x1000,False,int(pid));buf=ctypes.create_unicode_buffer(32768);n=wintypes.DWORD(len(buf))
        if not h:return None
        try:return Path(buf.value) if k.QueryFullProcessImageNameW(h,0,buf,ctypes.byref(n)) else None
        finally:k.CloseHandle(h)
    except (OSError,TypeError,ValueError):return None

def worker_app(status,base,image=process_image):
    p=image(status.get('pid'))
    if p is None:return None
    p=Path(p);app=p.parent.parent
    if p.name.casefold()!='pythonw.exe' or p.parent.name.casefold()!='runtime' or app.parent.resolve()!=base.resolve():return None
    return app if OLD.fullmatch(app.name) or app.name==APP else None

def lock_busy(home):
    try:
        with ProcessLock(home/'monitor.lock'):return False
    except BusyError:return True

def run_worker(app,home):
    return subprocess.Popen([str(app/'runtime/pythonw.exe'),str(app/'monitor.py'),'--config',str(home/'config.json'),'--clear-stop'],cwd=app,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

def handover(base,home,target,*,image=process_image,busy=lock_busy,start=run_worker,sleep=time.sleep,clock=time.monotonic,timeout=1800):
    """Return state; old worker is allowed to finish naturally. Preserve pause and config."""
    status=read(home/'status.json');old=worker_app(status,base,image)
    if old==target:return 'already-current'
    flag=home/'stop.request'
    if flag.exists():return 'stopped-by-user'
    if not old:return 'worker-unidentified' if busy(home) else 'already-stopped'
    if status.get('phase') in ('stopped','fatal'):return 'already-stopped'
    # Exclusive creation: never overwrite a user stop request.
    token='upgrade-'+uuid.uuid4().hex
    try:
        with flag.open('x') as f:f.write(token)
    except FileExistsError:return 'stopped-by-user'
    deadline=clock()+timeout
    def ours():
        try:return flag.read_text()==token
        except OSError:return False
    while busy(home) or worker_app(status,base,image)==old:
        if not ours():return 'stop-request-changed'
        if clock()>=deadline:
            if ours():flag.unlink(missing_ok=True)
            # Do not terminate a worker or start a competing process.
            return 'deferred-timeout'
        sleep(.5)
    if not ours():return 'stop-request-changed'
    try:
        child=start(target,home);end=clock()+30
        while clock()<end:
            s=read(home/'status.json')
            if s.get('pid')==child.pid and s.get('version')==VERSION and s.get('phase') not in ('stopped','fatal') and busy(home):return 'upgraded'
            if child.poll() is not None:break
            sleep(.5)
        # A still running new process must not be raced by rollback.
        if child.poll() is None or busy(home):return 'new-worker-start-pending'
        if flag.exists() and not ours():return 'stopped-by-user'
        start(old,home);return 'rolled-back'
    except Exception:
        if not busy(home) and (not flag.exists() or ours()):start(old,home);return 'rolled-back'
        raise

def finish_tray(base,target):
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    # Only retire prior GH2YARG tray PowerShell processes, never worker PIDs.
    subprocess.run([str(ps),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(target/'UpgradeTray.ps1')],cwd=target,creationflags=subprocess.CREATE_NO_WINDOW,timeout=30,check=True)

def background(base):
    home=base/'Monitor';target=base/APP;out=home/'upgrade.json'
    try:
        with ProcessLock(home/'upgrade.lock'):
            atomic_json(out,{'state':'checking','pid':os.getpid(),'updated':time.time(),'message':'Checking the installed monitor…'})
            from monitor import config
            config(home/'config.json')
            atomic_json(out,{'state':'waiting','pid':os.getpid(),'updated':time.time(),'message':'Updating monitor automatically. Any active conversion will finish first.'})
            state=handover(base,home,target)
            if state in ('upgraded','already-current','already-stopped','stopped-by-user'):
                finish_tray(base,target)
            messages={'upgraded':'Monitor updated automatically; previous settings and queue retained.','already-current':'Monitor is up to date.','already-stopped':'Monitor updated; it remains stopped.','stopped-by-user':'Monitor remains stopped; startup shortcut updated.','rolled-back':'New monitor failed to start; previous monitor restored.','deferred-timeout':'Update deferred: active worker did not finish in time. Reopen GH2YARG later.','worker-unidentified':'Update deferred: monitor identity could not be verified.','new-worker-start-pending':'New monitor is starting; check Automation for status.','stop-request-changed':'Update deferred: stop request changed.'}
            atomic_json(out,{'state':state,'message':messages.get(state,state)})
    except BusyError:pass
    except Exception as e:atomic_json(out,{'state':'error','message':'Monitor update could not finish: '+str(e)})

def schedule(base,source=ROOT):
    if os.name!='nt':return
    base=Path(base);home=base/'Monitor'
    if not (home/'config.json').is_file() or not any(p.is_dir() and OLD.fullmatch(p.name) for p in base.glob('MonitorApp-v*')):return
    if read(home/'upgrade.json').get('state') in ('upgraded','already-current','already-stopped','stopped-by-user') and (base/APP/'installed-v29.ok').is_file():
        # Retry if an old worker was started from an old shortcut later.
        if not OLD.fullmatch((worker_app(read(home/'status.json'),base) or Path('none')).name):return
    try:
        with ProcessLock(home/'upgrade-stage.lock'):
            target=stage(source,base)
            subprocess.Popen([str(target/'runtime/pythonw.exe'),str(target/'upgrade.py'),'--background',str(base)],cwd=target,creationflags=subprocess.CREATE_NO_WINDOW)
    except BusyError:pass
    except Exception as e:atomic_json(home/'upgrade.json',{'state':'error','message':str(e)})
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--background':background(Path(sys.argv[2]))

