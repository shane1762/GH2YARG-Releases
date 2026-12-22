"""Fetch the actual preceding signed GitHub release, not a simulated payload."""
import json,sys,tempfile
from pathlib import Path
from app_update import version,digest,unpack,require_payload,selfcheck
from remote_release import download,REPO
from release_signature import verify
v=sys.argv[1];version(v)
prefix='GH2YARG_v'+v
root='https://github.com/'+REPO+'/releases/download/v'+v+'/'
d=verify(json.loads(download(root+prefix+'.release.json',16384)))
assert d['version']==v
target=Path(sys.argv[2]).resolve();target.mkdir()
with tempfile.TemporaryDirectory() as t:
    z=Path(t)/'previous.zip';download(root+d['package'],d['size'],z)
    assert z.stat().st_size==d['size'] and digest(z)==d['sha256']
    unpack(z,target)
require_payload(target,v);selfcheck(target)
print('Actual preceding signed release verified:',v,flush=True)
