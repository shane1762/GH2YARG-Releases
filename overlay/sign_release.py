"""Build-host tool. OpenSSL private key must be supplied via a protected file."""
import argparse,base64,json,subprocess
from pathlib import Path
from release_signature import canonical,verify
from release_trust import KEY_ID
def sign(d,key):
    d=dict(d,key_id=KEY_ID);d.pop('signature',None)
    result=subprocess.run(['openssl','dgst','-sha256','-sign',str(key)],input=canonical(d),capture_output=True,check=True)
    d['signature']=base64.b64encode(result.stdout).decode('ascii')
    return verify(d)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('key',type=Path);a=p.parse_args()
    d=sign(json.loads(a.manifest.read_text()),a.key)
    a.manifest.write_text(json.dumps(d,indent=2)+'\n')
