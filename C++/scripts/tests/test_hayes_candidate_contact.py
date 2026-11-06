"""Coincident native alternatives survive until assignment; different centers can still be separated."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking.candidate_contact import separate_candidate_ellipsoids
from hayes_tracking.ellipsoid_contact import body_intersection


class CandidateContactTests(unittest.TestCase):
    def test_coincident_proposals_are_kept_and_other_pairs_separated(self):
        cells = [dict(cell_id=key, center_xyz=[x, 3., 2.],
                      shape_matrix=np.diag([radius**2, 4., 2.]).tolist())
                 for key, x, radius in [('a', 4., 3.), ('neighbor', 7., 3.), ('b', 4., 2.)]]
        initial = deepcopy(cells)
        result, changes, deferred = separate_candidate_ellipsoids(cells)
        self.assertEqual(cells, initial)
        self.assertEqual(deferred, [['a', 'b']])
        self.assertTrue(changes)
        self.assertEqual([c['center_xyz'] for c in result], [c['center_xyz'] for c in cells])
        self.assertTrue(body_intersection(result[0], result[2]))
        self.assertFalse(body_intersection(result[0], result[1]))
        self.assertFalse(body_intersection(result[2], result[1]))

    def test_invalid_tensor_in_coincident_group_is_rejected(self):
        valid = dict(cell_id='valid', center_xyz=[1., 2., 3.], shape_matrix=np.eye(3).tolist())
        invalid = dict(valid, cell_id='invalid', shape_matrix=np.zeros((3, 3)).tolist())
        with self.assertRaises(ValueError):
            separate_candidate_ellipsoids([valid, invalid])
