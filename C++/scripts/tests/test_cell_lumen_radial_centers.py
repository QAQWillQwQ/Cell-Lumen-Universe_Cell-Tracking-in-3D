"""A shifted bright body can move a native center; a dark TIFF supplies no such evidence."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cell_lumen_radial_center_detector import refine_centers
from hayes_tracking.ellipsoid_contact import body_intersection


class RadialCenterTests(unittest.TestCase):
    def test_off_center_ellipsoid_in_anisotropic_tiff(self):
        z, y, x = np.indices((22, 45, 50))
        radius = (x-25)**2/81 + (y-20)**2/49 + (z-10)**2/9
        image = 100 * np.exp(-radius**3)
        cell = dict(cell_id='a', center_xyz=[22., 21., 10.],
                    shape_matrix=np.diag([81., 49., 9.]).tolist())
        original = deepcopy(cell)
        result, receipt = refine_centers([cell], image, [1., 1., 3.], 1.5)
        self.assertEqual(cell, original)
        self.assertEqual([c['id'] for c in receipt['center_changes']], ['a'])
        np.testing.assert_allclose(result[0]['center_xyz'], [25., 20., 10.], atol=.3)
        self.assertEqual(result[0]['shape_matrix'], original['shape_matrix'])

    def test_dark_touching_neighbors_keep_both_centers(self):
        image = np.zeros((7, 16, 18))
        cells = [dict(cell_id=str(x), center_xyz=[x, 8., 3.],
                      shape_matrix=np.diag([9., 4., 1.]).tolist()) for x in (5., 8.)]
        result, receipt = refine_centers(cells, image, [1., 1., 4.], 1.5)
        self.assertEqual(receipt['center_changes'], [])
        self.assertEqual([c['center_xyz'] for c in result], [c['center_xyz'] for c in cells])
        self.assertFalse(body_intersection(*result))
        self.assertEqual(refine_centers([], image, [1., 1., 4.], 1.5)[0], [])
