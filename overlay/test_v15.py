import json,os,shutil,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from app_update import check,run_check,unpack,digest,initialize,launch
from batch_engine import atomic_json
from recovery import classify,policy,adaptive_workers
from care_center import backup_library,restore_library,cross_title,history
from library_ops import tree_hash
from test_v07 import fixture_song
from monitor import Monitor,config,canon
class V15(unittest.TestCase):
    def setUp(self):
        sig=patch("release_signature.verify",side_effect=lambda d:d);sig.start();self.addCleanup(sig.stop)
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.base=Path(self.t.name);self.release=self.base/'releases';self.release.mkdir();self.home=self.base/'app';self.home.mkdir();self.root=self.base/'lib';self.root.mkdir();self.b=self.base/'backup';self.b.mkdir()
        atomic_json(self.home/'desktop-current.json',{'version':'1.5'});atomic_json(self.home/'update-settings.json',{'enabled':True,'folder':str(self.release)})
    def release_file(self,v='1.6',bad=False):
        z=self.release/('GH2YARG_v'+v+'.update.zip')
        with zipfile.ZipFile(z,'w') as f:
            for n in ('offline_start.py','app_update.py','Launcher.ps1','runtime/python.exe','runtime/pythonw.exe'):f.writestr(n,'test')
            f.writestr('batch_engine.py',"VERSION='"+v+"'")
            if bad:f.writestr('../escape','bad')
        m=self.release/('GH2YARG_v'+v+'.release.json');atomic_json(m,{'version':v,'package':z.name,'size':z.stat().st_size,'sha256':digest(z)});return z,m
    def test_update_verified_staged(self):
        self.release_file();r=check(self.home,lambda p:None);self.assertEqual(r['state'],'staged');self.assertTrue((self.home/'DesktopApp-1.6'/'Launcher.ps1').exists());d=json.loads((self.home/'desktop-current.json').read_text());self.assertEqual(d['previous'],'1.5');self.assertTrue(d['pending'])
    def test_update_bad_hash_retains_previous(self):
        z,m=self.release_file();d=json.loads(m.read_text());d['sha256']='0'*64;atomic_json(m,d);r=run_check(self.home);self.assertEqual(r['state'],'error');self.assertFalse((self.home/'DesktopApp-1.6').exists());self.assertEqual(json.loads((self.home/'desktop-current.json').read_text())['version'],'1.5')
    def test_update_traversal(self):
        self.release_file(bad=True)
        with self.assertRaisesRegex(ValueError,'Unsafe'):check(self.home,lambda p:None)
        self.assertFalse((self.home/'DesktopApp-1.6').exists())
    def test_failed_selfcheck_retains_previous(self):
        self.release_file()
        def fail(p):raise ValueError('failed validation')
        with self.assertRaises(ValueError):check(self.home,fail)
        self.assertFalse((self.home/'DesktopApp-1.6').exists())
    def test_disabled_and_downgrade(self):
        self.release_file('1.4');self.assertEqual(check(self.home)['state'],'current');atomic_json(self.home/'update-settings.json',{'enabled':False,'folder':str(self.release)});self.release_file();self.assertEqual(check(self.home)['state'],'disabled')
    def test_rollback_after_failed_launch(self):
        for v in ('1.5','1.6'):
            target=self.home/('DesktopApp-'+v);target.mkdir()
            for n in ('offline_start.py','app_update.py','Launcher.ps1','runtime/python.exe','runtime/pythonw.exe'):
                f=target/n;f.parent.mkdir(exist_ok=True,parents=True);f.write_text('test')
            (target/'batch_engine.py').write_text("VERSION='"+v+"'")
        atomic_json(self.home/'desktop-current.json',{'version':'1.6','previous':'1.5','pending':True})
        from types import SimpleNamespace
        with patch('app_update.subprocess.run',side_effect=[SimpleNamespace(returncode=1),SimpleNamespace(returncode=0)]) as proc:
            self.assertEqual(launch(self.home),0);self.assertEqual(proc.call_count,2)
        d=json.loads((self.home/'desktop-current.json').read_text());self.assertEqual(d,{'version':'1.5','blocked':'1.6'})
    def test_update_zip_reserved_windows_device(self):
        z=self.base/'bad.zip'
        with zipfile.ZipFile(z,'w') as f:f.writestr('NUL.txt','bad')
        with self.assertRaisesRegex(ValueError,'Unsafe'):unpack(z,self.base/'extract')
    def test_update_pending_not_replaced(self):
        self.release_file('1.6');check(self.home,lambda p:None);self.release_file('1.7')
        self.assertEqual(check(self.home,lambda p:None)['version'],'1.6')
    def test_backup_incremental_restore_missing(self):
        a=self.root/'a';fixture_song(a);b=self.root/'b';shutil.copytree(a,b);h=tree_hash(a)
        r=backup_library(self.root,self.b);self.assertEqual((r['count'],r['new']),(2,1))
        r=backup_library(self.root,self.b);self.assertEqual(r['new'],0)
        shutil.rmtree(a);(b/'song.ini').write_text('changed');r=restore_library(self.root,self.b,check=lambda:False);self.assertEqual(r['counts'],{'restored':1,'exists; untouched':1});self.assertEqual(tree_hash(a),h);self.assertEqual((b/'song.ini').read_text(),'changed')
    def test_backup_corruption_and_active_game(self):
        a=self.root/'a';fixture_song(a);r=backup_library(self.root,self.b);obj=next((Path(r['store'])/'objects').iterdir());(obj/'song.ini').write_text('broken');shutil.rmtree(a)
        with self.assertRaises(ValueError):restore_library(self.root,self.b,check=lambda:True)
        r=restore_library(self.root,self.b,check=lambda:False);self.assertEqual(r['counts'],{'failed':1});self.assertFalse(a.exists())
    def test_backup_nested_rejected(self):
        with self.assertRaises(ValueError):backup_library(self.root,self.root)
    def test_history_daily_and_root_separation(self):
        s={'total':10,'checked':9,'statuses':{'warning':1},'groups':2};history(self.home,self.root,s,100000);s['total']=11;h=history(self.home,self.root,s,100001);self.assertEqual(len(h),1);self.assertEqual(h[0]['total'],11);self.assertEqual(history(self.home,self.b),[])
    def test_cross_title_only_exact_verified(self):
        p={'artist':'Band','title':'A','folder':'a','chart_sha256':'a'*64,'audio':{'song.ogg':{'sha256':'b'*64}},'drum_layout':'4','integrity':'structural check'}
        q={**p,'title':'B','folder':'b'};self.assertEqual(len(cross_title([p,q])),1);self.assertEqual(cross_title([p,{**q,'drum_layout':'5'}]),[]);self.assertEqual(cross_title([p,{**q,'integrity':'failed'}]),[])
    def test_recovery_policy(self):
        self.assertEqual(policy(['No space left'],1,0)[:3],('retry',0,300));self.assertEqual(policy(['unsupported codec'],1,0)[:3],('failed',1,0));self.assertEqual(policy(['unknown error'],3,0)[0],'failed');self.assertEqual(adaptive_workers(0,1024,16),1);self.assertEqual(adaptive_workers(0,10*1024**3,16),4)
    def test_monitor_source_retries_on_change(self):
        watch=self.base/'watch';watch.mkdir();cfg=self.home/'config.json';atomic_json(cfg,{'watch_folders':[str(watch)],'output':str(self.root),'include_existing':True,'settle_seconds':1,'health_enabled':False});p=watch/'bad.zip';p.write_bytes(b'a')
        def imp(*a):return {'results':[{'status':'failed','reason':'unsupported codec'}]}
        m=Monitor(config(cfg),self.home,importer=imp);m.tick(100);m.tick(103);self.assertEqual(m.row(canon(p))['state'],'failed');p.write_bytes(b'ab');m.tick(104);self.assertEqual(m.row(canon(p))['state'],'waiting');m.close()
if __name__=='__main__':unittest.main()
