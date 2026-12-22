import tempfile,unittest,subprocess,json,base64,shutil,zipfile
from pathlib import Path
from unittest.mock import patch
from app_update import check_remote,digest,read
from release_signature import verify
from sign_release import sign
from remote_release import REPO
class SignedTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    cls.temp=tempfile.TemporaryDirectory();cls.key=Path(cls.temp.name)/'test.pem'
    subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',str(cls.key)],capture_output=True,check=True)
    n=int(subprocess.check_output(['openssl','rsa','-in',str(cls.key),'-noout','-modulus']).decode().strip().split('=')[1],16)
    cls.p=patch('release_trust.N',n);cls.p.start()
 @classmethod
 def tearDownClass(cls):cls.p.stop();cls.temp.cleanup()
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name)
    self.z=self.base/'fixture.zip'
    with zipfile.ZipFile(self.z,'w') as f:
        for name in ('offline_start.py','app_update.py','Launcher.ps1','runtime/python.exe','runtime/pythonw.exe'):f.writestr(name,'test')
        f.writestr('batch_engine.py',"VERSION='1.9'")
    self.d=sign({'version':'1.9','package':'GH2YARG_v1.9.update.zip','size':self.z.stat().st_size,'sha256':digest(self.z)},self.key)
 def fetch(self,url,limit,dst=None):
    self.assertIn(REPO,url)
    if dst:shutil.copyfile(self.z,dst);return self.z.stat().st_size
    return json.dumps({'tag_name':'1.9','assets':[{'name':'GH2YARG_v1.9.release.json'},{'name':self.d['package'],'size':self.d['size']}] } if url.endswith('/latest') else self.d).encode()
 def test_signed_real_rsa_stage(self):
    self.assertEqual(check_remote(self.base,{'version':'1.8'},lambda p:None,self.fetch)['state'],'staged')
    self.assertTrue(read(self.base/'desktop-current.json')['pending'])
 def test_missing_signature(self):
    self.d.pop('signature')
    with self.assertRaises(ValueError):check_remote(self.base,{'version':'1.8'},lambda p:None,self.fetch)
    self.assertFalse((self.base/'DesktopApp-1.9').exists())
 def test_modified_hash(self):
    self.d['sha256']='0'*64
    with self.assertRaisesRegex(ValueError,'signature'):check_remote(self.base,{'version':'1.8'},lambda p:None,self.fetch)
 def test_modified_signature(self):
    self.d['signature']=base64.b64encode(b'\0'*256).decode()
    with self.assertRaises(ValueError):verify(self.d)
 def test_wrong_key(self):
    self.d['key_id']='unknown'
    with self.assertRaisesRegex(ValueError,'key'):verify(self.d)
 def test_download_tamper(self):
    self.z.write_bytes(self.z.read_bytes()[:-1]+b'X')
    with self.assertRaisesRegex(ValueError,'checksum'):check_remote(self.base,{'version':'1.8'},lambda p:None,self.fetch)
 def test_unsigned_local(self):
    from app_update import stage_offer
    self.d.pop('signature')
    with self.assertRaises(ValueError):stage_offer(self.base,{'version':'1.8'},self.d,lambda p:shutil.copyfile(self.z,p),lambda p:None)
