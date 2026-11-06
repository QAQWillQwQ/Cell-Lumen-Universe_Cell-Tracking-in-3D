from itertools import combinations
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking.ellipsoid_contact import ellipsoid_contact
from hayes_tracking.final_contact import separate_final_ellipsoids


def body(name, x, matrix=None):
    return dict(cell_id=name, center_xyz=list(x), shape_matrix=(
        np.eye(3) * 4 if matrix is None else np.asarray(matrix)).tolist())


class ContactProjectionTests(unittest.TestCase):
    def test_chain_preserves_centers_and_transverse_radii(self):
        cells = [body(str(i), (x, 0, 0)) for i, x in enumerate([0, 2, 4.7, 9])]
        outputs, corrections = separate_final_ellipsoids(cells)
        self.assertEqual(len(corrections), 2)
        self.assertEqual(outputs[-1], cells[-1])
        self.assertEqual(cells[0]['shape_matrix'][0][0], 4)
        for old, new in zip(cells, outputs):
            self.assertEqual(new['center_xyz'], old['center_xyz'])
            np.testing.assert_allclose(np.diag(new['shape_matrix'])[1:], [4, 4])
        for a, b in combinations(outputs, 2):
            self.assertNotEqual(ellipsoid_contact(a, b)['relation'], 'intersecting')

    def test_affine_change_of_voxel_units_and_order(self):
        cells = [body('a', [0, 0, 0], [[8, 1, 1], [1, 5, 0], [1, 0, 3]]),
                 body('b', [2, 1, 1], [[5, -1, 0], [-1, 9, 1], [0, 1, 7]])]
        frame, _ = separate_final_ellipsoids(cells)
        transform = np.diag([2., .5, 4.])
        transformed = [body(x['cell_id'], transform @ x['center_xyz'],
                            transform @ x['shape_matrix'] @ transform.T) for x in reversed(cells)]
        other, _ = separate_final_ellipsoids(transformed)
        for a, b in zip(frame, reversed(other)):
            np.testing.assert_allclose(transform @ a['shape_matrix'] @ transform.T,
                                       b['shape_matrix'], atol=1e-7)

    def test_coincident_centers_need_identity_resolution(self):
        with self.assertRaisesRegex(ValueError, 'Coincident final centers'):
            separate_final_ellipsoids([body('a', [1, 1, 1]), body('b', [1, 1, 1])])
