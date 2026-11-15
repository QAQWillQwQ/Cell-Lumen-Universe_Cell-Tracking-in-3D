"""Export safety checks; temporary fixtures stay in the experiment directory."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from export_hayes_studio_review import checked_seal, export, EXPERIMENTS, verify_unreviewed_inventory, installed_color_probe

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



class ExportColorProbeTests(unittest.TestCase):
    def test_probe_binds_real_methods_and_preserves_branch_color_behavior(self):
        class InstalledBuilder:
            def _branch_review_color(self, cell):
                cache = getattr(self, '_branch_review_colors', None)
                return cache.color(cell) if cache is not None else None

            def _rgba_for_cell(self, cell, *, alpha):
                return (*(self._branch_review_color(cell) or cell.family_color), alpha)

        cell = SimpleNamespace(family_color=(.2, .4, .6), branch_color=(.9, .1, .3))
        probe = installed_color_probe(InstalledBuilder)
        self.assertIs(probe._rgba_for_cell.__func__, InstalledBuilder._rgba_for_cell)
        self.assertIs(probe._branch_review_color.__func__, InstalledBuilder._branch_review_color)
        self.assertIs(probe._rgba_for_cell.__self__, probe)
        self.assertEqual(probe._rgba_for_cell(cell, alpha=.15), (*cell.family_color, .15))
        probe._branch_review_colors = SimpleNamespace(color=lambda c: c.branch_color)
        self.assertEqual(probe._rgba_for_cell(cell, alpha=.7), (*cell.branch_color, .7))

    def test_earlier_installed_builder_without_branch_helper_still_uses_real_method(self):
        class EarlierBuilder:
            def _rgba_for_cell(self, cell, *, alpha):
                return (*cell.family_color, alpha)

        probe = installed_color_probe(EarlierBuilder)
        self.assertIs(probe._rgba_for_cell.__func__, EarlierBuilder._rgba_for_cell)
        self.assertFalse(hasattr(probe, '_branch_review_color'))
        cell = SimpleNamespace(family_color=(.1, .2, .3))
        self.assertEqual(probe._rgba_for_cell(cell, alpha=1.), (*cell.family_color, 1.))

if __name__=='__main__':
    unittest.main()
