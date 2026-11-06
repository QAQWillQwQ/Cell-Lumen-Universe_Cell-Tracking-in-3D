import sys
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_joint.artifacts import _flag_shared, _fragment_scores, annotate_artifact_tracks


def cell(name, x):
    return dict(cell_id=name, center_xyz=[x, 5., 2.], shape_matrix=(3*np.eye(3)).tolist())


class ArtifactReviewTests(unittest.TestCase):
    def test_depth_change_and_one_frame_track_keep_source_intact(self):
        images = {i: np.arange(z*12*12).reshape(z, 12, 12)
                  for i, z in enumerate([7, 5, 6], start=1)}
        lineage = {'frames': [dict(frame=i, cells=[cell('A', 5.)] if i != 2 else
                                   [cell('A', 5.), cell('new', -15.)]) for i in images],
                   'edges': [], 'decisions': []}
        manifest = {'frames': [dict(frame=i, shape_zyx=im.shape) for i, im in images.items()],
                    'coordinate_system': {'spacing_xyz': [1., 1., 4.]}}
        original = deepcopy(lineage)
        reads = Counter()

        def get(number):
            reads[number] += 1
            return images[number]

        result, evidence = annotate_artifact_tracks(lineage, manifest, get)
        self.assertEqual(dict(reads), {1: 1, 2: 1, 3: 1})
        self.assertEqual(lineage, original)
        self.assertEqual(result, original)
        self.assertEqual(evidence, {})

    def test_overlapping_proposals_keep_weaker_identity_for_review(self):
        lineage = {'frames': [dict(frame=4, cells=[cell('strong', 0), cell('weak', 1)])]}
        evidence = {key: dict(proposed_abnormal=True, relative_model_score=score)
                    for key, score in [('strong', 5.), ('weak', 2.)]}
        _flag_shared(lineage, evidence)
        self.assertNotIn('intersects_stronger_candidate', evidence['strong'])
        self.assertEqual(evidence['weak']['intersects_stronger_candidate'],
                         [dict(frame=4, other='strong')])

    def test_fragment_never_joins_two_coexisting_track_ids(self):
        rr = lambda f: dict(frame=f, log_contrast_rel=0., log_volume_rel=0.)
        rows = {'anchor': [rr(1), rr(2)], 'simultaneous': [rr(2)], 'later': [rr(3)],
                'distant': [rr(1)]}
        cells = {k: cell(k, x) for k, x in [('anchor', 3.), ('simultaneous', 3.1),
                                             ('later', 3.2), ('distant', 30.)]}
        cells['anchor']['cellLabels'] = '["Abnormal Spheroid"]'
        lineage = {'frames': [dict(frame=f, cells=[cells[k] for k, rs in rows.items()
                                                    if any(r['frame'] == f for r in rs)])
                              for f in (1, 2, 3)]}
        before = deepcopy(lineage)
        result = _fragment_scores(rows, lineage, np.array([1., 1., 4.]))
        self.assertEqual(before, lineage)
        self.assertNotIn('simultaneous', result)
        self.assertEqual(result['later']['candidates'][0]['anchor'], 'anchor')


