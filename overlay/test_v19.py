import json,tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
from monitor import Monitor,config,canon
from batch_engine import atomic_json
from test_v07 import fixture_song
class V19(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    self.watch=self.root/'watch';self.watch.mkdir();self.out=self.root/'out';self.out.mkdir()
    self.home=self.root/'state';self.home.mkdir();self.config=self.home/'config.json';self.calls=[]
 def setup(self,**kw):
    d=dict(watch_folders=[str(self.watch)],output=str(self.out),settle_seconds=1,include_existing=True,health_enabled=False);d.update(kw)
    atomic_json(self.config,d)
    def imp(p,*args):self.calls.append(p);return {'results':[{'status':'organized'}]}
    m=Monitor(config(self.config),self.home,imp);self.addCleanup(m.close);return m
 def test_backup_subtrees_not_imported(self):
    repair=self.watch/'repair';repair.mkdir();fixture_song(repair/'song')
    scheduled=self.watch/'scheduled';scheduled.mkdir();fixture_song(scheduled/'song')
    fixture_song(self.watch/'new')
    atomic_json(self.root/'schedule-settings.json',{'enabled':False,'backup':str(scheduled)})
    m=self.setup(backup=str(repair));m.tick(100);m.tick(102)
    self.assertEqual(self.calls,[self.watch/'new']);self.assertIsNone(m.row(canon(repair/'song')));self.assertIsNone(m.row(canon(scheduled/'song')))
 def test_watch_identical_to_repair_backup_rejected(self):
    with self.assertRaisesRegex(ValueError,'repair backup'):self.setup(backup=str(self.watch))
 def test_incomplete_baseline_is_not_marked(self):
    m=self.setup(include_existing=False)
    def incomplete(*a):
        a[-1](PermissionError('test denied'))
        return iter(())
    with patch('monitor.candidates',side_effect=incomplete):m.scan(100)
    self.assertTrue(m.problems);self.assertEqual(m.db.execute('SELECT count(*) FROM roots').fetchone()[0],0)
    (self.watch/'old.zip').write_bytes(b'data')
    m.tick(102);self.assertEqual(m.row(canon(self.watch/'old.zip'))['state'],'ignored')
 def test_pause_callback_and_resume(self):
    m=self.setup();p=self.watch/'file.zip';p.write_bytes(b'data');m.tick(100)
    def imp(path,kind,sig,cfg,stop):
        (self.home/'pause.request').touch();self.assertTrue(stop())
        return {'results':[],'interrupted':True}
    m.importer=imp;m.tick(102);r=m.row(canon(p));self.assertEqual((r['state'],r['attempts']),('waiting',0))
    (self.home/'pause.request').unlink()
    m.importer=lambda *args:{'results':[{'status':'organized'}]}
    m.tick(104);self.assertEqual(m.row(canon(p))['state'],'imported')
 def test_immediate_health_queue(self):
    m=self.setup();src=self.watch/'archive.zip';src.write_bytes(b'data');m.tick(100)
    song=self.out/'new';fixture_song(song)
    outside=self.root/'external';fixture_song(outside)
    m.importer=lambda *a:{'results':[{'status':'organized','output':str(song)},{'status':'organized','output':str(outside)}]}
    m.tick(102)
    rows=m.db.execute('SELECT path,due FROM health').fetchall()
    self.assertEqual([(r['path'],r['due']) for r in rows],[(str(song),0)])
    m.db.execute('UPDATE health SET due=999999');m.db.commit()
    m.health.queue_paths([str(song)]);self.assertEqual(m.db.execute('SELECT due FROM health').fetchone()[0],0)
 def test_real_import_immediate_health(self):
    from monitor import import_item
    m=self.setup(health_enabled=True)
    m.importer=lambda *a:import_item(*a,library_index=m.library_index)
    fixture_song(self.watch/'song','New track')
    m.tick(100);m.tick(102)
    self.assertEqual(m.row(canon(self.watch/'song'))['state'],'imported')
    r=m.db.execute('SELECT result FROM health').fetchone();self.assertIsNotNone(r);self.assertIsNotNone(r['result'])
 def test_case_insensitive_control_folders_ignored(self):
    fixture_song(self.watch/'_gh2yarg'/'song');fixture_song(self.watch/'.GH2YARG-hidden'/'song')
    m=self.setup();m.tick(100);m.tick(102);self.assertEqual(self.calls,[])
if __name__=='__main__':unittest.main()
