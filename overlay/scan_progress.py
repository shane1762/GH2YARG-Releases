"""Throttled discovery notifications and cooperative cancellation."""
import time
from pathlib import Path
class ScanStopped(Exception):pass
class ScanProgress:
    def __init__(self,publish,stop=None,interval=.25):
        self.publish=publish;self.stop=Path(stop) if stop else None;self.interval=interval;self.last=-1.;self.stage=None;self.info={}
    def __call__(self,stage,stats,current='',force=False):
        if self.stop and self.stop.exists():raise ScanStopped('Stopped during discovery')
        now=time.monotonic()
        if force or stage!=self.stage or now-self.last>=self.interval:
            self.info={'stage':stage,'current':str(current),**stats};self.publish(self.info);self.stage=stage;self.last=now