class FixedEvidenceOwnershipTests(unittest.TestCase):
    @staticmethod
    def scene(neighbor=True):
        shape = (21, 21, 31)
        z, y, x = np.indices(shape)
        frames, images = [], {}
        for f, cx in enumerate([8, 9, 10, 11, 10, 9], 1):
            target = dict(cell_id='moving', center_xyz=[cx, 10, 10],
                          shape_matrix=np.diag([9., 9., 9.]).tolist())
            cells = [target]
            image = 10.*((x-cx)**2+(y-10)**2+(z-10)**2 <= 9)
            if neighbor:
                cells.append(dict(cell_id='fixed', center_xyz=[17, 10, 10],
                                  shape_matrix=np.diag([4., 4., 4.]).tolist()))
                image += 1000.*((x-17)**2+(y-10)**2+(z-10)**2 <= 4)
            frames.append(dict(frame=f, cells=cells))
            images[f] = image
        manifest = dict(coordinate_system=dict(spacing_xyz=[1, 1, 1]),
                        frames=[dict(frame=f, shape_zyx=shape) for f in images])
        return dict(frames=frames), manifest, images

    @staticmethod
    def original_signature(lineage, manifest, images):
        from hayes_joint.artifacts import _fixed_boxes
        result = {}
        for key, box in _fixed_boxes(lineage, manifest).items():
            total, count = None, 0
            for frame in lineage['frames']:
                vector = images[frame['frame']][box].astype(float).ravel()
                if not len(vector):
                    continue
                vector -= vector.mean()
                norm = np.linalg.norm(vector)
                if norm > 0:
                    if total is None:
                        total = np.zeros_like(vector)
                    total += vector/norm
                    count += 1
            if total is not None:
                result[key] = float((np.linalg.norm(total)**2-count)/max(1, count*(count-1)))
        return result

    def test_neighbor_static_texture_does_not_determine_moving_target(self):
        from hayes_joint.artifacts import _measure
        lineage, manifest, images = self.scene()
        original = self.original_signature(lineage, manifest, images)
        diagnostics = {}
        _, result = _measure(lineage, manifest, images.get, diagnostics=diagnostics)
        self.assertGreater(original['moving'], .9)
        self.assertLess(result['moving'], original['moving']-.3)
        self.assertGreater(diagnostics['moving']['removed_neighbor_voxels'], 0)
        self.assertGreater(result['fixed'], .99)

    def test_no_neighbor_valid_data_exactly_matches_original(self):
        from hayes_joint.artifacts import _measure
        lineage, manifest, images = self.scene(False)
        diagnostics = {}
        rows, result = _measure(lineage, manifest, images.get, diagnostics=diagnostics)
        self.assertEqual(result, self.original_signature(lineage, manifest, images))
        self.assertEqual(diagnostics['moving']['removed_neighbor_voxels'], 0)
        self.assertEqual(diagnostics['moving']['valid_texture_frames'], 6)
        # Fragment review deliberately does not require fixed-window metadata.
        fragment_rows, no_fixed = _measure(lineage, {'coordinate_system': manifest['coordinate_system']},
                                           images.get, fixed=False)
        self.assertEqual(rows, fragment_rows)
        self.assertEqual(no_fixed, {})

    def test_one_valid_texture_frame_is_unscored(self):
        from hayes_joint.artifacts import _measure
        lineage, manifest, images = self.scene(False)
        one = {f: a if f == 1 else np.zeros_like(a) for f, a in images.items()}
        diagnostics = {}
        _, result = _measure(lineage, manifest, one.get, diagnostics=diagnostics)
        self.assertEqual(result, {})
        self.assertEqual(diagnostics['moving']['valid_texture_frames'], 1)
        self.assertEqual(diagnostics['moving']['status'], 'insufficient_texture_samples')
        # The old near-zero value was not a real measured pair correlation.
        self.assertIn('moving', self.original_signature(lineage, manifest, one))

    def test_two_valid_frames_with_constant_frames_use_only_valid_pair(self):
        from hayes_joint.artifacts import _fixed_boxes, _measure
        lineage, manifest, images = self.scene(False)
        mixed = {f: a if f <= 2 else np.zeros_like(a) for f, a in images.items()}
        diagnostics = {}
        _, result = _measure(lineage, manifest, mixed.get, diagnostics=diagnostics)
        box = _fixed_boxes(lineage, manifest)['moving']
        pair = [mixed[f][box].ravel() for f in (1, 2)]
        pair = [v-v.mean() for v in pair]
        expected = float(np.dot(*pair)/(np.linalg.norm(pair[0])*np.linalg.norm(pair[1])))
        self.assertAlmostEqual(result['moving'], expected, places=12)
        self.assertEqual(diagnostics['moving']['valid_texture_frames'], 2)
        self.assertEqual(diagnostics['moving']['status'], 'scored')

    def test_constant_and_empty_windows_remain_unscored(self):
        from hayes_joint.artifacts import _measure
        lineage, manifest, images = self.scene(False)
        zeros = {f: np.zeros_like(a) for f, a in images.items()}
        self.assertEqual(_measure(lineage, manifest, zeros.get)[1], {})
        for frame in lineage['frames']:
            frame['cells'][0]['center_xyz'] = [-100, -100, -100]
        diagnostics = {}
        self.assertEqual(_measure(lineage, manifest, images.get, diagnostics=diagnostics)[1], {})
        self.assertEqual(diagnostics['moving']['retained_voxels'], 0)

    def test_target_core_preserved_and_shared_candidates_not_neighbors(self):
        from hayes_joint.artifacts import _fixed_boxes, _fixed_evidence_masks
        lineage, manifest, images = self.scene()
        original_masks, _ = _fixed_evidence_masks(lineage, _fixed_boxes(lineage, manifest))
        for frame in lineage['frames']:
            target = frame['cells'][0]
            target['source_candidate_ids'] = ['same']
            frame['cells'].append(dict(target, cell_id='duplicate'))
        masks, _ = _fixed_evidence_masks(lineage, _fixed_boxes(lineage, manifest))
        np.testing.assert_array_equal(masks['moving'], original_masks['moving'])
        for frame in lineage['frames']:
            frame['cells'][0]['center_xyz'][0] = 14
        boxes = _fixed_boxes(lineage, manifest)
        masks, diagnostics = _fixed_evidence_masks(lineage, boxes)
        self.assertGreater(diagnostics['moving']['own_overlap_preserved'], 0)
        box = boxes['moving']
        z, y, x = np.indices(tuple(s.stop-s.start for s in box))
        own = ((x+box[2].start-14)**2+(y+box[1].start-10)**2+(z+box[0].start-10)**2) <= 9
        self.assertTrue(masks['moving'][own.ravel()].all())

    def test_future_neighbor_without_target_cannot_supply_mask(self):
        from hayes_joint.artifacts import _fixed_boxes, _fixed_evidence_masks
        lineage, manifest, images = self.scene(False)
        lineage['frames'][-1]['cells'] = [dict(cell_id='future_giant', center_xyz=[10, 10, 10],
                                            shape_matrix=np.diag([100., 100., 100.]).tolist())]
        _, diagnostics = _fixed_evidence_masks(lineage, _fixed_boxes(lineage, manifest))
        self.assertEqual(diagnostics['moving']['removed_neighbor_voxels'], 0)
