import json,sys,tempfile,shutil
from pathlib import Path
from app_update import check_remote
from release_signature import verify
v=sys.argv[1];prefix=f'GH2YARG_v{v}';z=Path('dist')/(prefix+'.update.zip');m=Path('dist')/(prefix+'.release.json')
d=verify(json.loads(m.read_text()))
feed={'tag_name':'v'+v,'assets':[{'name':m.name},{'name':z.name,'size':z.stat().st_size}]}
def fetch(url,limit,dst=None):
    if dst:shutil.copyfile(z,dst);return z.stat().st_size
    return json.dumps(feed).encode() if url.endswith('/latest') else m.read_bytes()
with tempfile.TemporaryDirectory() as temp:
    r=check_remote(Path(temp),{'version':'1.7'},fetch=fetch)
    assert r['state']=='staged',r
    print('Signed package verified and staged.')
