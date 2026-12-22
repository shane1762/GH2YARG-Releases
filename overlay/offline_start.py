"""Bundled entry point. No external package installation or network access."""
from pathlib import Path
import os, sys, subprocess, traceback, tempfile, time
ROOT=Path(__file__).resolve().parent

def show_error(message):
    if os.name=='nt':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,message,'GH2YARG startup error',0x10)
    else:
        print(message,file=sys.stderr)

def checks():
    import preflight_index, decoder_audio, fsb5, fsb_variants, note_chart, manifest_audio, app_update, release_trust, release_signature, remote_release, scheduled_care, backup_policy, audio_match, recovery, care_center, catalog_index, native_catalog, sng_preview, upgrade, catalog, batch_engine, gh2yarg, validate, organizer, song_audit, midi_tools, monitor, sng, health, yarg_refresh, compare_detail, library_ops, maintenance, audio_diagnostics, dashboard, sqlite3, zlib, zipfile, hashlib, json, ctypes
    for file in ['GH2YARG.ico','app_update.py','InstallShortcut.ps1','care_center.py','CareCenter.ps1','recovery.py','NativeAnalytics.ps1','catalog_index.py','NativeLibrary.ps1','native_catalog.py','sng_preview.py','catalog.py','catalog.html','upgrade.py','UpgradeTray.ps1','Launcher.ps1','UI.ps1','Monitor.ps1','Tray.ps1','Maintenance.ps1','library_ops.py','maintenance.py','audio_diagnostics.py','dashboard.py','dashboard.html','sng.py','health.py','yarg_refresh.py','compare_detail.py','monitor.py','process_lock.py','runtime/_sqlite3.pyd','runtime/sqlite3.dll','organizer.py','song_audit.py','midi_tools.py','library_review.html','library_review.py','quality.py','selection.py','tools/7z.exe','tools/7z.dll','runtime/python.exe','runtime/pythonw.exe','runtime/python314.dll','runtime/vcruntime140.dll','runtime/vcruntime140_1.dll','runtime/gh2yarg-runtime.ok']:
        if not (ROOT/file).is_file():
            raise RuntimeError('Bundled application file missing: '+file)
    if os.name=='nt':decoder_audio.executable()
    return batch_engine.VERSION

def main():
    # CLI self-check runs on build host using system Python, and on Windows using the bundled runtime.
    version=checks()
    if '--self-check' in sys.argv:
        print('GH2YARG '+version+' bundled payload check passed')
        return 0
    if os.name!='nt':raise RuntimeError('This graphical executable is intended for Windows 10/11 x64.')
    win=Path(os.environ.get('SystemRoot',r'C:\Windows'))
    ps=win/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if not ps.is_file():raise RuntimeError('Windows PowerShell is missing or disabled. The standard Windows 10/11 desktop PowerShell component is required.')
    logdir=Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))/'GH2YARG'
    logdir.mkdir(parents=True,exist_ok=True)
    if '--installed' not in sys.argv:
        # Persist a user-local desktop copy and create a stable Start menu entry.
        # A failure to install the convenience shortcut does not block offline use.
        try:
            from app_update import initialize
            target=initialize(logdir)
            subprocess.run([str(ps),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(target/'InstallShortcut.ps1'),'-App',str(target)],creationflags=subprocess.CREATE_NO_WINDOW,timeout=30,check=True)
            return subprocess.run([str(target/'runtime/pythonw.exe'),str(target/'app_update.py'),'--launch','--base',str(logdir)],cwd=target,creationflags=subprocess.CREATE_NO_WINDOW).returncode
        except Exception as e:
            (logdir/'desktop-install-error.log').write_text(str(e),encoding='utf-8')
    from upgrade import schedule
    import uuid
    marker=Path(os.environ.get('GH2YARG_READY_FILE') or str(logdir/('.ready-'+uuid.uuid4().hex)))
    env=dict(os.environ,GH2YARG_READY_FILE=str(marker))
    log=logdir/'startup.log'
    with log.open('w',encoding='utf-8') as f:
        f.write('GH2YARG '+version+' | Offline launch '+time.strftime('%Y-%m-%d %H:%M:%S')+'\n');f.flush()
        result=subprocess.Popen([str(ps),'-NoLogo','-NoProfile','-NonInteractive','-STA','-ExecutionPolicy','Bypass','-File',str(ROOT/'Launcher.ps1')],
            cwd=str(ROOT),stdout=f,stderr=subprocess.STDOUT,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        while result.poll() is None and not marker.exists():time.sleep(.2)
        if marker.exists():
            schedule(logdir)
            # Refresh the Start menu bootstrap on every successful new-version launch.
            if ROOT.parent==logdir and ROOT.name.startswith('DesktopApp-'):
                try:subprocess.run([str(ps),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(ROOT/'InstallShortcut.ps1'),'-App',str(ROOT)],creationflags=subprocess.CREATE_NO_WINDOW,timeout=30,check=True)
                except Exception as e:f.write('Shortcut refresh failed: '+str(e)+'\n')
        code=result.wait()
        if code or not marker.exists():raise RuntimeError(f'Windows UI exited before startup or with code {code}. See {log}.')
    if not os.environ.get('GH2YARG_READY_FILE'):marker.unlink(missing_ok=True)
    return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:
        show_error(str(e))
        raise SystemExit(1)
