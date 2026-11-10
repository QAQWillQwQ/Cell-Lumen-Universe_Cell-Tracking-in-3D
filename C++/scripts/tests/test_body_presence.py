"""Numerical checks for the experimental body evidence diagnostic."""
from copy import deepcopy
import unittest

import numpy as np
from scipy.optimize import lsq_linear

from hayes_tracking.body_presence import body_columns, fit_components, score_body_presence


class BodyPresenceTests(unittest.TestCase):
    def setUp(self):
        self.cell = dict(cell_id='target', center_xyz=[15, 15, 8],
                         shape_matrix=np.diag([36, 36, 9]).tolist())

    def test_constrained_fit_matches_direct_solver(self):
        rng = np.random.default_rng(19)
        b = np.column_stack((np.ones(700), rng.normal(size=(700, 3))))
        x, y = rng.uniform(size=(700, 5)), rng.normal(size=700)
        a, c = fit_components(b, x, y)
        ref = lsq_linear(np.column_stack((b, x)), y,
                         bounds=(np.r_[np.full(4, -np.inf), np.zeros(5)],
                                 np.full(9, np.inf)), tol=1e-12)
        np.testing.assert_allclose(np.sum((b@a+x@c-y)**2), 2*ref.cost, rtol=1e-11)

    def test_degenerate_background_rank(self):
        rng = np.random.default_rng(8)
        b = np.column_stack((np.ones(60), np.zeros((60, 3))))
        x = rng.uniform(size=(60, 2))
        y = 3+x@np.array([4., 0.])
        a, c = fit_components(b, x, y)
        np.testing.assert_allclose(b@a+x@c, y, atol=1e-12)

    def test_brightness_units_and_offset(self):
        rng = np.random.default_rng(11)
        z, y, x = np.indices((17, 31, 31))
        xyz = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
        im = (100+body_columns(xyz, self.cell)@np.array([12., 17.])
              + rng.normal(size=len(xyz))).reshape(z.shape)
        a = score_body_presence(im, self.cell, [], [1, 1, 2], 1.6)
        b = score_body_presence(im*7+93, self.cell, [], [1, 1, 2], 1.6)
        self.assertGreater(a['cv_gain'], 0)
        self.assertAlmostEqual(a['normalized_gain'], b['normalized_gain'], places=12)
        self.assertAlmostEqual(a['cv_gain']*49, b['cv_gain'], places=8)

    def test_no_positive_weights_for_exact_background(self):
        z, y, x = np.indices((12, 20, 20))
        b = np.column_stack((np.ones(x.size), x.ravel(), y.ravel(), z.ravel()))
        positive = np.exp(-((x.ravel()-10)**2+(y.ravel()-10)**2
                            +(z.ravel()-6)**2)/20)[:, None]
        _, c = fit_components(b, positive, b@np.array([12., 2., 3., 4.]))
        self.assertLess(c[0], 1e-10)

    def test_neighbor_signal_is_available_to_both_models(self):
        neighbor = dict(cell_id='neighbor', center_xyz=[21, 15, 8],
                        shape_matrix=np.diag([64, 64, 9]).tolist())
        z, y, x = np.indices((17, 31, 31))
        xyz = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
        im = (10+body_columns(xyz, neighbor)@np.array([15., 10.])).reshape(z.shape)
        target = deepcopy(self.cell)
        a = score_body_presence(im, target, [neighbor], [1, 1, 2], 1.6)
        self.assertEqual(a['neighbors'], ['neighbor'])
        self.assertLess(a['null_mse'], 1e-20)
        self.assertLess(a['body_mse'], 1e-20)
        self.assertEqual(target, self.cell)
        b = score_body_presence(im, target, [neighbor], [1000, 1000, 2000], 1.6)
        self.assertEqual(a, b)

    def test_unscored_regions_are_not_absence_claims(self):
        outside = dict(self.cell, center_xyz=[100, 100, 100])
        a = score_body_presence(np.zeros((17, 31, 31)), outside, [], [1, 1, 2], 1.6)
        self.assertEqual(a, dict(status='outside_image'))
        b = score_body_presence(np.zeros((17, 31, 31)), self.cell, [], [1, 1, 2], 1.6)
        self.assertEqual(b['status'], 'flat_image')
        self.assertEqual(b['cv_gain'], 0.)

    def test_invalid_geometry_and_nonfinite_pixels_fail(self):
        bad = dict(self.cell, shape_matrix=np.diag([36, 36, -1]).tolist())
        with self.assertRaises(ValueError):
            score_body_presence(np.zeros((17, 31, 31)), bad, [], [1, 1, 2], 1.6)
        with self.assertRaises(ValueError):
            score_body_presence(np.full((17, 31, 31), np.nan), self.cell, [], [1, 1, 2], 1.6)
        with self.assertRaises(ValueError):
            score_body_presence(np.zeros((17, 31, 31)), self.cell, [], [1, 0, 2], 1.6)

    def test_target_cannot_leak_into_null_model(self):
        with self.assertRaises(ValueError):
            score_body_presence(np.zeros((17, 31, 31)), self.cell,
                                [deepcopy(self.cell)], [1, 1, 2], 1.6)

    def test_curved_background_does_not_require_a_cell(self):
        z, y, x = np.indices((17, 31, 31))
        image = 100 + .1*x*x + .3*y*z - .2*x*z + .15*z*z
        result = score_body_presence(image, self.cell, [], [1, 1, 2], 1.6,
                                     background_model='quadratic')
        self.assertLess(result['null_mse'], 1e-20)
        self.assertLess(result['body_mse'], 1e-20)
        for fold in result['fitted'][1]:
            self.assertLess(max(fold['body_weights']), 1e-10)

    def test_cell_on_curved_background_and_brightness_units(self):
        z, y, x = np.indices((17, 31, 31))
        xyz = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
        image = (100 + .01*x*x + .03*y*z - .02*x*z
                 + (body_columns(xyz, self.cell)@np.array([12., 17.])).reshape(x.shape))
        a = score_body_presence(image, self.cell, [], [1, 1, 2], 1.6,
                                background_model='quadratic')
        b = score_body_presence(image*7 + 93, self.cell, [], [1, 1, 2], 1.6,
                                background_model='quadratic')
        self.assertGreater(a['cv_gain'], 0)
        self.assertLess(a['body_mse'], 1e-20)
        self.assertAlmostEqual(a['normalized_gain'], b['normalized_gain'], places=12)
        self.assertAlmostEqual(a['cv_gain']*49, b['cv_gain'], places=8)

    def test_unknown_background_is_not_silently_accepted(self):
        with self.assertRaises(ValueError):
            score_body_presence(np.zeros((17, 31, 31)), self.cell, [], [1, 1, 2], 1.6,
                                background_model='unsupported')


if __name__ == '__main__':
    unittest.main()
