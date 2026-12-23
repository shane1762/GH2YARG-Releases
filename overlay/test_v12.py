import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from upgrade import handover,worker_app,stage
from catalog import catalog,write,discover
from batch_engine import atomic_json

class Upgrade(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.base=Path(self.t.name);self.home=self.base/'Monitor';self.home.mkdir();self.old=self.base/'MonitorApp-v28';self.target=self.base/'MonitorApp-v29';self.status={'pid':1,'version':'1.3','phase':'importing'};atomic_json(self.home/'status.json',self.status)
        self.images={1:self.old/'runtime/pythonw.exe'};self.current=True;self.time=0;self.starts=[];self.sleep_calls=0
    def image(self,pid):return self.images.get(pid)
    def busy(self,home):return self.current
    def sleep(self,n):
        self.time+=n;self.sleep_calls+=1
        if self.sleep_calls==4:self.current=False;self.images.pop(1,None)
    def start(self,app,home):
        self.starts.append(app);self.assertFalse(self.current);(home/'stop.request').unlink(missing_ok=True);self.current=True;self.images[2]=app/'runtime/pythonw.exe';atomic_json(home/'status.json',{'pid':2,'version':'2.9','phase':'monitoring'});return SimpleNamespace(pid=2,poll=lambda:None)
    def handover(self,**kw):
        args=dict(image=self.image,busy=self.busy,start=self.start,sleep=self.sleep,clock=lambda:self.time,timeout=10);args.update(kw);return handover(self.base,self.home,self.target,**args)
    def test_wait_and_preserve_pause(self):
        (self.home/'pause.request').touch();self.assertEqual(self.handover(),'upgraded');self.assertEqual(self.starts,[self.target]);self.assertGreaterEqual(self.sleep_calls,4);self.assertTrue((self.home/'pause.request').exists())
    def test_stopped_is_not_restarted(self):
        (self.home/'stop.request').write_text('user');self.assertEqual(self.handover(),'stopped-by-user');self.assertEqual(self.starts,[]);self.assertEqual((self.home/'stop.request').read_text(),'user')
    def test_unknown_worker_not_stopped(self):
        self.images[1]=self.base/'other/runtime/pythonw.exe';self.assertEqual(self.handover(),'worker-unidentified');self.assertFalse((self.home/'stop.request').exists())
    def test_timeout_does_not_kill_or_start(self):
        self.assertEqual(self.handover(timeout=.1),'deferred-timeout');self.assertEqual(self.starts,[]);self.assertFalse((self.home/'stop.request').exists())
    def test_restart_rollback(self):
        def broken(app,home):
            if app==self.target:
                self.starts.append(app);return SimpleNamespace(pid=2,poll=lambda:1)
            return self.start(app,home)
        self.assertEqual(self.handover(start=broken),'rolled-back');self.assertEqual(self.starts,[self.target,self.old])
    def test_no_worker(self):
        self.current=False;self.images.clear();self.assertEqual(self.handover(),'already-stopped');self.assertFalse(self.starts)
    def test_stage_atomic_and_idempotent(self):
        s=self.base/'source';(s/'runtime').mkdir(parents=True)
        for n in ('runtime/python.exe','runtime/pythonw.exe','monitor.py','Tray.ps1','upgrade.py'):(s/n).write_text('fixture')
        p=stage(s,self.base);self.assertEqual(p,self.target);self.assertEqual(stage(s,self.base),p)

class Catalog(unittest.TestCase):
    def test_catalog_missing_audit_and_safe_embedding(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)/'library';r.mkdir();f=r/'song';f.mkdir();(f/'song.ini').write_text('[song]\nartist=Test\nname=<script>Example</script>\n');(f/'album.png').write_bytes(b'fixture');(r/'_GH2YARG').mkdir();(r/'_GH2YARG'/'song.ini').touch();(r/'packed.sng').write_bytes(b'fixture')
            out=Path(d)/'catalog.html';data=write(r,Path(d)/'health',out,True);self.assertEqual(len(data['rows']),2);self.assertEqual(data['groups'],[]);self.assertTrue(data['optimize']);self.assertNotIn('<script>Example</script>',out.read_text());self.assertTrue(any(x['art'].startswith('file:') for x in data['rows']));self.assertTrue(all(x['status']=='unchecked' for x in data['rows']))
    def test_discover_settings_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);local=base/'Local';local.mkdir();user=base/'user';user.mkdir();lib=base/'Songs';lib.mkdir();cfg=base/'LocalLow'/'YARC'/'YARG';cfg.mkdir(parents=True);f=cfg/'settings.json';atomic_json(f,{'songFolderPaths':[str(lib)]});before=f.read_bytes();self.assertEqual(discover(local,user),[str(lib)]);self.assertEqual(f.read_bytes(),before)
    def test_audit_wrong_library_not_used(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)/'library';r.mkdir();h=Path(d)/'health';h.mkdir();f=r/'song';f.mkdir();(f/'song.ini').write_text('[song]\nname=Test\n');atomic_json(h/'health.json',{'source':str(r/'wrong'),'results':[{'source':str(f),'status':'failed'}]});self.assertEqual(catalog(r,h)['rows'][0]['status'],'unchecked')
if __name__=='__main__':unittest.main()

