"""Synthetic mechanism tests; no recorded frame or human GT input."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from scipy.spatial.transform import Rotation
from hayes_tracking.contact_refinement import (
    support_constraints, margins, jacobian, fit_train, score_radius_fit,
)
from hayes_tracking.ellipsoid_contact import ellipsoid_contact


def body(center, radius=2.):
    return dict(center_xyz=list(center), shape_matrix=(np.eye(3) * radius ** 2).tolist())


def fixture(centers, radius, truth, side=13):
    xyz = np.indices((side, side, side)).reshape(3, -1).T.astype(float) - (side - 1) / 2
    rho = np.sum((xyz[:, None, :] - np.asarray(centers)[None, :, :]) ** 2, axis=2) / radius ** 2
    def build(q, mask):
        return np.exp(-.5 * rho[mask] * np.exp(-2. * np.asarray(q)[None, :]))
    all_rows = np.ones(len(xyz), dtype=bool)
    y = build(np.asarray(truth), all_rows) @ np.linspace(1.2, 1.7, len(centers)) + .2
    y += .003 * np.random.default_rng(12).normal(size=len(y))
    blocks = np.floor(xyz / 2).astype(int)
    train = blocks.sum(1) % 2 == 0
    bodies = [body(c, radius) for c in centers]
    return build, np.empty((len(y), 0)), y, xyz, blocks, train, bodies


class ContactRefinementTests(unittest.TestCase):
    def test_radius_recovery_without_contact(self):
        build, N, y, xyz, blocks, train, bodies = fixture([[0., 0., 0.]], 2., [.2])
        fit = fit_train(build, N, y, train, blocks, bodies)
        self.assertTrue(fit['converged'])
        self.assertAlmostEqual(fit['log_radius'][0], .2, delta=.02)
        self.assertLess(fit['train_objective'], fit['initial_objective'])

    def test_heldout_target_changes_cannot_change_training_fit(self):
        build, N, y, xyz, blocks, train, bodies = fixture([[0., 0., 0.]], 2., [.15])
        first = fit_train(build, N, y, train, blocks, bodies)
        changed = y.copy()
        changed[~train] += 1000.
        second = fit_train(build, N, changed, train, blocks, bodies)
        self.assertEqual(first, second)

    def test_support_jacobian_and_all_pair_constraints(self):
        bodies = [body([0., 0., 0.]), body([3., 0., 0.]), body([6., 0., 0.])]
        rows = support_constraints(bodies, [body([0., 4., 0.], 1.5)])
        self.assertEqual(len(rows), 6)  # 3 local pairs + 3 against the fixed body.
        q = np.asarray([-.2, -.3, -.1])
        finite = np.column_stack([(margins(q + np.eye(3)[i] * 1e-6, rows)
                                   - margins(q - np.eye(3)[i] * 1e-6, rows)) / 2e-6
                                  for i in range(3)])
        np.testing.assert_allclose(jacobian(q, rows), finite, atol=1e-9)
        touching = support_constraints(bodies[:2])
        np.testing.assert_allclose(margins(np.log([.75, .75]), touching), 0., atol=1e-10)

    def test_two_overlapping_proposals_fit_two_nonoverlapping_bodies(self):
        truth = np.log([1.7 / 2.4, 1.6 / 2.4])
        build, N, y, xyz, blocks, train, bodies = fixture([[-2., 0., 0.], [2., 0., 0.]], 2.4, truth)
        self.assertEqual(ellipsoid_contact(*bodies)['relation'], 'intersecting')
        fit = fit_train(build, N, y, train, blocks, bodies)
        self.assertTrue(fit['converged'])
        np.testing.assert_allclose(fit['log_radius'], truth, atol=.02)
        fitted = [dict(c, shape_matrix=(np.asarray(c['shape_matrix']) * np.exp(2. * q)).tolist())
                  for c, q in zip(bodies, fit['log_radius'])]
        self.assertEqual(ellipsoid_contact(*fitted)['relation'], 'separated')
        self.assertGreater(fit['minimum_support_margin'], 0.)

    def test_contact_constraint_remains_active_when_image_prefers_overlap(self):
        build, N, y, xyz, blocks, train, bodies = fixture(
            [[-2., 0., 0.], [2., 0., 0.]], 2.4, np.log([2.7 / 2.4, 2.6 / 2.4]))
        fit = fit_train(build, N, y, train, blocks, bodies)
        self.assertTrue(fit['converged'])
        self.assertAlmostEqual(fit['minimum_support_margin'], 0., delta=1e-7)
        fitted = [dict(c, shape_matrix=(np.asarray(c['shape_matrix']) * np.exp(2. * q)).tolist())
                  for c, q in zip(bodies, fit['log_radius'])]
        self.assertNotEqual(ellipsoid_contact(*fitted)['relation'], 'intersecting')

    def test_only_numerical_support_error_is_corrected_before_scoring(self):
        build, N, y, xyz, blocks, train, bodies = fixture(
            [[-2., 0., 0.], [2., 0., 0.]], 2.4, [-.2, -.2])
        for violation, accepted in ((5e-9, True), (1e-4, False)):
            q = np.full(2, np.log((2. / 2.4) * (1. + violation)))
            result = SimpleNamespace(x=q, success=True, message='synthetic optimizer exit', nit=1, nfev=1)
            with patch('hayes_tracking.contact_refinement.minimize', return_value=result):
                fitted = fit_train(build, N, y, train, blocks, bodies)
            self.assertEqual(fitted['converged'], accepted)
            if accepted:
                self.assertGreaterEqual(fitted['minimum_support_margin'], 0.)
                self.assertLess(fitted['numerical_log_radius_correction'], 0.)
                corrected = [dict(c, shape_matrix=(np.asarray(c['shape_matrix']) * np.exp(2.*r)).tolist())
                             for c, r in zip(bodies, fitted['log_radius'])]
                self.assertNotEqual(ellipsoid_contact(*corrected)['relation'], 'intersecting')
            else:
                self.assertEqual(fitted['numerical_log_radius_correction'], 0.)

    def test_geometry_rotation_and_units_keep_constraints_and_fit(self):
        build, N, y, xyz, blocks, train, bodies = fixture([[-2., 0., 0.], [2., 0., 0.]], 2.4, [-.3, -.4])
        transform = Rotation.from_rotvec([.3, -.2, .7]).as_matrix() * 1000.
        moved = [dict(center_xyz=(transform @ c['center_xyz'] + [2., 3., 4.]).tolist(),
                      shape_matrix=(transform @ c['shape_matrix'] @ transform.T).tolist()) for c in bodies]
        q = np.asarray([-.3, -.4])
        np.testing.assert_allclose(margins(q, support_constraints(bodies)),
                                   margins(q, support_constraints(moved)), atol=1e-12)
        first = fit_train(build, N, y, train, blocks, bodies)
        second = fit_train(build, N, y, train, blocks, moved)
        self.assertTrue(first['converged'] and second['converged'])
        np.testing.assert_allclose(first['log_radius'], second['log_radius'], atol=1e-5)

    def test_validation_score_and_physical_unit_change(self):
        build, N, y, xyz, blocks, train, bodies = fixture([[0., 0., 0.]], 2., [.15])
        first = score_radius_fit(build, N, y, xyz, np.ones(3), bodies)
        second = score_radius_fit(build, N, y, xyz, np.ones(3) * 7., bodies)
        self.assertTrue(first['converged'])
        self.assertTrue(np.isfinite(first['objective']))
        self.assertEqual(first, second)

    def test_impossible_fixed_body_and_empty_validation_fold_rejected(self):
        with self.assertRaises(ValueError):
            support_constraints([body([0., 0., 0.])], [body([.5, 0., 0.])])
        with self.assertRaises(ValueError):
            support_constraints([body([0., 0., 0.]), body([0., 0., 0.])])
        build, N, y, xyz, blocks, train, bodies = fixture([[0., 0., 0.]], 2., [.15])
        with self.assertRaises(ValueError):
            score_radius_fit(build, N, y, np.zeros_like(xyz), np.ones(3), bodies)


if __name__ == '__main__':
    unittest.main()
