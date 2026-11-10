"""Lineage preservation when removing unsupported track endpoints."""
from copy import deepcopy
import unittest

from hayes_tracking.body_rejection import trim_unsupported_endpoints
from hayes_tracking.endpoint_completion import validate_graph


def body(name, x=0):
    return dict(cell_id=name, center_xyz=[x, 0, 0],
                shape_matrix=[[4, 0, 0], [0, 3, 0], [0, 0, 2]],
                cellLabels=['Unreviewed'], classification_review={'provisional': True})


def edge(f, source, target, kind='continuation'):
    return dict(from_frame=f, from_cell_id=source, to_frame=f+1,
                to_cell_id=target, kind=kind)


def chain(n=5):
    return dict(frames=[dict(frame=f, cells=[body('a', f)]) for f in range(1, n+1)],
                edges=[edge(f, 'a', 'a') for f in range(1, n)], decisions=['stale log'])


class BodyRejectionTests(unittest.TestCase):
    def test_prefix_and_suffix_preserve_kept_geometry_and_links(self):
        original = chain(); before = deepcopy(original)
        result, audit = trim_unsupported_endpoints(original, {(1, 'a'), (2, 'a'), (5, 'a')})
        self.assertEqual(audit['removed'], [(1, 'a'), (2, 'a'), (5, 'a')])
        self.assertEqual([len(f['cells']) for f in result['frames']], [0, 0, 1, 1, 0])
        self.assertEqual(len(result['edges']), 1)
        self.assertEqual(original, before)
        self.assertNotIn('decisions', result)
        for f in result['frames']:
            for cell in f['cells']:
                source = original['frames'][f['frame']-1]['cells'][0]
                for key in ('center_xyz', 'shape_matrix', 'cellLabels', 'classification_review'):
                    self.assertEqual(cell[key], source[key])
                self.assertEqual(cell['presence_source_id'], 'a')
        validate_graph(result)

    def test_internal_gap_is_kept_for_review(self):
        result, audit = trim_unsupported_endpoints(chain(), {(2, 'a'), (3, 'a')})
        self.assertEqual(audit['removed'], [])
        self.assertEqual(audit['retained_for_review'], [(2, 'a'), (3, 'a')])
        self.assertEqual(audit['components'][0]['reason'], 'internal_gap_retained')
        self.assertEqual(len(result['edges']), 4)

    def test_division_boundary_is_not_silently_deleted(self):
        data = dict(frames=[dict(frame=1, cells=[body('a')]),
                           dict(frame=2, cells=[body('b'), body('c')])],
                    edges=[edge(1, 'a', 'b', 'division'), edge(1, 'a', 'c', 'division')])
        for proposed in ({(1, 'a')}, {(2, 'b')}, {(1, 'a'), (2, 'b'), (2, 'c')}):
            result, audit = trim_unsupported_endpoints(data, proposed)
            self.assertEqual(audit['removed'], [])
            self.assertEqual(len(result['edges']), 2)
            parent = result['frames'][0]['cells'][0]['cell_id']
            self.assertTrue(all(c['parent_id'] == parent for c in result['frames'][1]['cells']))

    def test_prefix_before_division_keeps_descendant_parent_ids(self):
        data = dict(frames=[dict(frame=1, cells=[body('a')]), dict(frame=2, cells=[body('a')]),
                           dict(frame=3, cells=[body('b'), body('c')])],
                    edges=[edge(1, 'a', 'a'), edge(2, 'a', 'b', 'division'),
                           edge(2, 'a', 'c', 'division')])
        result, audit = trim_unsupported_endpoints(data, {(1, 'a')})
        self.assertEqual(audit['removed'], [(1, 'a')])
        self.assertEqual(len(result['edges']), 2)
        parent = result['frames'][1]['cells'][0]
        self.assertIsNone(parent['parent_id'])
        self.assertTrue(all(c['parent_id'] == parent['cell_id'] for c in result['frames'][2]['cells']))

    def test_entire_isolated_chain_can_be_removed(self):
        result, audit = trim_unsupported_endpoints(chain(3), {(f, 'a') for f in range(1, 4)})
        self.assertEqual(len(audit['removed']), 3)
        self.assertTrue(all(not f['cells'] for f in result['frames']))
        self.assertEqual(result['edges'], [])
        validate_graph(result)

    def test_unknown_observation_and_conflicting_graph_fail(self):
        with self.assertRaises(ValueError):
            trim_unsupported_endpoints(chain(), {(9, 'a')})
        bad = chain(); bad['edges'].append(edge(1, 'a', 'a'))
        with self.assertRaises(ValueError):
            trim_unsupported_endpoints(bad, set())


if __name__ == '__main__':
    unittest.main()
