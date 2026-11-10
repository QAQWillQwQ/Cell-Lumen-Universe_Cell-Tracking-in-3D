"""Conservation, graph safety, and coordinate invariance of endpoint review."""
from copy import deepcopy
import unittest
from unittest.mock import patch
import numpy as np

from hayes_tracking.endpoint_completion import (
    mixed_motion_posterior, mixed_motion_cost, propose_connections,
    reidentify, select_connections, validate_graph,
)
from hayes_tracking.temporal_evidence import motion_cost


def body(name, x=0):
    return dict(cell_id=name, center_xyz=[x, 0, 0], shape_matrix=np.diag([100, 50, 40]).tolist())


def edge(f, source, target, kind='continuation'):
    return dict(from_frame=f, from_cell_id=source, to_frame=f+1, to_cell_id=target, kind=kind)


class EndpointCompletionTests(unittest.TestCase):
    def test_initial_density_and_late_unusual_motion(self):
        frames=[dict(frame=1, cells=[body('a')])]
        model=mixed_motion_posterior(frames, [], np.eye(3))
        for delta in ([0, 0, 0], [70, -5, 30]):
            self.assertAlmostEqual(mixed_motion_cost(delta, model),
                                   motion_cost(delta, model['initial_component']), places=12)
        edges=[]
        for f in range(2, 30):
            frames.append(dict(frame=f, cells=[body('a', f*.1)]))
            edges.append(edge(f-1, 'a', 'a'))
        model=mixed_motion_posterior(frames, edges, np.eye(3))
        self.assertTrue(np.isfinite(mixed_motion_cost([1e6, 0, 0], model)))
        self.assertGreater(mixed_motion_cost([1e6, 0, 0], model), mixed_motion_cost([0, 0, 0], model))

    def test_coordinate_units_change_density_not_odds(self):
        frames=[dict(frame=f, cells=[body('a', f*.3)]) for f in range(1, 8)]
        edges=[edge(f, 'a', 'a') for f in range(1, 7)]
        S=np.diag([1, 2, 4]);factor=7.
        a=mixed_motion_posterior(frames, edges, S)
        b=mixed_motion_posterior(frames, edges, S*factor)
        for delta in ([3, -6, 12], [60, 20, -13]):
            self.assertAlmostEqual(mixed_motion_cost(np.array(delta)*factor, b)-mixed_motion_cost(delta, a),
                                   3*np.log(factor), places=10)

    def test_endpoint_assignment_competes_for_shared_child(self):
        self.assertEqual(select_connections([[-2, 10], [-5, 10]]), [(1, 0)])
        self.assertEqual(select_connections([[3, 1], [2, 0]]), [])
        self.assertEqual(set(select_connections([[-2, -6], [-5, -1]])), {(0, 1), (1, 0)})

    def test_assignment_rejects_nonfinite_evidence(self):
        with self.assertRaises(ValueError): select_connections([[np.nan]])

    def test_existing_links_not_reopened(self):
        data=dict(coordinate_system=dict(spacing_xyz=[1, 1, 4]), frames=[
            dict(frame=1, cells=[body('a')]), dict(frame=2, cells=[body('b'), body('c', 20)])],
            edges=[edge(1, 'a', 'b', 'division'), edge(1, 'a', 'c', 'division')])
        old=deepcopy(data)
        with patch('hayes_tracking.endpoint_completion.mixed_motion_posterior', side_effect=AssertionError('Should not score occupied endpoints')):
            added, audits=propose_connections(data, dict(coordinate_system=data['coordinate_system'], frames=[]), {})
        self.assertEqual((added, audits), ([], []));self.assertEqual(data, old)

    def test_continuation_evidence_uses_identity_not_cached_geometry_id(self):
        parent = dict(body('tracked_parent'), geometry_source_id='cached_parent')
        child = dict(body('tracked_child', 10), geometry_source_id='cached_child')
        data = dict(coordinate_system=dict(spacing_xyz=[1, 1, 4]),
                    frames=[dict(frame=1, cells=[parent]), dict(frame=2, cells=[child])], edges=[])
        manifest = dict(coordinate_system=data['coordinate_system'],
                        frames=[dict(frame=f, shape_zyx=[50, 100, 100]) for f in (1, 2)])
        affinities = {2: dict(parents=['cached_parent'], children=['cached_child'],
                             values=[[dict(positive_correlation=.8, gain=1.)]])}
        _, before = propose_connections(data, manifest, affinities)
        _, after = propose_connections(data, manifest, affinities, {2: {'tracked_parent': 3.}})
        a, b = before[0]['candidates'][0], after[0]['candidates'][0]
        self.assertEqual(a['continuation'], b['continuation'])
        self.assertAlmostEqual(b['absence_and_birth']-a['absence_and_birth'], np.log(4.), places=12)

    def test_reidentified_track_keeps_division_and_shapes(self):
        data=dict(frames=[dict(frame=1, cells=[body('old')]),dict(frame=2, cells=[body('new')]),
                          dict(frame=3, cells=[body('x'), body('y', 20)])],
                  edges=[edge(1, 'old', 'new'),edge(2, 'new', 'x', 'division'),edge(2, 'new', 'y', 'division')])
        data['frames'][1]['cells'][0]['label']='Abnormal Spheroid'
        old=deepcopy(data);reidentify(data)
        self.assertEqual(data['frames'][0]['cells'][0]['cell_id'], data['frames'][1]['cells'][0]['cell_id'])
        for f, of in zip(data['frames'], old['frames']):
            for c, oc in zip(f['cells'], of['cells']):
                for k in ('center_xyz', 'shape_matrix', 'label'): self.assertEqual(c.get(k), oc.get(k))
        parent=data['frames'][1]['cells'][0]['cell_id']
        self.assertTrue(all(c['parent_id']==parent for c in data['frames'][2]['cells']))
        self.assertEqual(len({c['cell_id'] for c in data['frames'][2]['cells']}), 2)

    def test_two_parents_are_rejected(self):
        data=dict(frames=[dict(frame=1,cells=[body('a'),body('b')]),dict(frame=2,cells=[body('c')])],
                  edges=[edge(1,'a','c'),edge(1,'b','c')])
        with self.assertRaises(ValueError):validate_graph(data)

    def test_missing_frame_is_rejected(self):
        with self.assertRaises(ValueError):validate_graph(dict(frames=[dict(frame=1,cells=[]),dict(frame=3,cells=[])],edges=[]))

    def test_three_daughters_are_rejected(self):
        data=dict(frames=[dict(frame=1,cells=[body('a')]),dict(frame=2,cells=[body(c) for c in ('b','c','d')])],
                  edges=[edge(1,'a',c,'division') for c in ('b','c','d')])
        with self.assertRaises(ValueError):validate_graph(data)


if __name__=='__main__':unittest.main()
