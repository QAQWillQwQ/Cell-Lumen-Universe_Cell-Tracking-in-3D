from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

import final_volume_review as final


def body(cid, size=1, **values):
    return dict(cell_id=cid, center_xyz=[1., 2., 3.],
                shape_matrix=(np.eye(3)*size).tolist(), event='continuation', **values)


def edge(parent, child, kind='continuation', frame=1):
    return dict(from_frame=frame, from_cell_id=parent, to_frame=frame+1,
                to_cell_id=child, kind=kind)


def flags(parents, chosen, settings, spacing):
    return [dict(hypothesis_id=o['hypothesis_id'], body_index=i)
            for o in chosen for i, c in enumerate(o['cells']) if c['shape_matrix'][0][0] > 9]


def reviewed(image, parents, chosen, settings, spacing, compare, **kwargs):
    return dict(status='complete', reviews=[dict(f, status='completed_unresolved',
        boundary_correctness_verified=False, triggers=['frame_median_volume_above_calibrated_limit'],
        ratio_to_frame_median=4., ratio_to_previous=None,
        image_evidence=dict(status='needs_review', model_reports=[dict(status='scored', background=b,
            template=t) for b in ('constant', 'affine', 'quadratic') for t in ('mask', 'smooth')]))
        for f in flags(parents, chosen, settings, spacing)])


class FinalVolumeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT'))
        self.root = Path(self.temp.name)
        self.settings = dict(roi_extent_multiplier=2., volume_sanity_review={
            'schema': 'volume_sanity_review_v1', 'same_frame_volume_ratio': [.1, 3.5],
            'continuation_volume_ratio': [.25, 2.5], 'calibration_sha256': '0'*64})

    def tearDown(self):
        self.temp.cleanup()

    def inputs(self):
        data = dict(coordinate_system={'order': 'xyz', 'units': 'raw_voxel'},
                    frames=[dict(frame=1, cells=[body('A')]),
                            dict(frame=2, cells=[body('A', 16)]),
                            dict(frame=3, cells=[body('A')])],
                    edges=[edge('A', 'A'), edge('A', 'A', frame=2)])
        source = self.root/'lineage.json'
        source.write_text(json.dumps(data))
        (self.root/'prediction_seal.json').write_text(json.dumps({'status': 'complete',
            'lineage_sha256': final.sha(source)}))
        images = []
        for f in range(1, 4):
            path = self.root/f't{f:03d}.tif'
            path.write_bytes(b'raw image placeholder')
            images.append(dict(frame=f, image_path=str(path), image_sha256=final.sha(path), shape_zyx=[4, 4, 4]))
        manifest = self.root/'manifest.json'
        manifest.write_text(json.dumps(dict(settings=self.settings, frames=images,
            coordinate_system=dict(spacing_xyz=[1., 1., 4.]))))
        return source, manifest

    def run_review(self, source, manifest, **kwargs):
        return final.run_final_volume_review(source, manifest, self.settings,
            self.root/'audit', collect=flags, review=kwargs.pop('review', reviewed),
            image_reader=kwargs.pop('image_reader', lambda p: np.ones((4, 4, 4))), **kwargs)

    def test_actual_previous_edge_beats_old_birth_parent_metadata(self):
        data = dict(frames=[dict(frame=8, cells=[body('A'), body('B')]),
            dict(frame=9, cells=[body('A', parent_id='B')])], edges=[edge('A', 'A', frame=8)])
        parents, chosen, _ = final.frame_context(data, 1)
        self.assertEqual(parents[chosen[0]['parent_index']]['cell_id'], 'A')
        self.assertEqual(chosen[0]['kind'], 'continuation')

    def test_division_and_new_birth_are_not_continuations(self):
        data = dict(frames=[dict(frame=1, cells=[body('A')]),
            dict(frame=2, cells=[body('B'), body('C'), body('D')])],
            edges=[edge('A', 'B', 'division'), edge('A', 'C', 'division')])
        parents, chosen, _ = final.frame_context(data, 1)
        self.assertEqual([(o['kind'], len(o['cells'])) for o in chosen], [('division', 2), ('birth', 1)])
        self.assertIsNone(chosen[1]['parent_index'])
        _, first, _ = final.frame_context(data, 0)
        self.assertIsNone(first[0]['parent_index'])

    def test_ambiguous_or_missing_previous_edge_is_rejected(self):
        data = dict(frames=[dict(frame=1, cells=[body('A'), body('B')]),
            dict(frame=2, cells=[body('A')])], edges=[edge('A', 'A'), edge('B', 'A')])
        with self.assertRaises(ValueError):
            final.frame_context(data, 1)
        data['edges'] = [edge('missing', 'A')]
        with self.assertRaises(ValueError):
            final.frame_context(data, 1)

    def test_only_flagged_frame_reads_tiff_and_sealed_bytes_unchanged(self):
        source, manifest = self.inputs()
        before = source.read_bytes()
        read = []
        binding = self.run_review(source, manifest, image_reader=lambda p: (read.append(p.name) or np.ones((4, 4, 4))))
        self.assertEqual(read, ['t002.tif'])
        self.assertEqual(source.read_bytes(), before)
        links, summary = final.load_volume_review_links(binding, source, manifest)
        self.assertEqual(set(links), {(2, 'A')})
        self.assertEqual(summary['unresolved_bodies'], 1)
        self.assertFalse(links[2, 'A']['boundary_correctness_verified'])

    def test_resource_failure_blocks_export_binding_and_preserves_failed_receipt(self):
        source, manifest = self.inputs()
        def failed(*args, **kwargs):
            result = reviewed(*args, **kwargs)
            result['reviews'][0]['image_evidence'] = {'status': 'resource_limit'}
            return result
        with self.assertRaisesRegex(RuntimeError, 'Incomplete scene computation'):
            self.run_review(source, manifest, review=failed)
        self.assertFalse((self.root/'audit/attempt_0001/receipt.json').exists())
        failure_path = self.root/'audit/attempt_0001/failed_receipt.json'
        self.assertEqual(json.loads(failure_path.read_text())['status'], 'failed')
        before = failure_path.read_bytes()
        binding = self.run_review(source, manifest)
        self.assertIn('attempt_0002', binding['path'])
        self.assertEqual(failure_path.read_bytes(), before)
        self.assertEqual(final.load_volume_review_links(binding, source, manifest)[1]['unresolved_bodies'], 1)

    def test_raw_hash_change_and_changed_settings_rejected(self):
        source, manifest = self.inputs()
        (self.root/'t002.tif').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'Raw TIFF changed'):
            self.run_review(source, manifest)
        with self.assertRaisesRegex(ValueError, 'settings differ'):
            final.run_final_volume_review(source, manifest, dict(self.settings, roi_extent_multiplier=3.),
                self.root/'other_audit', collect=flags, review=reviewed)

    def test_exception_audit_is_retained_and_hash_bound(self):
        source, manifest = self.inputs()
        class ReviewFailure(RuntimeError):
            audit = {'status': 'failed', 'reviews': [{'hypothesis_id': 'affected_body',
                'image_evidence': {'status': 'resource_limit', 'estimated_peak_bytes': 123456}}]}
        def failed(*args, **kwargs):
            raise ReviewFailure('image review failed')
        with self.assertRaisesRegex(ReviewFailure, 'image review failed'):
            self.run_review(source, manifest, review=failed)
        receipt = json.loads((self.root/'audit/attempt_0001/failed_receipt.json').read_text())
        evidence = receipt['failed_model_evidence']
        self.assertEqual(evidence['frame'], 2)
        self.assertEqual(final.sha(evidence['path']), evidence['sha256'])
        self.assertEqual(json.loads(Path(evidence['path']).read_text())['audit'], ReviewFailure.audit)

    def test_receipt_and_image_evidence_hash_changes_rejected(self):
        source, manifest = self.inputs()
        binding = self.run_review(source, manifest)
        path = self.root/'audit/attempt_0001/f0002.json'
        path.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'evidence hash changed'):
            final.load_volume_review_links(binding, source, manifest)
        Path(binding['path']).write_text('{}')
        with self.assertRaisesRegex(ValueError, 'receipt hash changed'):
            final.load_volume_review_links(binding, source, manifest)

    def test_missing_flag_review_and_geometry_mutation_rejected(self):
        source, manifest = self.inputs()
        with self.assertRaisesRegex(RuntimeError, 'every flagged body'):
            self.run_review(source, manifest, review=lambda *a, **k: dict(status='complete', reviews=[]))
        def mutate(image, parents, chosen, *args, **kwargs):
            result = reviewed(image, parents, chosen, *args, **kwargs)
            chosen[0]['cells'][0]['center_xyz'][0] += 1
            return result
        with self.assertRaisesRegex(RuntimeError, 'modified inference geometry'):
            final.run_final_volume_review(source, manifest, self.settings, self.root/'audit2',
                collect=flags, review=mutate, image_reader=lambda p: np.ones((4, 4, 4)))

    def test_audit_does_not_open_any_gt_or_csv(self):
        source, manifest = self.inputs()
        original = Path.open
        seen = []
        def opened(path, *args, **kwargs):
            seen.append(path)
            if path.suffix.lower() == '.csv':
                raise AssertionError('GT or CSV opened during inference audit')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'open', opened):
            self.run_review(source, manifest)
        self.assertFalse(any(path.suffix == '.csv' for path in seen))

    def test_partial_attempt_is_preserved_on_retry(self):
        source, manifest = self.inputs()
        partial = self.root/'audit/attempt_0001'
        partial.mkdir(parents=True)
        evidence = partial/'partial_unique_evidence.json'
        evidence.write_text('{"partial":true}')
        binding = self.run_review(source, manifest)
        self.assertIn('attempt_0002', binding['path'])
        self.assertEqual(evidence.read_text(), '{"partial":true}')

    def test_calibration_is_bound_without_opening_recorded_gt(self):
        source = self.root/'policy.json'
        source.write_text(json.dumps({'schema': 'volume_review_policy_calibration_v1',
            'thresholds': {'peer_small': .1, 'peer_large': 3.5, 'growth_small': .25, 'growth_large': 2.5},
            'GT_bindings': [{'path': '/nonexistent/GT.csv'}]}))
        settings = deepcopy(self.settings)
        settings['volume_sanity_review']['calibration_sha256'] = final.sha(source)
        config = {'volume_review_calibration': {'path': 'celluniverse://policy.json', 'sha256': final.sha(source)}}
        binding, files = final.freeze_calibration(config, self.root, self.root/'prepared', settings,
            lambda value, root: root/value.removeprefix('celluniverse://'))
        self.assertEqual(final.sha(binding['path']), final.sha(source))
        self.assertEqual(list(files), ['inputs/volume_review_calibration.json'])
        settings['volume_sanity_review']['same_frame_volume_ratio'][1] = 3.0
        with self.assertRaisesRegex(ValueError, 'limits differ'):
            final.freeze_calibration(config, self.root, self.root/'other', settings,
                lambda value, root: root/value.removeprefix('celluniverse://'))


if __name__ == '__main__':
    unittest.main()
