import copy
import json
from pathlib import Path
import tempfile
import unittest
from tools.freeze_ca_gt import read,write,sha,verify,resolve_inputs,safe,CURRENT

ROOT=Path(__file__).resolve().parents[1]

class FreezeTests(unittest.TestCase):
    def test_full_snapshot_scope_and_review_status_preserved(self):
        manifest=verify(ROOT)
        frozen=read(ROOT/manifest['announcement_gt'])
        source=ROOT/'data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json'
        if not source.exists():source=Path('E:/work/_UBS/combined-ca-1218')/source.relative_to(ROOT)
        self.assertEqual(frozen['references'],read(source)['references'])
        self.assertEqual(manifest['summary']['announcement_count'],230)
        self.assertEqual(manifest['summary']['event_count'],191)
        self.assertEqual(manifest['summary']['review_status']['source_reviewed'],14)

    def test_pending_ex_date_does_not_close_lifecycle(self):
        m=verify(ROOT);life=read(ROOT/m['lifecycle_gt'])
        event=next(e for e in life['events'] if e['event_key']=='CA-rights-01')
        self.assertEqual(event['pending_fields'],['ex_date'])
        self.assertTrue(event['non_ex_required_complete'])
        self.assertFalse(event['full_required_complete'])
        self.assertEqual(event['tracking_state'],'AWAITING_REQUIRED_DISCLOSURE')
        self.assertIsNone(event['stop_reason'])

    def test_changed_snapshot_is_rejected(self):
        m=verify(ROOT);pointer=read(ROOT/CURRENT)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);manifest=copy.deepcopy(m)
            # A targeted corrupt file must fail before further files are loaded.
            write(root/'tampered.json',{'changed':True})
            manifest['inventory']=[{'path':'tampered.json','bytes':1,'sha256':'0'*64}]
            write(root/'manifest.json',manifest)
            pointer.update(manifest='manifest.json',manifest_sha256=sha(root/'manifest.json'))
            write(root/CURRENT,pointer)
            with self.assertRaisesRegex(ValueError,'Frozen file modified'):verify(root)

    def test_manifest_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'manifest.json',{'changed':True})
            write(root/CURRENT,{'manifest':'manifest.json','manifest_sha256':'0'*64})
            with self.assertRaisesRegex(ValueError,'Manifest hash mismatch'):verify(root)

    def test_resolver_pins_both_frozen_inputs_and_requires_override_pair(self):
        a,l,version=resolve_inputs(ROOT)
        self.assertTrue(a.exists() and l.exists())
        self.assertEqual(version,read(ROOT/CURRENT)['freeze_id'])
        with self.assertRaisesRegex(ValueError,'Specify both'):resolve_inputs(ROOT,Path('one.json'))
        with self.assertRaisesRegex(ValueError,'Path escapes'):safe(ROOT,'../escape.json')

if __name__=='__main__':unittest.main()
