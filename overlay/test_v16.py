import json, tempfile, unittest, zipfile, shutil, math, wave, struct
from pathlib import Path
from unittest.mock import patch
from app_update import check_remote,digest,version
from remote_release import REPO,offer,Redirect
from scheduled_care import backup_tick,configured
from care_center import read,restore_library
from library_ops import tree_hash,Vault,Lock,index_backups
from batch_engine import atomic_json
from test_v07 import fixture_song
from audio_match import candidates,similarity,fingerprint
class V16(unittest.TestCase):
 def setUp(self):
    sig=patch("release_signature.verify",side_effect=lambda d:d);sig.start();self.addCleanup(sig.stop)
    self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.base=Path(self.t.name);self.root=self.base/'library';self.root.mkdir();self.backup=self.base/'backup';self.backup.mkdir();self.home=self.base/'Monitor';self.home.mkdir()
 def package(self):
    z=self.base/'payload.zip'
    with zipfile.ZipFile(z,'w') as f:
      for n in ('offline_start.py','app_update.py','Launcher.ps1','runtime/python.exe','runtime/pythonw.exe'):f.writestr(n,'fixture')
      f.writestr('batch_engine.py',"VERSION='1.7'")
    d={'version':'1.7','package':'GH2YARG_v1.7.update.zip','size':z.stat().st_size,'sha256':digest(z)}
    release={'tag_name':'v1.7','assets':[{'name':'GH2YARG_v1.7.release.json'},{'name':d['package'],'size':d['size']}]}
    return z,d,release
 def test_remote_stage_and_same_version(self):
    z,d,release=self.package()
    def fetch(url,limit,dst=None):
        self.assertIn(REPO,url)
        if dst:shutil.copy2(z,dst);return z.stat().st_size
        return json.dumps(release if url.endswith('/latest') else d).encode()
    r=check_remote(self.base,{'version':'1.6'},lambda p:None,fetch);self.assertEqual(r['state'],'staged')
    self.assertTrue((self.base/'DesktopApp-1.7'/'Launcher.ps1').exists());self.assertTrue(read(self.base/'desktop-current.json')['pending'])
    self.assertIsNone(offer('1.7',None,version,fetch))
 def test_remote_corrupt_package(self):
    z,d,release=self.package();d['sha256']='0'*64
    def fetch(url,limit,dst=None):
        if dst:shutil.copy2(z,dst);return
        return json.dumps(release if url.endswith('/latest') else d).encode()
    with self.assertRaisesRegex(ValueError,'checksum'):check_remote(self.base,{'version':'1.6'},lambda p:None,fetch)
    self.assertFalse((self.base/'DesktopApp-1.7').exists())
 def test_remote_rejects_prerelease(self):
    with self.assertRaises(ValueError):offer('1.6',None,version,lambda *a: b'{"tag_name":"v1.7","prerelease":true}')
 def test_remote_rejects_redirect(self):
    with self.assertRaises(ValueError):Redirect().redirect_request(None,None,302,'',{},'https://evil.example/update.zip')
 def test_backup_resume_and_restore(self):
    for x in ('a','b','c'):fixture_song(self.root/x)
    h=tree_hash(self.root/'a')
    r=backup_tick(self.home,self.root,self.backup,100,limit=1);self.assertEqual((r['done'],r['state']),(1,'running'))
    r=backup_tick(self.home,self.root,self.backup,101,limit=2);self.assertEqual((r['done'],r['state']),(3,'complete'))
    self.assertEqual(backup_tick(self.home,self.root,self.backup,102)['state'],'waiting')
    shutil.rmtree(self.root/'a');r=restore_library(self.root,self.backup,check=lambda:False);self.assertEqual(r['counts']['restored'],1);self.assertEqual(tree_hash(self.root/'a'),h)
 def test_backup_failure_preserves_snapshot(self):
    fixture_song(self.root/'a');r=backup_tick(self.home,self.root,self.backup,100,limit=1);latest=Path(r['store'])/'latest.json';before=latest.read_bytes()
    obj=next((Path(r['store'])/'objects').iterdir());(obj/'song.ini').write_text('bad')
    r=backup_tick(self.home,self.root,self.backup,200,force=True);self.assertEqual(r['state'],'attention');self.assertEqual(latest.read_bytes(),before)
 def test_schedule_disabled_or_other_root(self):
    atomic_json(self.base/'schedule-settings.json',{'enabled':True,'backup':str(self.backup),'root':str(self.base)})
    self.assertIsNone(configured(self.home,self.root,100))
 def test_backup_pause(self):
    fixture_song(self.root/'a');r=backup_tick(self.home,self.root,self.backup,100,stop=lambda:True);self.assertEqual(r['done'],0)
    self.assertEqual(backup_tick(self.home,self.root,self.backup,101)['state'],'complete')
 def test_verified_backup_repair(self):
    song=self.root/'a';fixture_song(song)
    # Fixture has an audit manifest only after organizer; construct expected hash manifest via actual organizer fixture.
    from organizer import run
    dest=self.base/'organized';run(self.root,dest,group='flat')
    p=next(x.parent for x in dest.rglob('gh2yarg_organized.json'));orig=tree_hash(p)
    r=backup_tick(self.home,dest,self.backup,100);obj=Path(r['store'])/'objects'
    (p/'notes.mid').write_bytes(b'broken');v=Vault(dest,check=lambda:False)
    with Lock(v):result=v.repair(p,index_backups([obj]),{})
    self.assertEqual(result['status'],'repaired');self.assertEqual(tree_hash(p),orig)
 def test_encoding_variant_conservative(self):
    def p(name,ext,dur=60,fp=None):
        return {'folder':name,'artist':'Test','title':name,'chart_sha256':'a'*64,'drum_layout':'4','signal':{'song.'+ext:{'duration_seconds':dur,'fingerprint':fp}}}
    self.assertEqual(len(candidates([p('a','mp3'),p('b','ogg')])),1)
    self.assertEqual(candidates([p('a','mp3'),p('b','ogg',65)]),[])
    a=[[x/10,.1] for x in range(30)];self.assertGreater(similarity(a,a),.99)
    self.assertEqual(candidates([p('a','mp3',60,a),p('b','ogg',60,[[x/10,.8] for x in range(30)])]),[])
if __name__=='__main__':unittest.main()
