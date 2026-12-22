"""Persistent advisory lock, automatically released by the OS on process exit."""
import os,time,errno
from pathlib import Path
class BusyError(RuntimeError):pass
class LegacyLockError(BusyError):pass
class ProcessLock:
    def __init__(self,path):self.path=Path(path);self.f=None
    def acquire(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        f=self.path.open('a+b')
        try:
            if f.seek(0,2)==0:f.write(b'0');f.flush()
            f.seek(0)
            if os.name=='nt':
                import msvcrt;msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl;fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:
            f.close()
            if e.errno in (errno.EACCES,errno.EAGAIN,errno.EDEADLK) or getattr(e,'winerror',None) in (32,33):raise BusyError('Another process holds '+str(self.path)) from e
            raise
        self.f=f;return self
    def release(self):
        if self.f is None:return
        f=self.f;self.f=None
        try:
            f.seek(0)
            if os.name=='nt':
                import msvcrt;msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl;fcntl.flock(f.fileno(),fcntl.LOCK_UN)
        finally:f.close()
    def __enter__(self):return self.acquire()
    def __exit__(self,*args):self.release()
class OutputLock:
    """v0.8 OS lock plus legacy sentinel for compatibility. Never clear an older sentinel automatically."""
    def __init__(self,control):
        self.control=Path(control);self.sentinel=self.control/'running.lock';self.oslock=ProcessLock(self.control/'running.v08.lock');self.owned=False
    def acquire(self):
        self.oslock.acquire()
        try:
            if self.sentinel.exists():
                # Only our own version creates the tagged sentinel while holding
                # the OS lock; a surviving tag here proves interrupted v0.8.
                if self.sentinel.read_text(encoding='utf-8').startswith('v08:'):self.sentinel.unlink()
                else:raise LegacyLockError('An older converter or unrecognized legacy lock is present. Close older converters; do not delete the lock while any writer is running: '+str(self.sentinel))
            fd=os.open(self.sentinel,os.O_WRONLY|os.O_CREAT|os.O_EXCL)
            self.owned=True
            try:os.write(fd,('v08:'+str(os.getpid())).encode())
            finally:os.close(fd)
            return self
        except Exception:self.release();raise
    def release(self):
        try:
            if self.owned:self.sentinel.unlink(missing_ok=True);self.owned=False
        finally:self.oslock.release()

def wait_output_lock(control,stop=None,on_wait=None,interval=.25):
    """Wait for the real OS lock; cancellation does not touch the owner's files.
    Legacy untagged sentinels cannot be verified and require explicit intervention.
    No lock is removed to force another writer out.
    """
    started=time.monotonic();last=-1
    while True:
        if stop and Path(stop).exists():return None
        try:
            lock=OutputLock(control).acquire()
            if stop and Path(stop).exists():
                lock.release();return None
            return lock
        except LegacyLockError:raise
        except BusyError:
            elapsed=int(time.monotonic()-started)
            if on_wait and elapsed!=last:on_wait(elapsed);last=elapsed
            time.sleep(interval)
