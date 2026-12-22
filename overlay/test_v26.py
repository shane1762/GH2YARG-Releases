import tempfile, unittest, json, shutil
from pathlib import Path
from unittest.mock import patch
from chart_dates import authored,drum_family
from test_v07 import fixture_song,fixture_midi
import test_v24
from duplicates import profile,report
from batch_engine import batch,atomic_json
from native_catalog import build,suggestions,manage

class V26(unittest.TestCase):
 def setUp(self):
    d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.r=Path(d.name)
 def native(self,p,family,date=None):
    fixture_song(p,'Song')
    ini=p/'song.ini'
    if family=='four':
        ini.write_text(ini.read_text().replace('True','False'));fixture_midi(p/'notes.mid',pads=(96,97,98,99,100))
    if date:ini.write_text(ini.read_text()+'chart_date='+date+'\n')
    return p
 def test_explicit_date_not_release_year_or_copy_time(self):
    self.assertFalse(authored(('song',{'year':'2020','date':'2020-03-01','chart_date':'02/03/2020'})))
    self.assertEqual(authored(('ModInfo',{'DateCreated':'2020-01-01','LastUpdated':'2021-02-03'}))['date'],'2021-02-03')
    self.assertFalse(profile(self.native(self.r/'n','five'))['chart_date'])
 def test_bulk_two_winners_with_dates_and_undo(self):
    root=self.r/'lib';a=self.native(root/'a','five','2020-01-01');b=self.native(root/'b','five','2024-01-01');c=self.native(root/'c','four','2021-01-01');d=self.native(root/'d','four','2025-01-01')
    snap=self.r/'snap.json';home=self.r/'home';mon=self.r/'monitor';health=mon/'health';health.mkdir(parents=True)
    doc=build(root,home,health,snap,'duplicates',indexed=True)
    from catalog_index import index_groups
    doc['groups']=index_groups(doc['index'])
    plan=suggestions(doc,best=True);self.assertEqual({g['preferred'] for g in plan['groups']},{str(b),str(d)})
    selection=self.r/'selection.json';atomic_json(selection,plan)
    r=manage(root,mon,'archive',snap,selection,home=home,check=lambda:False)
    self.assertEqual([x['status'] for x in r['results']],['archived','archived'])
    self.assertFalse(a.exists());self.assertFalse(c.exists());self.assertTrue(b.exists());self.assertTrue(d.exists())
    for x in r['results']:manage(root,mon,'undo',ident=x['id'],home=home,check=lambda:False)
    self.assertTrue(a.exists());self.assertTrue(c.exists())
 def test_newer_source_and_other_layout_import_then_skip(self):
    dst=self.r/'lib';four=self.native(dst/'four','four','2020-01-01')
    src=self.r/'src';ini=test_v24.V24.src(self,src,'Song');ini.write_text(ini.read_text()+'chart_date=2022-02-02\n')
    first=batch(src,dst,workers=1)[0];self.assertEqual(first['status'],'warning',first)
    self.assertTrue(four.exists());old=Path(first['output']);self.assertEqual(profile(old)['chart_date']['date'],'2022-02-02')
    ini.write_text(ini.read_text().replace('2022-02-02','2025-03-01'))
    new=batch(src,dst,workers=1)[0];self.assertEqual(new['status'],'warning',new);self.assertNotEqual(first['output'],new['output'])
    with patch('batch_engine.convert_song',side_effect=AssertionError('must skip')):
        r=batch(src,dst,workers=1)[0]
    self.assertTrue(r['already_in_library']);self.assertEqual(r['output'],new['output'])
 def test_date_uncertainty_does_not_guess(self):
    root=self.r/'lib';a=self.native(root/'a','five');b=self.native(root/'b','five','2025-01-01')
    fixture_midi(b/'notes.mid',pads=(96,97,99,100,101))
    h=self.r/'h';h.mkdir();doc=build(root,self.r/'home',h,self.r/'snap','duplicates')
    self.assertFalse(suggestions(doc,best=True)['groups'])
 def test_source_plan_preserves_both(self):
    run=self.r/'report';run.mkdir();dst=self.r/'out';dst.mkdir()
    rows=[]
    for n,family,date in [('a','five','2020-01-01'),('b','five','2025-01-01'),('c','four','2022-01-01'),('d','four','2023-01-01')]:
        p=profile(self.native(self.r/n,family,date));rows.append({'source':n,'status':'scanned','fingerprint':n,'profile':p})
    groups=report(rows,dst,run,scan_existing=False)
    self.assertEqual({groups[0]['variants'][x['preferred']]['source'] for x in groups[0]['auto_choices']},{'b','d'})

 def test_monitor_keep_two_layouts(self):
    from monitor import import_item,snapshot_signature
    dst=self.r/'lib';four=self.native(dst/'four','four','2020-01-01')
    src=self.r/'src';test_v24.V24.src(self,src,'Song')
    sig,ok,_=snapshot_signature(src,'folder');self.assertTrue(ok)
    settings={'output':str(dst),'group':'flat','drums':'keep'}
    first=import_item(src,'folder',sig,settings)['results'][0]
    self.assertIn(first['status'],('organized','repaired'),first);self.assertTrue(four.exists())
    self.assertEqual(drum_family(profile(Path(first['output']))),'five')
    second=import_item(src,'folder',sig,settings)['results'][0]
    self.assertEqual(second['status'],'excluded',second)
