import json,os,tempfile,shutil,hashlib,subprocess,time,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app_update import run_check,read,launch,install,check_remote,version,digest
from batch_engine import atomic_json
from remote_release import download,offer,REPO
from release_signature import verify
def windows_ui_smoke(base,payload):
    # Isolated LocalAppData. Never start a background monitor or touch a real library.
    profile=base/'ui-profile';home=profile/'GH2YARG';home.mkdir(parents=True)
    atomic_json(home/'ui-settings.json',{'setup_done':True})
    atomic_json(home/'update-settings.json',{'enabled':False})
    marker=base/'runner-ui-ready';log=base/'runner-ui.log'
    env=dict(os.environ,LOCALAPPDATA=str(profile),GH2YARG_READY_FILE=str(marker))
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    with log.open('wb') as f:
        proc=subprocess.Popen([str(ps),'-NoProfile','-NonInteractive','-STA','-ExecutionPolicy','Bypass','-File',str(payload/'Launcher.ps1')],cwd=payload,env=env,stdout=f,stderr=subprocess.STDOUT)
        try:
            end=time.monotonic()+45
            while not marker.is_file() and proc.poll() is None and time.monotonic()<end:time.sleep(.25)
            if not marker.is_file():raise RuntimeError('Windows UI did not signal ready: '+log.read_text(errors='replace')[-3000:])
            print('Actual Windows graphical startup reached the ready marker',flush=True)
        finally:
            if proc.poll() is None:
                subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True,timeout=15)
                proc.wait(timeout=15)
def main():
    expected,previous,prior_folder=sys.argv[1:4] if len(sys.argv)==4 else ('1.8','1.7','v17')
    print('Fetching public latest metadata and signed manifest',flush=True)
    d,url=offer(previous,None,version)
    assert d['version']==expected
    verify(d)
    print('Release signature validated against pinned public key',flush=True)
    with tempfile.TemporaryDirectory(prefix='gh2yarg-live-') as tmp:
        base=Path(tmp);install(Path(prior_folder).resolve(),base,previous)
        atomic_json(base/'desktop-current.json',{'version':previous})
        atomic_json(base/'update-settings.json',{'enabled':True,'channel':'github'})
        # Settings and monitor queue survive updater.
        mon=base/'Monitor';mon.mkdir();(mon/'config.json').write_text('{"test":true}')
        src=base/'source';src.mkdir();(src/'original.txt').write_text('original')
        result=run_check(base)
        print('Public download and staging:',result,flush=True);assert result['state']=='staged',result
        p=read(base/'desktop-current.json');assert p=={'version':expected,'previous':previous,'pending':True}
        assert (base/('DesktopApp-'+previous)).is_dir() and (base/('DesktopApp-'+expected)).is_dir()
        assert run_check(base)['state']=='staged'
        if os.name=='nt':windows_ui_smoke(base,base/('DesktopApp-'+expected))
        def success(*a,**kw):
            Path(kw['env']['GH2YARG_READY_FILE']).write_text('ready');return SimpleNamespace(returncode=0)
        with patch('app_update.subprocess.run',side_effect=success):assert launch(base)==0
        assert read(base/'desktop-current.json')=={'version':expected,'previous':previous}
        assert run_check(base)['state']=='current'
        print('Simulated UI readiness commits activation; repeat checks current',flush=True)
        atomic_json(base/'desktop-current.json',p)
        with patch('app_update.subprocess.run',side_effect=[SimpleNamespace(returncode=1),SimpleNamespace(returncode=0)]) as proc:
            assert launch(base)==0 and proc.call_count==2
        assert read(base/'desktop-current.json')=={'version':previous,'blocked':expected}
        assert run_check(base)['state']=='current'
        assert (src/'original.txt').read_text()=='original' and (mon/'config.json').read_text()=='{"test":true}'
        print('Simulated failed startup rolls back; settings/source and old payload preserved',flush=True)
    print('HOSTED UPDATE CHECKS PASSED',flush=True)
if __name__=='__main__':main()
