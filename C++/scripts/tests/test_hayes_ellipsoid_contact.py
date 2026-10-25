"""Geometry checks independent of any Pavac frame or GT labels."""
import unittest
import numpy as np
from scipy.optimize import minimize_scalar
from hayes_tracking.assignment import body_conflict
from hayes_tracking.ellipsoid_contact import ellipsoid_contact, body_intersection


def body(center, tensor):
    return dict(center_xyz=np.asarray(center).tolist(), shape_matrix=np.asarray(tensor).tolist())


class EllipsoidContactTests(unittest.TestCase):
    def test_spheres_have_analytic_contact_value_and_tangency(self):
        for ra, rb in [(1., 1.), (2., .5), (.2, 3.)]:
            for factor in [.2, .8, 1., 1.2, 3.]:
                a = body([0., 0., 0.], np.eye(3) * ra ** 2)
                b = body([(ra + rb) * factor, 0., 0.], np.eye(3) * rb ** 2)
                result = ellipsoid_contact(a, b)
                truth = factor ** 2
                self.assertLessEqual(result['lower_bound'], truth)
                self.assertGreaterEqual(result['upper_bound'], truth)
                self.assertAlmostEqual(result['contact_value'], truth, places=8)
                expected = ('intersecting' if factor < 1 else 'separated' if factor > 1
                            else 'contact_within_numerical_tolerance')
                self.assertEqual(result['relation'], expected)
                self.assertEqual(body_intersection(a, b), factor < 1)

    def test_rotated_rods_intersect_with_centers_outside_each_other(self):
        a = body([0., 0., 0.], np.diag([9., .25, .25]))
        b = body([1., 1., 0.], np.diag([.25, 9., .25]))
        self.assertFalse(body_conflict(a, b), 'The old center rule intentionally remains unchanged')
        self.assertTrue(body_intersection(a, b))
        self.assertLess(ellipsoid_contact(a, b)['projection_gap'], 0.)

    def test_affine_invariance_and_pair_symmetry(self):
        rng = np.random.default_rng(801)
        for _ in range(20):
            mats = [rng.normal(size=(3, 3)) for _ in range(3)]
            A, B = [m @ m.T + np.eye(3) * .3 for m in mats[:2]]
            transform = mats[2] + np.eye(3) * 3.
            ca, cb, offset = rng.normal(size=(3, 3))
            a, b = body(ca, A), body(cb, B)
            original = ellipsoid_contact(a, b)
            transformed = ellipsoid_contact(
                body(transform @ ca + offset, transform @ A @ transform.T),
                body(transform @ cb + offset, transform @ B @ transform.T))
            reverse = ellipsoid_contact(b, a)
            self.assertAlmostEqual(original['contact_value'], transformed['contact_value'], places=8)
            self.assertAlmostEqual(original['contact_value'], reverse['contact_value'], places=8)
            self.assertEqual(original['relation'], transformed['relation'])

    def test_bounds_contain_independent_scalar_optimizer(self):
        rng = np.random.default_rng(802)
        for _ in range(30):
            m, n = rng.normal(size=(2, 3, 3))
            A, B = m @ m.T + np.eye(3), n @ n.T + np.eye(3)
            delta = rng.normal(size=3) * 3.
            fun = lambda t: -t * (1. - t) * float(delta @ np.linalg.solve((1. - t) * A + t * B, delta))
            independent = minimize_scalar(fun, method='bounded', bounds=(0., 1.), options={'xatol': 1e-13})
            result = ellipsoid_contact(body([0., 0., 0.], A), body(delta, B))
            self.assertLessEqual(result['lower_bound'], -independent.fun)
            self.assertGreaterEqual(result['upper_bound'], -independent.fun)

    def test_plane_witness_separates_full_bodies(self):
        a = body([1., 2., 3.], [[4., 1., .2], [1., 2., .1], [.2, .1, .5]])
        b = body([9., 7., 5.], [[2., -.5, .1], [-.5, 1., .2], [.1, .2, 1.]])
        result = ellipsoid_contact(a, b)
        self.assertEqual(result['relation'], 'separated')
        self.assertGreater(result['projection_gap'], 0.)
        normal = np.asarray(result['normal_xyz'])
        for candidate, sign, support in [(a, 1., result['left_support']), (b, -1., result['right_support'])]:
            Q = np.asarray(candidate['shape_matrix'])
            extreme = np.asarray(candidate['center_xyz']) + sign * Q @ normal / np.sqrt(normal @ Q @ normal)
            self.assertAlmostEqual(float(normal @ extreme), support)
        self.assertLess(result['left_support'], result['plane_offset'])
        self.assertGreater(result['right_support'], result['plane_offset'])

    def test_coincident_nested_and_invalid_geometries(self):
        a = body([0., 0., 0.], np.eye(3))
        b = body([0., 0., 0.], np.eye(3) * 4.)
        self.assertTrue(body_intersection(a, b))
        self.assertIsNone(ellipsoid_contact(a, b)['normal_xyz'])
        for tensor in [np.zeros((3, 3)), np.diag([1., 1., -1.]),
                       [[1., .5, 0.], [0., 1., 0.], [0., 0., 1.]], np.eye(3) * np.nan]:
            with self.assertRaises(ValueError):
                ellipsoid_contact(a, body([1., 0., 0.], tensor))
        with self.assertRaises(ValueError):
            ellipsoid_contact(a, b, rtol=0.)

    def test_insufficient_numerical_budget_does_not_silently_pass(self):
        with self.assertRaises(RuntimeError):
            ellipsoid_contact(body([0., 0., 0.], np.eye(3)),
                              body([3., 1., 0.], np.eye(3) * 4.), max_iterations=1)


if __name__ == '__main__':
    unittest.main()
