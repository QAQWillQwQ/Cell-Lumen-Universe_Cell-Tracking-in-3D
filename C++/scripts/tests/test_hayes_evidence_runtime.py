"""Provenance, resumability and observation identity of the shared review entry."""
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import tifffile
import yaml

import hayes_evidence_runtime as runtime
from hayes_temporal_runtime import read_json, sha, write_json


def cell(name, x):
    return dict(cell_id=name, center_xyz=[x, 8, 8],
                shape_matrix=np.diag([4., 4., 4.]).tolist(),
                cellLabels=['Unreviewed'], classification_review={'provisional': True})


def edge(source, target):
    return dict(from_frame=1, to_frame=2, from_cell_id=source,
                to_cell_id=target, kind='continuation')


class EvidenceRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.profile = self.root/'renamed.yaml'
        self.profile.write_bytes((runtime.SCRIPTS.parent/
            'config/experimental/JointEvidenceReviewDevelopment.yaml').read_bytes())
        self.tracked, self.base, self.output = [self.root/n for n in ('tracked', 'baseline', 'output')]
        coords = dict(order='xyz', units='raw_voxel', spacing_xyz=[1, 1, 4])
        self.data = dict(coordinate_system=coords, frames=[
            dict(frame=1, cells=[cell('a', 6), cell('b', 14)]),
            dict(frame=2, cells=[cell('a', 7), cell('c', 15)])], edges=[edge('a', 'a')])
        z, y, x = np.mgrid[:20, :20, :24]
        image = (30+100*np.exp(-((x-6)**2+(y-8)**2+(z-8)**2)/8)).astype('uint16')
        raw = self.root/'raw.tif';tifffile.imwrite(raw, image)
        self.manifest = dict(status='complete', coordinate_system=coords,
            settings=dict(roi_extent_multiplier=1.5), frames=[
                dict(frame=f, image_path=str(raw), image_sha256=sha(raw), shape_zyx=list(image.shape))
                for f in (1, 2, 3)])
        baseline = deepcopy(self.data)
        baseline['frames'].append(dict(frame=3, cells=[cell('a', 8), cell('c', 16)]))
        baseline['edges'].append(dict(from_frame=2, to_frame=3, from_cell_id='a',
                                     to_cell_id='a', kind='continuation'))
        write_json(self.base/'manifest.json', self.manifest)
        write_json(self.base/'lineage.json', baseline)
        write_json(self.base/'prediction_seal.json', dict(
            manifest_sha256=sha(self.base/'manifest.json'), lineage_sha256=sha(self.base/'lineage.json')))
        write_json(self.tracked/'lineage.json', self.data)
        write_json(self.tracked/'prediction_seal.json', dict(status='complete', gt_access=False,
            lineage_sha256=sha(self.tracked/'lineage.json'), stamp=dict(
                profile_sha256=sha(runtime.profile_parent(self.profile)),
                baseline_manifest_sha256=sha(self.base/'manifest.json'),
                baseline_lineage_sha256=sha(self.base/'lineage.json'))))

    def test_profile_may_move_but_cannot_change_policy_or_parent(self):
        runtime.profile_parent(self.profile)
        document = yaml.safe_load(self.profile.read_text())
        for update in ({'rejection': 'remove_all_small_cells'}, {'per_dataset': {}}):
            self.profile.write_text(yaml.safe_dump(dict(document, **update)))
            with self.assertRaises(ValueError):runtime.profile_parent(self.profile)
        document['upstream']['sha256'] = '0'*64
        self.profile.write_text(yaml.safe_dump(document))
        with self.assertRaises(ValueError):runtime.profile_parent(self.profile)

    def test_sealed_raw_sources_and_scope_are_checked(self):
        _, native, _ = runtime.validate_input(self.profile, self.tracked, self.base, self.output, 2)
        self.assertEqual([f['frame'] for f in native['frames']], [1, 2])
        self.assertTrue(all(e['to_frame'] <= 2 for e in native['edges']))
        with self.assertRaises(ValueError):
            runtime.validate_input(self.profile, self.tracked, self.base, self.tracked/'child', 2)
        with self.assertRaises(ValueError):
            runtime.validate_input(self.profile, self.tracked, self.base, self.output, 1)
        self.tracked.joinpath('lineage.json').write_text('{}')
        with self.assertRaises(ValueError):
            runtime.validate_input(self.profile, self.tracked, self.base, self.output, 2)

    def test_ground_truth_or_different_baseline_seal_is_rejected(self):
        path = self.tracked/'prediction_seal.json';seal = read_json(path)
        for key, value in [('gt_access', True), ('status', 'incomplete')]:
            write_json(path, dict(seal, **{key: value}))
            with self.assertRaises(ValueError):
                runtime.validate_input(self.profile, self.tracked, self.base, self.output, 2)
        changed = deepcopy(seal);changed['stamp']['baseline_manifest_sha256'] = 'wrong'
        write_json(path, changed)
        with self.assertRaises(ValueError):
            runtime.validate_input(self.profile, self.tracked, self.base, self.output, 2)

    def test_connection_audit_keeps_source_ids_after_reidentification(self):
        proposed = [edge('b', 'c')];before = deepcopy(self.data)
        with patch.object(runtime, 'propose_connections', return_value=(proposed, [{'selected': proposed}])):
            result = runtime.compose_connections(self.data, self.manifest, self.data, {})
        self.assertEqual(self.data, before)
        self.assertEqual(result['added_edges'], [edge('b', 'c')])
        self.assertEqual(result['audits'][0]['selected'], [edge('b', 'c')])
        final = result['lineage']
        self.assertEqual(len(final['edges']), 2)
        self.assertEqual(final['frames'][0]['cells'][1]['cell_id'], final['frames'][1]['cells'][1]['cell_id'])

    def test_runtime_preserves_bodies_and_reuses_verified_stages(self):
        def score(image, target, *args, **kwargs):
            return dict(status='scored', cv_gain=-1. if target['cell_id'] == 'b' else 1.)
        with contextlib.redirect_stdout(io.StringIO()), patch.object(runtime, 'score_body_presence', side_effect=score):
            first = runtime.refine(self.profile, self.tracked, self.base, self.output, 2)
        seal = read_json(self.output/'prediction_seal.json')
        self.assertFalse(seal['gt_access'])
        self.assertEqual(seal['removed_observations'], [[1, 'b']])
        self.assertEqual([len(f['cells']) for f in first['frames']], [1, 2])
        with contextlib.redirect_stdout(io.StringIO()), patch.object(runtime, 'score_body_presence', side_effect=AssertionError('Cache not used')):
            second = runtime.refine(self.profile, self.tracked, self.base, self.output, 2)
        self.assertEqual(first, second)
        stage = self.output/'stages/body/f0001.json'
        damaged = read_json(stage);damaged['result'][0]['cv_gain'] = 100
        write_json(stage, damaged)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            runtime.refine(self.profile, self.tracked, self.base, self.output, 2)

    def test_texture_hash_survives_json_frame_keys_above_nine(self):
        store = runtime.StageStore(self.output, {'source': 'fixed'})
        with contextlib.redirect_stdout(io.StringIO()), patch.object(runtime, 'affinity', return_value={
                2: {'value': 2.}, 10: {'value': 10.}}):
            first = store.get('texture.json', lambda: runtime.texture_evidence([], [1, 1, 4], None))
        with contextlib.redirect_stdout(io.StringIO()):
            second = store.get('texture.json', lambda: self.fail('Verified stage should be reused'))
        self.assertEqual(first, second)
        self.assertEqual(set(second), {'2', '10'})

    def test_block_profile_selects_one_model_and_preserves_unscored_body(self):
        self.profile.write_bytes((runtime.SCRIPTS.parent/
            'config/experimental/JointBlockEvidenceDevelopment.yaml').read_bytes())
        runtime.profile_parent(self.profile)
        def score(image, target, *args):
            if target['cell_id'] == 'b':
                return dict(status='outside_image')
            # Negative selected-shape evidence is diagnostic, not this policy.
            return dict(status='scored', conditional_log_evidence=1., selected_log_evidence=-5.)
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(runtime, 'score_body_presence', side_effect=AssertionError('Do not stack filters')), \
                patch.object(runtime, 'score_block_presence', side_effect=score):
            result = runtime.refine(self.profile, self.tracked, self.base, self.output, 2)
        self.assertEqual(result['body_rejection']['removed'], [])
        self.assertEqual(result['body_rejection']['evidence'], 'conditional_block_bic')
        self.assertEqual([len(f['cells']) for f in result['frames']], [2, 2])
        document = yaml.safe_load(self.profile.read_text())
        document['body_evidence'] = 'unverified_model'
        self.profile.write_text(yaml.safe_dump(document))
        with self.assertRaises(ValueError):runtime.profile_parent(self.profile)


if __name__ == '__main__':
    unittest.main()
