"""Export safety checks; temporary fixtures stay in the experiment directory."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from export_hayes_studio_review import checked_seal, export, EXPERIMENTS, verify_unreviewed_inventory

ROOT = EXPERIMENTS


class ExportSealTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='export_guard_',dir=ROOT)
        self.root = Path(self.temp.name)
        self.source = self.root/'lineage.json'
        self.source.write_text('{"frames": [], "edges": []}')
        self.seal = self.root/'prediction_seal.json'
        self.digest = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def tearDown(self):
        self.temp.cleanup()

    def test_unsealed_and_incomplete_predictions_rejected(self):
        with self.assertRaises(FileNotFoundError):
            checked_seal(self.source,self.seal)
        self.seal.write_text(json.dumps(dict(status='partial',lineage_sha256=self.digest)))
        with self.assertRaises(ValueError):
            checked_seal(self.source,self.seal)

    def test_complete_seal_must_match_exact_prediction_bytes(self):
        self.seal.write_text(json.dumps(dict(status='complete',lineage_sha256=self.digest)))
        self.assertEqual(checked_seal(self.source,self.seal)[0],self.digest)
        self.source.write_text('{"frames": [1], "edges": []}')
        with self.assertRaises(ValueError):
            checked_seal(self.source,self.seal)

    def test_existing_user_csv_is_never_replaced(self):
        self.seal.write_text(json.dumps(dict(status='complete',lineage_sha256=self.digest)))
        target=self.root/'edited.csv';target.write_text('unique user edit')
        with self.assertRaises(FileExistsError):
            export(self.source,self.root/'unused_manifest',self.root/'unused_schema',target)
        self.assertEqual(target.read_text(),'unique user edit')


class ExportInventoryTests(unittest.TestCase):
    def test_suggested_anchor_still_requires_confirmation(self):
        inventory = SimpleNamespace(frames=(1,2,3), gaps=(), anchor_frame=3,
                                    anchor_confirmation_required=True, trusted_prefix_confirmed=False)
        verify_unreviewed_inventory(inventory, [1,2,3])
        inventory.anchor_confirmation_required = False
        with self.assertRaises(AssertionError):
            verify_unreviewed_inventory(inventory, [1,2,3])

    def test_confirmed_prediction_is_rejected_even_at_first_frame(self):
        inventory = SimpleNamespace(frames=(1,2), gaps=(), anchor_frame=1,
                                    anchor_confirmation_required=False, trusted_prefix_confirmed=True)
        with self.assertRaises(AssertionError):
            verify_unreviewed_inventory(inventory, [1,2])


if __name__=='__main__':
    unittest.main()
