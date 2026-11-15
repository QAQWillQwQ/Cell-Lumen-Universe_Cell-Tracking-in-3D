"""Regression checks for feasible timing proposals and region evidence."""
import sys
from copy import deepcopy
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_joint.physical_evidence import _bottleneck, _feasible_pair, _groups, repair_geometry
from hayes_tracking.ellipsoid_contact import ellipsoid_contact


class PhysicalEvidenceTests(unittest.TestCase):
    def repair_pair(self, *, distinct_basins=True, predecessors='independent', past_separated=False, reviewed=False, propagated=False):
        def body(cid, x, tensor=None):
            return dict(cell_id=cid, center_xyz=[x, 16., 16.],
                        shape_matrix=(np.diag([9., 9., 9.]) if tensor is None else tensor).tolist())

        previous = [body('old_a', 16.), body('old_b', 32.)]
        if reviewed:
            for c in previous: c['initialization']='human_reviewed_boundary'
        current = [body('a', 16.), body('b', 32.)]
        if propagated:
            for c in current: c['initialization']='human_reviewed_boundary'
        future = [body('c', 24., np.diag([169., 16., 16.]))]
        edges = [dict(from_frame=1, from_cell_id='a', to_frame=2, to_cell_id='c', kind='continuation')]
        for cid, parent in [('a', 'old_a'), ('b', 'old_b')]:
            if predecessors == 'missing' and cid == 'b':
                continue
            edges.append(dict(from_frame=0,
                              from_cell_id='old_a' if predecessors == 'division' else parent,
                              to_frame=1, to_cell_id=cid,
                              kind='division' if predecessors == 'division' else 'continuation'))
        lineage = dict(coordinate_system=dict(spacing_xyz=[1., 1., 1.]),
                       frames=[dict(frame=f, cells=c) for f, c in enumerate([previous, current, future])],
                       edges=edges)
        z, y, x = np.mgrid[:33, :33, :49]
        yz = (y-16.)**2+(z-16.)**2
        image = (np.exp(-((x-16.)**2+yz)/8.) + np.exp(-((x-32.)**2+yz)/8.)
                 if distinct_basins else np.exp(-((x-24.)**2+yz)/200.))
        # Hold registration at its explicitly uncertain case, while using
        # the actual 3D basin calculation and candidate ownership geometry.
        original = deepcopy(lineage)
        with patch('hayes_joint.physical_evidence._project',
                   side_effect=lambda cells, registration, spacing: [dict(c, fit_mse=1.) for c in cells]):
            result = repair_geometry(lineage, dict(coordinate_system=lineage['coordinate_system']),
                                   lambda f: {}, lambda f: (np.exp(-((x-16.)**2+yz)/8.) + np.exp(-((x-32.)**2+yz)/8.) if past_separated and f==0 else image))
        self.assertEqual(lineage, original)
        return result

    def test_independent_continuations_keep_current_distinct_3d_basins(self):
        geometry, events = self.repair_pair()
        event = next(e for e in events if e['frame'] == 1)
        self.assertGreater(event['saddle'], 0.)
        self.assertTrue(event['protected_observed_basins'])
        self.assertFalse(event['merge'])
        self.assertEqual(len(geometry['frames'][1]['cells']), 2)

    def test_independent_history_does_not_preserve_same_basin_duplicates(self):
        geometry, events = self.repair_pair(distinct_basins=False)
        event = next(e for e in events if e['frame'] == 1)
        self.assertEqual(event['saddle'], 0.)
        self.assertTrue(event['independent_predecessors'])
        self.assertFalse(event['protected_observed_basins'])
        self.assertTrue(event['merge'])
        self.assertEqual(len(geometry['frames'][1]['cells']), 1)

    def test_missing_predecessor_or_shared_division_is_not_independent_history(self):
        for predecessor in ('missing', 'division'):
            with self.subTest(predecessor=predecessor):
                _, events = self.repair_pair(predecessors=predecessor)
                event = next(e for e in events if e['frame'] == 1)
                self.assertGreater(event['saddle'], 0.)
                self.assertFalse(event['independent_predecessors'])
                self.assertFalse(event['protected_observed_basins'])
                self.assertTrue(event['merge'])

    def test_blurred_current_valley_does_not_erase_observed_independent_history(self):
        geometry, events = self.repair_pair(distinct_basins=False, past_separated=True)
        event = next(e for e in events if e['frame']==1)
        self.assertEqual(event['saddle'],0.)
        self.assertGreater(event['historical_basin_evidence'][0]['saddle'],0.)
        self.assertFalse(event['merge'])
        self.assertEqual(len(geometry['frames'][1]['cells']),2)

    def test_reviewed_boundary_is_not_rewritten_by_backward_geometry(self):
        geometry, events = self.repair_pair(distinct_basins=False, reviewed=True)
        # Once frame 1 also preserves the independent identities, its two
        # outgoing observations can protect frame 0 before any merge trial.
        for event in (e for e in events if e['frame']==0):
            self.assertTrue(event['protected_reviewed_boundary'])
            self.assertFalse(event['merge'])
        self.assertEqual(len(geometry['frames'][0]['cells']),2)

    def test_reviewed_independent_contact_persists_without_a_later_valley(self):
        geometry, events = self.repair_pair(distinct_basins=False, reviewed=True)
        event = next(e for e in events if e['frame']==1)
        self.assertEqual(event['saddle'],0.)
        self.assertFalse(event['protected_observed_basins'])
        self.assertTrue(event['protected_reviewed_identity_history'])
        self.assertFalse(event['merge'])
        self.assertEqual(len(geometry['frames'][1]['cells']),2)

    def test_propagated_initialization_label_does_not_freeze_later_frame(self):
        geometry, events = self.repair_pair(distinct_basins=False, propagated=True)
        event = next(e for e in events if e['frame']==1)
        self.assertFalse(event['protected_reviewed_boundary'])
        self.assertTrue(event['merge'])

    def test_connected_brightness_follows_winding_volume(self):
        volume = np.zeros((6, 10, 10))
        # Endpoints have a dark straight segment. The high path rises into a
        # different Z slice, runs behind the endpoints, then descends.
        peaks = [(1, 2, 2), (1, 2, 7)]
        for x in (2, 7):
            volume[1:5, 2, x] = 6
            volume[4, 2:8, x] = 6
        volume[4, 7, 2:8] = 6
        for peak in peaks:
            volume[peak] = 10
        self.assertEqual(_bottleneck(volume, peaks), 6)
        volume[4, 7, 4] = 1
        self.assertEqual(_bottleneck(volume, peaks), 1)

    def test_voxel_error_changes_proposal_bound_without_moving_bodies(self):
        def body(z):
            return dict(center_xyz=[0., 0., z], shape_matrix=np.diag([9., 9., 1.]))
        pair = [body(2.1), body(-1.5)]
        future = body(0.)
        self.assertEqual(list(_groups(pair, [future], False)), [])
        groups = list(_groups(pair, [future], True))
        self.assertEqual(len(groups), 1)
        self.assertEqual([x['center_xyz'][2] for x in groups[0][1]], [2.1, -1.5])
        np.testing.assert_array_equal(groups[0][0]['shape_matrix'], np.diag([9.,9.,1.]))

    def test_contact_projection_preserves_tangential_dimensions(self):
        pair = [dict(center_xyz=[x, 0., 0.], shape_matrix=np.diag([4., 9., 1.]))
                for x in (-1., 1.)]
        self.assertEqual(ellipsoid_contact(*pair)['relation'], 'intersecting')
        feasible = _feasible_pair(pair, [])
        self.assertNotEqual(ellipsoid_contact(*feasible)['relation'], 'intersecting')
        for before, after in zip(pair, feasible):
            np.testing.assert_allclose(np.diag(after['shape_matrix']), [1., 9., 1.])
            np.testing.assert_array_equal(before['center_xyz'], after['center_xyz'])
        self.assertIsNone(_feasible_pair(pair, [dict(pair[0])]))


if __name__ == '__main__':
    unittest.main()
