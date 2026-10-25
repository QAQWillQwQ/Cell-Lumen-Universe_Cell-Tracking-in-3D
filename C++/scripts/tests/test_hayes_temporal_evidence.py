"""Independent numerical checks for experimental temporal evidence."""
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy.stats import multivariate_t, t

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking import temporal_evidence as te


class TemporalEvidenceTests(unittest.TestCase):
    def test_full_3d_sampling_against_analytic_field(self):
        z, y, x = np.mgrid[:32, :32, :32]
        volume = x + 2 * y + 3 * z
        cell = dict(center_xyz=[16., 16., 16.], shape_matrix=np.diag([9., 16., 4.]))
        values, weights = te.texture_descriptor(volume, cell, [], [1., 1., 4.])
        axis = np.linspace(-1.5, 1.5, 21)
        qz, qy, qx = np.meshgrid(axis, axis, axis, indexing='ij')
        np.testing.assert_allclose(values, (96 + 3 * qx + 8 * qy + 6 * qz).ravel(), atol=1e-12)
        self.assertTrue(np.all(weights > 0))

    def test_brightness_and_background(self):
        rng = np.random.default_rng(710)
        x, w = rng.random(1000), rng.uniform(.1, 1, 1000)
        result = te.texture_affinity((x, w), (3 * x + 7, w))
        self.assertAlmostEqual(result['gain'], 3)
        self.assertAlmostEqual(result['normalized_residual'], 0)
        for target in [np.ones(1000), 5 - x]:
            self.assertEqual(te.texture_affinity((x, w), (target, w))['normalized_residual'], 1)
        with self.assertRaises(ValueError):
            te.texture_affinity((x, w * 0), (x, w))

    def test_feature_density_and_unit_invariance(self):
        rng = np.random.default_rng(155)
        A, B = rng.normal(size=(20, 2)), rng.normal(2, 3, size=(100, 2))
        pool = np.vstack([A, B])
        mu, var, x = pool.mean(0), pool.var(0), np.array([.8, .6])
        a, b = te.feature_posterior(A, mu, var), te.feature_posterior(B, mu, var)
        expected = t.logpdf(x, df=a['df'], loc=a['location'], scale=np.sqrt(a['scale2'])).sum()
        self.assertAlmostEqual(te.feature_log_density(x, a), expected)
        scale, shift = np.array([3., 8.]), np.array([-2., 4.])
        aa = te.feature_posterior(A * scale + shift, mu * scale + shift, var * scale ** 2)
        bb = te.feature_posterior(B * scale + shift, mu * scale + shift, var * scale ** 2)
        self.assertAlmostEqual(te.feature_log_density(x, a) - te.feature_log_density(x, b),
                               te.feature_log_density(x * scale + shift, aa)
                               - te.feature_log_density(x * scale + shift, bb))

    def test_no_history_has_no_appearance_preference(self):
        affinity = dict(positive_correlation=.7, gain=.8)
        model = te.calibrate_appearance([], [], {}, dict(values=[[affinity]]))
        self.assertEqual(te.appearance_cost(affinity, model), 0)

    def test_geometry_provenance_before_identity_assignment(self):
        self.assertEqual(te.geometry_id(dict(geometry_source_id='source')), 'source')
        self.assertEqual(te.geometry_id(dict(cell_id='tracked')), 'tracked')

    def test_motion_density_and_units(self):
        cell = dict(cell_id='c', center_xyz=[0., 0., 0.], shape_matrix=np.diag([9., 4., 1.]))
        frames = [dict(frame=1, cells=[cell])]
        S = np.diag([1., 1., 4.])
        model = te.motion_posterior(frames, [], S)
        x = np.array([2., -3., 4.])
        expected = -multivariate_t.logpdf(x, shape=model['scale'], df=model['df'])
        self.assertAlmostEqual(te.motion_cost(x, model), expected)
        scaled = dict(model, scale=(np.asarray(model['scale']) * 25).tolist())
        self.assertAlmostEqual(te.motion_cost(5 * x, scaled) - te.motion_cost(x, model), 3 * np.log(5))
        self.assertTrue(np.isfinite(te.motion_cost(x * 1e6, model)))

    def test_motion_updates_from_continuations_only(self):
        cell = dict(cell_id='c', center_xyz=[0., 0., 0.], shape_matrix=np.eye(3))
        frames = [dict(frame=1, cells=[cell]), dict(frame=2, cells=[dict(cell, center_xyz=[1., 2., 3.])])]
        edge = dict(from_frame=1, to_frame=2, from_cell_id='c', to_cell_id='c', kind='continuation')
        model = te.motion_posterior(frames, [edge], np.diag([1., 1., 4.]))
        self.assertEqual(model['count'], 1)
        np.testing.assert_allclose(model['location'], [.5, 1., 6.])
        self.assertEqual(te.motion_posterior(frames, [dict(edge, kind='division')], np.eye(3))['count'], 0)


if __name__ == '__main__':
    unittest.main()
