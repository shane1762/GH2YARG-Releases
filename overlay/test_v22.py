import json,tempfile,unittest,zipfile,shutil
from pathlib import Path
from unittest.mock import patch
from archive_scan import discover
from dlc_recovery import Index,RecoveryFailure
from batch_engine import batch
from monitor import import_item,snapshot_signature
from test_v21 import Complete,audio
class QB(Complete):
    name='dlc3'
def read(p,key):
    if p.read_bytes()!=b'chart':raise ValueError('Invalid chart')
    return QB()
class V22(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.r=Path(t.name)
        self.src=self.r/'src';self.src.mkdir();self.out=self.r/'out';self.cache=self.r/'cache';self.cache.mkdir()
    def package(self,name,meta=True,chart=True,banks=(1,2,3),suffix='',artist='Band',title='Title'):
        p=self.src/name;p.mkdir(parents=True)
        if meta:(p/('song.ini'+suffix)).write_text(f'[SongInfo]\nchecksum=dlc3\nartist={artist}\ntitle={title}\n')
        if chart:(p/'adlc3_song.pak.xen').write_bytes(b'chart')
        for b in banks:(p/f'dlc3_{b}.fsb.xen').write_bytes(f'bank{b}'.encode())
        return p
    def items(self):return discover(self.src,self.out,self.cache,gh_recovery=True)
    def recover(self,name):
        items=self.items();item=next(i for i in items if name in i['origin']);ini=None if item.get('gh_orphan') else Path(item['path'])
        with patch('dlc_recovery.read_qb',side_effect=read):return Index(items).recover(item,ini,self.r/'staged')
    def batch(self):
        with patch('dlc_recovery.read_qb',side_effect=read),patch('gh2yarg.read_qb',side_effect=read),patch('gh2yarg.extract_bank',side_effect=audio):
            return batch(self.src,self.out,workers=1)
    def test_local_backup_ini_recovers_and_publishes(self):
        p=self.package('backup',suffix='.bak')
        rows=self.batch();self.assertEqual(len(rows),1);r=rows[0]
        self.assertEqual(r['status'],'warning');self.assertIn('song.ini.bak',r['recovery']['metadata'])
        self.assertFalse((p/'song.ini').exists());self.assertTrue((p/'song.ini.bak').exists())
    def test_unidentified_complete_package_held(self):
        self.package('orphan',meta=False)
        r=self.batch()[0];self.assertEqual(r['status'],'held');self.assertIn('Missing original artist/title',r['reason'])
        self.assertFalse(list(self.out.rglob('song.ini')))
        with zipfile.ZipFile(r['held_path']) as z:self.assertIsNone(z.testzip())
    def test_missing_bank_recovered_from_exact_anchor_in_zip(self):
        a=self.package('missing',banks=(1,2))
        b=self.package('donor',banks=(3,))
        with zipfile.ZipFile(self.src/'donor.zip','w') as z:
            for p in b.iterdir():z.write(p,'DLC3/'+p.name)
        shutil.rmtree(b)
        ini,d,review=self.recover('missing');self.assertFalse(review);self.assertFalse(d['missing'])
        self.assertIn('donor.zip::',d['files']['bank 3']['source'])
        self.assertEqual((ini.parent/'dlc3_3.fsb.xen').read_bytes(),b'bank3')
        self.assertFalse((a/'dlc3_3.fsb.xen').exists())
    def test_missing_chart_recovered_from_shared_bank(self):
        self.package('missing',chart=False,banks=(1,2,3))
        self.package('donor',banks=(1,))
        ini,d,review=self.recover('missing')
        self.assertEqual((ini.parent/'adlc3_song.pak.xen').read_bytes(),b'chart')
        self.assertIn('donor',d['files']['chart']['source'])
    def test_missing_metadata_recovered_from_shared_chart(self):
        self.package('orphan',meta=False)
        self.package('donor',banks=())
        ini,d,review=self.recover('orphan')
        self.assertFalse(review);self.assertIn('donor',d['metadata']);self.assertIn('title = Title',ini.read_text())
    def test_name_only_donor_rejected(self):
        self.package('missing',chart=False,banks=(1,2))
        self.package('donor',banks=(3,))
        with self.assertRaises(RecoveryFailure) as e:self.recover('missing')
        self.assertEqual(e.exception.details['missing'],['chart','bank 3'])
        self.assertEqual(e.exception.details['rejected_donors'][0]['reason'],'no identical media anchor')
    def test_conflicting_overlap_rejected_even_with_identical_chart(self):
        self.package('missing',banks=(1,2))
        b=self.package('donor',banks=(1,3));(b/'dlc3_1.fsb.xen').write_bytes(b'unrelated')
        with self.assertRaises(RecoveryFailure) as e:self.recover('missing')
        self.assertEqual(e.exception.details['missing'],['bank 3'])
        self.assertEqual(e.exception.details['rejected_donors'][0]['reason'],'conflicting media')
    def test_conflicting_metadata_rejected(self):
        self.package('orphan',meta=False);self.package('donorA',banks=(),artist='Alpha')
        self.package('donorB',banks=(),artist='Beta')
        with self.assertRaisesRegex(RecoveryFailure,'conflicting artist/title'):self.recover('orphan')
    def test_conflicting_donor_banks_rejected(self):
        self.package('missing',banks=(1,2));self.package('donorA',banks=(3,))
        b=self.package('donorB',banks=(3,));(b/'dlc3_3.fsb.xen').write_bytes(b'other')
        with self.assertRaisesRegex(RecoveryFailure,'Conflicting bank 3'):self.recover('missing')
    def test_backed_up_or_renamed_media(self):
        p=self.package('missing')
        (p/'adlc3_song.pak.xen').rename(p/'backup_song.pak.xen.bak')
        (p/'dlc3_2.fsb.xen').rename(p/'dlc3_2.fsb')
        (p/'dlc3_3.fsb.xen').rename(p/'dlc3_3.fsb.xen.disabled')
        r=self.batch()[0];self.assertEqual(r['status'],'warning')
        self.assertTrue(any('renamed chart' in s for s in r['recovery']['repairs']))
        self.assertTrue(any('bank extension' in s for s in r['recovery']['repairs']))
    def test_monitor_orphan_held(self):
        p=self.package('orphan',meta=False);sig,ok,_=snapshot_signature(p,'folder');self.assertTrue(ok)
        with patch('dlc_recovery.read_qb',side_effect=read),patch('gh2yarg.read_qb',side_effect=read),patch('gh2yarg.extract_bank',side_effect=audio):
            r=import_item(p,'folder',sig,{'output':str(self.out),'group':'flat','drums':'keep'})
        self.assertEqual(r['results'][0]['status'],'held');self.assertFalse(list(self.out.rglob('song.ini')))
    def test_nested_orphan_detected_once(self):
        p=self.src/'DLC3'/'Content';(p/'MUSIC').mkdir(parents=True);(p/'adlc3_song.pak.xen').write_bytes(b'chart')
        for b in (1,2,3):(p/'MUSIC'/f'dlc3_{b}.fsb.xen').write_bytes(f'bank{b}'.encode())
        rows=self.batch();self.assertEqual(len(rows),1);self.assertEqual(rows[0]['status'],'held')
    def test_scan_only_orphan_does_not_persist(self):
        self.package('orphan',meta=False)
        with patch('dlc_recovery.read_qb',side_effect=read),patch('gh2yarg.read_qb',side_effect=read),patch('gh2yarg.extract_bank',side_effect=audio):
            r=batch(self.src,self.out,workers=1,scan_only=True)[0]
        self.assertEqual(r['status'],'scanned');self.assertFalse(list(self.out.rglob('*.zip')))
