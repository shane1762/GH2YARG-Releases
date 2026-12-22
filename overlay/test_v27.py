import json,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from process_lock import OutputLock,BusyError,LegacyLockError,wait_output_lock
from test_v07 import fixture_song

class V27(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.r=Path(t.name)
    self.src=self.r/'src';fixture_song(self.src)
    self.dst=self.r/'dst';self.control=self.dst/'_GH2YARG';self.control.mkdir(parents=True)
    self.status=self.r/'request'/'status.json';self.stop=self.r/'stop'
 def worker(self,engine):
    code=f"from {engine} import {'batch' if engine=='batch_engine' else 'run'} as job; job({str(self.src)!r},{str(self.dst)!r},status_path={str(self.status)!r},stop_path={str(self.stop)!r},scan_only=True)"
    p=subprocess.Popen([sys.executable,'-c',code],cwd=Path(__file__).parent,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    self.addCleanup(self.clean,p);return p
 def clean(self,p):
    if p.poll() is None:p.terminate();p.wait(10)
    if p.stderr:p.stderr.close()
 def wait_phase(self,phase,p):
    end=time.monotonic()+15
    while time.monotonic()<end:
        try:
            if json.loads(self.status.read_text())['phase']==phase:return
        except (OSError,ValueError):pass
        if p.poll() is not None:self.fail('Worker exited early: '+p.stderr.read().decode(errors='replace'))
        time.sleep(.05)
    self.fail('Missing phase '+phase)
 def test_batch_waits_for_real_os_lock(self):
    with_lock=OutputLock(self.control).acquire()
    try:
        original=(self.control/'running.lock').read_bytes()
        (self.control/'status.json').write_text('owner status')
        p=self.worker('batch_engine');self.wait_phase('waiting_lock',p)
        self.assertEqual((self.control/'running.lock').read_bytes(),original)
        self.assertEqual((self.control/'status.json').read_text(),'owner status')
        self.assertFalse((self.control/'latest_report.json').exists())
    finally:with_lock.release()
    self.assertEqual(p.wait(15),0);self.assertEqual(json.loads(self.status.read_text())['phase'],'finished')
    self.assertTrue((self.control/'latest_report.json').exists())
 def test_organizer_wait_cancel_does_not_unlock_owner(self):
    lock=OutputLock(self.control).acquire()
    try:
        p=self.worker('organizer');self.wait_phase('waiting_lock',p)
        self.stop.touch();self.assertEqual(p.wait(15),0)
        self.assertEqual(json.loads(self.status.read_text())['phase'],'stopped')
        self.assertTrue((self.control/'running.lock').exists())
        self.assertFalse((self.control/'latest_report.json').exists())
        with self.assertRaises(BusyError):OutputLock(self.control).acquire()
    finally:lock.release()
 def test_legacy_sentinel_not_removed(self):
    f=self.control/'running.lock';f.write_text('legacy writer')
    with self.assertRaises(LegacyLockError):wait_output_lock(self.control,interval=.01)
    self.assertEqual(f.read_text(),'legacy writer')
 def test_monitor_organizer_remains_nonblocking(self):
    from organizer import run
    lock=OutputLock(self.control).acquire()
    try:
        with self.assertRaises(BusyError):run(self.src,self.dst,origin_override='background download')
    finally:lock.release()
 def test_stop_before_acquire(self):
    self.stop.touch()
    self.assertIsNone(wait_output_lock(self.control,self.stop))
    self.assertFalse((self.control/'running.lock').exists())
