"""Watershed proposals need both distinct raw observations and exclusive source support."""
import json
import os
from pathlib import Path
import unittest

import numpy as np

from hayes_tracking.scene_whole_basins import whole_basin_proposal


def body(x, y, z, radii):
    return dict(center_xyz=[x, y, z], shape_matrix=np.diag(np.square(radii)).tolist())


class WholeBasinTests(unittest.TestCase):
    def setUp(self):
        self.z, self.y, self.x = np.ogrid[:30, :60, :85]
        self.left = body(25, 30, 15, [7, 7, 4])
        self.right = body(59, 30, 15, [7, 7, 4])
        self.merged = body(42, 30, 15, [25, 11, 6])
        self.spacing = [1, 1, 2]

    def signal(self, x):
        return 250*np.exp(-((self.x-x)**2/25 + (self.y-30)**2/25 + (self.z-15)**2/9)/2)

    def test_all_sources_assigned_once_and_source_order_does_not_change_geometry(self):
        image = self.signal(25) + self.signal(59)
        duplicate = body(26, 30, 15, [5, 6, 3])
        sources = [self.left, self.right, duplicate]
        a = whole_basin_proposal(image, sources, self.spacing, self.merged)
        b = whole_basin_proposal(image, [self.right, duplicate, self.left], self.spacing, self.merged)
        self.assertEqual(a['source_groups'], [[0, 2], [1]])
        self.assertEqual(b['source_groups'], [[1, 2], [0]])
        self.assertEqual(a['bodies'], b['bodies'])
        self.assertEqual(a['peaks_xyz'], [[25, 30, 15], [59, 30, 15]])

    def test_extra_peak_and_single_textured_lobe_abstain(self):
        sources = [self.left, self.right]
        three = self.signal(25) + self.signal(42) + self.signal(59)
        self.assertIsNone(whole_basin_proposal(three, sources, self.spacing, self.merged))
        bulge = self.signal(42) + 0.2*self.signal(45)
        self.assertIsNone(whole_basin_proposal(bulge, sources, self.spacing, self.merged))

    def test_sources_on_one_side_cannot_claim_peak_across_dark_gap(self):
        image = self.signal(25) + self.signal(59)
        duplicate = body(26, 30, 15, [5, 6, 3])
        self.assertIsNone(whole_basin_proposal(
            image, [self.left, duplicate], self.spacing, self.merged))


@unittest.skipUnless(os.environ.get('CELL_UNIVERSE_POS4_BASELINE'),
                     'Set CELL_UNIVERSE_POS4_BASELINE to the archived November 19 Pos4 baseline folder')
class ArchivedPos4WholeBasins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ['CELL_UNIVERSE_POS4_BASELINE'])
        cls.image_dir = Path(json.loads((cls.root/'run_inputs.json').read_text())['input_directory'])
        cls.frames = {f['frame']: f['cells']
                      for f in json.loads((cls.root/'lineage.json').read_text())['frames']}

    def compare(self, frame, identity):
        import tifffile
        from hayes_tracking.final_contact import separate_final_ellipsoids
        from hayes_tracking.scene_component import _support
        from hayes_tracking.scene_evidence import compare_scenes

        selected = self.frames[frame]
        merge = next(c for c in selected if c['cell_id'] == identity)
        outside = [c for c in selected if c is not merge]
        path = self.root/f'segmentation/f{frame:04d}/detections.json'
        native = {c['cell_id']: c for c in json.loads(path.read_text())['cells']}
        sources = [native[token] for token in merge['source_candidate_ids']]
        image = tifffile.imread(self.image_dir/f'SPIMA_t{frame:03d}.tif')
        plan = whole_basin_proposal(image, sources, [1, 1, 4], merge, neighbors=outside)
        if plan is None:
            return False, []
        self.assertEqual(sorted(i for group in plan['source_groups'] for i in group),
                         list(range(len(sources))))
        bodies, _ = separate_final_ellipsoids(
            [dict(b, cell_id=str(i)) for i, b in enumerate(plan['bodies'])])
        report = compare_scenes(image, {'selected': [merge], 'lobes': bodies}, outside, [1, 1, 4],
                                selected_name='selected', required_dominance=('lobes', 'selected'))
        self.assertIn(report['status'], ('selected', 'ruled_out', 'needs_review'))
        accepted = (report['selected_name'] == 'lobes' and
                    _support(report, 'lobes', len(bodies))['supported'])
        return accepted, sorted(tuple(b['center_xyz']) for b in bodies)

    def test_two_actual_merges_and_two_single_object_controls(self):
        # Reliable GT centers, in raw TIFF coordinates, are used only after measuring each proposal.
        expected = [(8, 'cell_00006', [(249.017658, 165.919999, 29.2372881), (260.556702, 196.046173, 29.7227821),
                                        (265.255063, 142.096945, 29.2372881)]),
                    (28, 'cell_00031', [(273.18161, 168.904388, 29.8802643), (278.260014, 147.694337, 27.3109244)])]
        for f, identity, centers in expected:
            with self.subTest(frame=f, identity=identity):
                accepted, fitted = self.compare(f, identity)
                self.assertTrue(accepted)
                self.assertEqual(len(fitted), len(centers))
                distances = np.linalg.norm((np.asarray(fitted)-centers)*[1, 1, 4], axis=1)
                self.assertTrue(np.all(distances < 5), distances)
        for f, identity in [(23, 'cell_00015'), (28, 'cell_00026')]:
            with self.subTest(frame=f, identity=identity):
                self.assertFalse(self.compare(f, identity)[0])
