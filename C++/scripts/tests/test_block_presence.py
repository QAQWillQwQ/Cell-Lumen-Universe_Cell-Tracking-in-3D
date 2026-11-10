"""Evidence behavior on controlled raw images, independent of GT or frame IDs."""
from copy import deepcopy
import unittest
import numpy as np

from hayes_tracking.body_presence import body_columns
from hayes_tracking.block_presence import score_block_presence as score


class BlockPresenceTests(unittest.TestCase):
    def setUp(self):
        self.cell = dict(cell_id='body', center_xyz=[15, 15, 8],
                         shape_matrix=np.diag([36., 36., 9.]).tolist())
        z, y, x = np.indices((17, 31, 31))
        self.xyz = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
        self.background = 100 + .1*x*x + .3*y*z - .2*x*z + .15*z*z

    def body(self, cell):
        return (body_columns(self.xyz, cell)@np.array([12., 17.])).reshape(self.background.shape)

    def test_curved_illumination_does_not_require_target(self):
        result = score(self.background, self.cell, [], [1, 1, 2], 1.6)
        self.assertEqual(result['status'], 'scored')
        self.assertLess(result['conditional_log_evidence'], 0)
        self.assertLess(result['null_rss'], 1e-18)

    def test_cell_on_curved_illumination_survives_brightness_units(self):
        image = self.background + self.body(self.cell)
        before = deepcopy(self.cell)
        a = score(image, self.cell, [], [1, 1, 2], 1.6)
        b = score(image*7+93, self.cell, [], [1, 1, 2], 1.6)
        self.assertGreater(a['conditional_log_evidence'], 0)
        self.assertAlmostEqual(a['conditional_log_evidence'], b['conditional_log_evidence'], places=8)
        self.assertEqual(before, self.cell)

    def test_neighbor_alone_does_not_justify_additional_target(self):
        neighbor = dict(cell_id='neighbor', center_xyz=[21, 15, 8],
                        shape_matrix=np.diag([64., 64., 9.]).tolist())
        image = self.background+self.body(neighbor)
        a = score(image, self.cell, [neighbor], [1, 1, 2], 1.6)
        self.assertEqual(a['neighbors'], ['neighbor'])
        self.assertLess(a['conditional_log_evidence'], 0)
        b = score(image, self.cell, [neighbor], [1000, 1000, 2000], 1.6)
        self.assertEqual(a, b)

    def test_no_absence_claim_outside_image_or_with_insufficient_blocks(self):
        outside = dict(self.cell, center_xyz=[100, 100, 100])
        self.assertEqual(score(self.background, outside, [], [1, 1, 2], 1.6),
                         dict(status='outside_image'))
        tiny = dict(self.cell, center_xyz=[1, 1, 1])
        a = score(np.arange(8).reshape(2, 2, 2), tiny, [], [1, 1, 2], 1.6)
        self.assertEqual(a, dict(status='insufficient_blocks'))
        a = score(np.zeros_like(self.background), self.cell, [], [1, 1, 2], 1.6)
        self.assertEqual(a['status'], 'flat_image')

    def test_invalid_image_spacing_and_shape_rejected(self):
        for image, spacing, extent in [(np.zeros((2, 2)), [1, 1, 2], 1.6),
                (np.zeros((0, 2, 2)), [1, 1, 2], 1.6),
                (self.background, [1, 0, 2], 1.6),
                (self.background, [1, 1, np.nan], 1.6),
                (self.background, [1, 1, 2], 0)]:
            with self.subTest(spacing=spacing, extent=extent), self.assertRaises(ValueError):
                score(image, self.cell, [], spacing, extent)
        bad = dict(self.cell, shape_matrix=np.diag([36, 36, -1]).tolist())
        with self.assertRaises(ValueError):score(self.background, bad, [], [1, 1, 2], 1.6)
        with self.assertRaises(ValueError):
            score(np.full_like(self.background, np.nan), self.cell, [], [1, 1, 2], 1.6)

    def test_target_cannot_already_exist_in_background_model(self):
        with self.assertRaises(ValueError):
            score(self.background, self.cell, [deepcopy(self.cell)], [1, 1, 2], 1.6)


if __name__ == '__main__':
    unittest.main()
