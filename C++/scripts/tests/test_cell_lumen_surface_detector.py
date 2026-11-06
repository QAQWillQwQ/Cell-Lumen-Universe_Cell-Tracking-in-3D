"""Check anisotropic native shape fits and CSV calibration used by the hierarchy adapter."""
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cell_lumen_surface_detector import refine_shapes, write_shapes
from hayes_hierarchy_runtime import read_native_csv
from hayes_tracking.ellipsoid_contact import body_intersection


class CellLumenSurfaceTests(unittest.TestCase):
    def test_real_shape_change_without_moving_the_center(self):
        z, y, x = np.indices((41, 61, 61))
        signal = 4095 * np.exp(-((x-30)**2/100 + (y-30)**2/36 + (z-20)**2/25)**4)
        shape = np.diag([49., 49., 49.])
        cell = dict(cell_id='c', center_xyz=[30., 30., 20.], shape_matrix=shape.tolist())
        fitted, receipt = refine_shapes([cell], signal, [1., 1., 1.], 2.)
        self.assertEqual(receipt['surface_updates'], ['c'])
        self.assertEqual(fitted[0]['center_xyz'], cell['center_xyz'])
        a, b, c = np.diag(fitted[0]['shape_matrix'])
        self.assertGreater(a, b)
        self.assertGreater(b, c)
        np.testing.assert_array_equal(cell['shape_matrix'], shape)

    def test_dark_image_preserves_cells_but_still_resolves_solid_overlap(self):
        image = np.zeros((9, 20, 22))
        shape = np.diag([9., 9., 1.]).tolist()
        cells = [dict(cell_id=str(i), center_xyz=[8.+3*i, 10., 4.], shape_matrix=shape) for i in range(2)]
        result, receipt = refine_shapes(cells, image, [1., 1., 4.], 1.5)
        self.assertEqual(receipt['surface_updates'], [])
        self.assertEqual([r['center_xyz'] for r in result], [r['center_xyz'] for r in cells])
        self.assertFalse(body_intersection(*result))
        self.assertEqual(refine_shapes([], image, [1., 1., 4.], 1.5)[0], [])

    def test_native_csv_round_trip_uses_detector_z_calibration(self):
        log = '[CellLumen Dataset] effective_z_scaling=7.0'
        with TemporaryDirectory() as folder:
            original = Path(folder) / 'original.csv'
            target = Path(folder) / 'refined.csv'
            original.write_text('name,x,y,z,majorRadius,bRadius,minorRadius,theta_x,theta_y,theta_z,tag\n'
                                'cell,10,12,6,15,8,9,0.3,-0.8,1.1,keep\n')
            cells, zscale = read_native_csv(original, log, 3)
            shape = np.asarray(cells[0]['shape_matrix'])
            cells[0]['shape_matrix'] = (shape * 1.21).tolist()
            write_shapes(original, target, cells, zscale)
            actual, _ = read_native_csv(target, log, 3)
            np.testing.assert_allclose(actual[0]['shape_matrix'], cells[0]['shape_matrix'], atol=1e-9)
            self.assertEqual(actual[0]['center_xyz'], cells[0]['center_xyz'])
            with target.open() as stream:
                self.assertEqual(next(csv.DictReader(stream))['tag'], 'keep')


if __name__ == '__main__':
    unittest.main()
