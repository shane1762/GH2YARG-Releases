"""Regression coverage for large-import finalization."""
import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from duplicates import indexed_profiles,report

class V29(unittest.TestCase):
    def test_718_processed_songs_are_not_reverified(self):
        rows=[];entries={};calls=[]
        class Index:
            def matches(self,k,exclude=()):
                remaining=[p for p in entries[k] if p['folder'] not in exclude]
                calls.extend(p['folder'] for p in remaining)
                return [(Path(p['folder']),p) for p in remaining]
        for i in range(718):
            k=('artist',str(i));p={'folder':'library/song'+str(i),'key':'artist|'+str(i)}
            entries[k]=[p];rows.append({'title_key':k,'profile':p})
        alternate={'folder':'library/alternate','key':'artist|0'}
        entries[('artist','0')].append(alternate)
        existing={'folder':'library/previous','key':'artist|1'}
        entries[('artist','1')].append(existing)
        rows.append({'title_key':('artist','1'),'existing_profile':existing})
        progress=[]
        self.assertEqual(list(indexed_profiles(rows,Index(),lambda *a:progress.append(a))),[existing,alternate])
        self.assertEqual(calls,['library/alternate'])
        self.assertEqual(progress[-1][1:3],(718,718))
    def test_scan_walk_progress_and_control_folder_excluded(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);dst=root/'library';dst.mkdir();out=root/'reports';out.mkdir()
            for name in ('song','_GH2YARG/hidden'):
                p=dst/name;p.mkdir(parents=True);(p/'song.ini').touch()
            seen=[]
            with patch('duplicates.profile',side_effect=lambda p:seen.append(p) or {'key':str(p),'folder':str(p)}):
                events=[];self.assertEqual(report([],dst,out,progress=lambda *a:events.append(a)),[])
            self.assertEqual(seen,[dst/'song'])
            self.assertTrue(any(x[0]=='Inspecting destination folders' for x in events))
            self.assertEqual(events[-1][0],'Writing duplicate reports')
            self.assertTrue((out/'duplicates.json').exists())
    def test_ui_finalization_state_and_small_completion_payload(self):
        ui=Path(__file__).with_name('Launcher.ps1').read_text(encoding='utf-8-sig')
        self.assertIn("phase -eq 'finalizing'",ui)
        self.assertIn('Finalizing |',ui)
        self.assertIn('results_ui.json',ui)
        engine=Path(__file__).with_name('batch_engine.py').read_text()
        self.assertLess(engine.index("atomic_json(run/'report.json',dict(doc,phase='finalizing'))"),engine.index('groups=duplicate_report'))
        self.assertLess(engine.index("atomic_json(control/'latest_report.json'"),engine.index("status(phase,dict(warnings="))
if __name__=='__main__':unittest.main()
