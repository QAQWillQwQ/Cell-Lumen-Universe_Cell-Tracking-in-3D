"""Numerical invariants for experimental discrete configuration selection."""
import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking.discrete_configurations import (
    normalize_costs, build_events, solve_graph, local_components, covers,
)

class TestDiscreteConfigurations(unittest.TestCase):

    def test_probability_mass(self):
        c = normalize_costs([2.0, -3.0, 7.0], 0.2)
        self.assertAlmostEqual(sum(np.exp(-np.asarray(c))), 0.2)

    def test_common_density_offset_cancels(self):
        np.testing.assert_allclose(normalize_costs([2.0, -3.0, 7.0], 0.2), normalize_costs(np.array([2.0, -3.0, 7.0]) + 3 * np.log(1000), 0.2), atol=1e-12)

    def test_full_coordinate_unit_change(self):
        parent = dict(cell_id='p1', center_xyz=[5.0, 5.0, 5.0], shape_matrix=np.diag([4.0, 5.0, 6.0]).tolist())
        variants = [dict(cell_id=f'v{i}', center_xyz=[float(x), 5.0, 5.0], shape_matrix=np.eye(3).tolist(), support_tokens=[i]) for i, x in enumerate([2, 5, 8])]
        frames = [dict(frame=1, cells=[parent])]
        current = dict(frame=2, parents=['p1'], children=['v0', 'v1', 'v2'], values=[[dict(positive_correlation=0.2, gain=1.0) for _ in variants]])
        a, _ = build_events([parent], variants, frames, [], np.diag([1.0, 1.0, 4.0]), current, {})
        b, _ = build_events([parent], variants, frames, [], np.diag([1000.0, 1000.0, 4000.0]), current, {})
        np.testing.assert_allclose([e['cost'] for e in a], [e['cost'] for e in b], atol=1e-10)

    def test_joint_count_choice(self):
        events = [dict(parent_index=0, variants=[0], kind='continuation', cost=0.0), dict(parent_index=0, variants=[1, 2], kind='division', cost=3.0)]
        regions = [dict(options=[dict(variants=[0], energy=5.0), dict(variants=[1, 2], energy=0.0)])]
        c, e, s = solve_graph(1, 3, regions, events)
        self.assertEqual(e[0]['kind'], 'division')
        self.assertAlmostEqual(s['objective'], 3.0)
        regions[0]['options'][0]['energy'] = 1.0
        c, e, s = solve_graph(1, 3, regions, events)
        self.assertEqual(e[0]['kind'], 'continuation')

    def test_shared_parent_not_used_twice(self):
        regions = [dict(options=[dict(variants=[0], energy=0.0)]), dict(options=[dict(variants=[1], energy=0.0)])]
        events = [dict(parent_index=0, variants=[0], cost=0.0), dict(parent_index=0, variants=[1], cost=0.0), dict(parent_index=0, variants=[0, 1], cost=2.0), dict(parent_index=None, variants=[0], cost=9.0), dict(parent_index=None, variants=[1], cost=9.0)]
        c, e, s = solve_graph(1, 2, regions, events)
        self.assertEqual(len(e), 1)
        self.assertEqual(e[0]['variants'], [0, 1])

    def test_exact_cover_keeps_one_and_two_body_options(self):
        variants = [dict(center_xyz=[0.0, 0.0, 0.0], shape_matrix=np.diag([25.0, 4.0, 4.0]).tolist(), support_tokens=[0, 1]), dict(center_xyz=[-3.0, 0.0, 0.0], shape_matrix=np.eye(3).tolist(), support_tokens=[0]), dict(center_xyz=[3.0, 0.0, 0.0], shape_matrix=np.eye(3).tolist(), support_tokens=[1])]
        groups = local_components(variants)
        self.assertEqual(groups, [[0, 1, 2]])
        self.assertEqual(set(covers(groups[0], variants)), {(0,), (1, 2)})

if __name__ == '__main__':
    unittest.main()
