"""Independent checks for region proposals and globally compatible assignment.

No raw dataset, annotations, experiment folder or mutable research import is
needed. Run with: python -m unittest discover -s scripts/tests -p test_hayes_tracking.py
"""
from collections import Counter
import itertools
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np
from scipy import ndimage
from skimage.morphology import local_maxima
from skimage.segmentation import watershed

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking.assignment import containment, solve_assignment, solve_options
from hayes_tracking.proposals import extra_seeds
from hayes_tracking.regions import regions


def body(x, radius=1.):
    return dict(center_xyz=[x, 0., 0.], shape_matrix=np.eye(3) * radius ** 2)


def option(name, parent, sources, bodies, cost):
    return dict(hypothesis_id=name, parent_index=parent, source_indices=sources,
                cells=bodies, kind='division' if len(bodies) == 2 else 'continuation',
                terms=dict(total=cost))


def exhaustive(parents, candidates, options):
    """Independent enumeration using inverse tensors, not production conflict code."""
    solutions = []
    for mask in itertools.product((False, True), repeat=len(options)):
        chosen = [o for o, keep in zip(options, mask) if keep]
        if Counter(o['parent_index'] for o in chosen if o['parent_index'] is not None) != Counter(range(parents)):
            continue
        if Counter(i for o in chosen for i in o['source_indices']) != Counter(range(candidates)):
            continue
        bodies = [b for o in chosen for b in o['cells']]
        compatible = True
        for left, right in itertools.combinations(bodies, 2):
            delta = np.asarray(left['center_xyz']) - right['center_xyz']
            if any(delta @ np.linalg.inv(b['shape_matrix']) @ delta <= 1. for b in (left, right)):
                compatible = False
        if compatible:
            solutions.append((sum(o['terms']['total'] for o in chosen),
                              sorted(o['hypothesis_id'] for o in chosen)))
    return min(solutions) if solutions else None


class AssignmentTest(unittest.TestCase):
    def test_matches_exhaustive_optima(self):
        cases = [
            ('surfaces_overlap_but_centers_outside', 2, 2, [
                option('a', 0, [0], [body(0)], 1), option('b', 1, [1], [body(1.5)], 1)]),
            ('nested_center_reassigned', 2, 2, [
                option('a', 0, [0], [body(0)], 1), option('bad', 1, [1], [body(.5)], .1),
                option('safe', 1, [1], [body(2)], 2)]),
            ('internal_pair_excluded', 1, 2, [
                option('pair', 0, [0, 1], [body(0), body(.5)], .1),
                option('merged', 0, [0, 1], [body(0)], 3)]),
            ('infeasible', 2, 2, [
                option('a', 0, [0], [body(0)], 1), option('b', 1, [1], [body(.5)], 1)]),
            ('center_on_boundary_excluded', 2, 2, [
                option('a', 0, [0], [body(0)], 1), option('b', 1, [1], [body(1)], 1)]),
            ('source_ownership_not_double_used', 2, 2, [
                option('a', 0, [0], [body(0)], .1), option('b', 1, [0], [body(4)], .1),
                option('c', 1, [1], [body(4)], 2), option('d', 0, [1], [body(0)], 4)]),
        ]
        for name, parents, candidates, alternatives in cases:
            with self.subTest(name=name):
                expected = exhaustive(parents, candidates, alternatives)
                if expected is None:
                    with self.assertRaises(RuntimeError):
                        solve_options([{}] * parents, [{}] * candidates, alternatives, seconds=10.)
                else:
                    chosen, report = solve_options([{}] * parents, [{}] * candidates, alternatives, seconds=10.)
                    self.assertAlmostEqual(report['objective'], expected[0], places=12)
                    self.assertEqual(sorted(o['hypothesis_id'] for o in chosen), expected[1])

    def test_empty_and_invalid_inputs(self):
        self.assertEqual(solve_options([], [], [])[0], [])
        with self.assertRaises(ValueError):
            solve_options([{}], [], [])
        with self.assertRaises(ValueError):
            solve_options([{}], [], [option('a', 0, [], [], float('nan'))])
        with self.assertRaises(RuntimeError):
            solve_options([{}], [], [option('a', 0, [], [], 0)], seconds=0.)

    def test_implicit_birth_and_disappearance_keep_every_source(self):
        parents = [dict(cell_id='parent')]
        candidate = dict(body(4), cell_id='candidate')
        chosen, report = solve_assignment(parents, [candidate], [], 2., 3.)
        self.assertEqual({o['kind'] for o in chosen}, {'birth', 'disappearance'})
        self.assertEqual(report['objective'], 5.)
        self.assertTrue(report['every_parent_once'] and report['every_candidate_once'])

    def test_rotated_tensor_containment(self):
        theta = .7
        rotation = np.array([[np.cos(theta), -np.sin(theta), 0],
                             [np.sin(theta), np.cos(theta), 0], [0, 0, 1]])
        tensor = rotation @ np.diag([16., 1., .25]) @ rotation.T
        left = dict(center_xyz=[0., 0., 0.], shape_matrix=tensor)
        right = dict(center_xyz=rotation @ np.array([3., 0., 0.]), shape_matrix=np.eye(3))
        self.assertAlmostEqual(containment(left, right)[0], 9 / 16)
        self.assertAlmostEqual(containment(left, right)[1], 9.)


class RegionTest(unittest.TestCase):
    def test_single_double_constant(self):
        z, y, x = np.indices((25, 35, 45))
        one = np.exp(-((x-22)**2 + (y-17)**2 + (z-12)**2) / 18)
        two = np.exp(-((x-12)**2 + (y-17)**2 + (z-12)**2) / 18) + np.exp(-((x-32)**2 + (y-17)**2 + (z-12)**2) / 18)
        a, _ = regions(one, 1., np.ones(3))
        b, labels = regions(two, 1., np.ones(3))
        c, empty = regions(np.ones_like(one), 1., np.ones(3))
        self.assertEqual([n['peak_local_xyz'] for n in a['regions']], [[22, 17, 12]])
        self.assertEqual([n['peak_local_xyz'] for n in b['regions']], [[12, 17, 12], [32, 17, 12]])
        self.assertEqual(len(b['edges']), 1)
        self.assertGreater(b['edges'][0]['normalized_saddle_drop'], .8)
        self.assertEqual(b['edges'][0]['interface_area'], 25 * 35)
        self.assertTrue(np.all(labels > 0))
        self.assertEqual(c['regions'], [])
        self.assertFalse(np.any(empty))

    def test_full_curved_interface_matches_independent_face_enumeration(self):
        z, y, x = np.indices((7, 11, 15))
        raw = (np.exp(-((x-3)**2 + (y-3)**2 + (z-2)**2) / 9)
               + .7 * np.exp(-((x-11)**2 + (y-8)**2 + (z-4)**2) / 6))
        spacing = np.array([.5, .75, 2.])
        graph, actual_labels = regions(raw, .4, spacing)
        smooth = ndimage.gaussian_filter(raw.astype(np.float32), .4 / spacing[::-1])
        markers, _ = ndimage.label(local_maxima(smooth, connectivity=3, allow_borders=True), np.ones((3, 3, 3)))
        reference_labels = watershed(-smooth, markers, connectivity=np.ones((3, 3, 3)))
        np.testing.assert_array_equal(actual_labels, reference_labels)
        faces = {}
        for index in np.ndindex(raw.shape):
            for axis in range(3):
                nxt = list(index); nxt[axis] += 1; nxt = tuple(nxt)
                if nxt[axis] == raw.shape[axis]:
                    continue
                a, b = int(reference_labels[index]), int(reference_labels[nxt])
                if a != b:
                    key = tuple(sorted((a, b)))
                    faces.setdefault(key, []).append((min(smooth[index], smooth[nxt]),
                        float(np.prod(np.delete(spacing[::-1], axis)))))
        self.assertEqual(len(graph['edges']), len(faces))
        for edge in graph['edges']:
            samples = faces[edge['left'], edge['right']]
            area = sum(a for _, a in samples)
            self.assertEqual(edge['interface_area'], area)
            self.assertEqual(edge['saddle'], max(v for v, _ in samples))
            self.assertAlmostEqual(edge['interface_mean_intensity'], sum(float(v)*a for v, a in samples) / area, places=12)

    def test_invalid_volume_and_spacing(self):
        for raw in (np.zeros((0, 2, 2)), np.zeros((2, 2))):
            with self.assertRaises(ValueError):
                regions(raw, 1.)
        with self.assertRaises(ValueError):
            regions(np.zeros((2, 2, 2)), 1., [1, 0, 1])

    def test_pair_and_single_basin_claim_all_owned_candidates(self):
        z, y, x = np.indices((15, 19, 25))
        raw = (np.exp(-((x-8)**2 + (y-8)**2 + (z-7)**2) / 15)
               + np.exp(-((x-17)**2 + (y-10)**2 + (z-8)**2) / 15))
        def geometry(cell_id, center, tensor):
            return dict(cell_id=cell_id, center_xyz=np.asarray(center), shape_matrix=np.asarray(tensor))
        def combine(cells, cell_id):
            return geometry(cell_id, np.mean([c['center_xyz'] for c in cells], axis=0), np.eye(3))
        rt = SimpleNamespace(cell_radius=lambda *args: 4., geometry=geometry, combine=combine)
        parent = geometry('parent', [12, 9, 7], np.eye(3) * 16)
        candidates = [geometry('a', [8, 8, 7], np.eye(3)),
                      geometry('b', [17, 10, 8], np.eye(3)),
                      geometry('same_left_basin', [9, 8, 7], np.eye(3))]
        domain = SimpleNamespace(lo=np.zeros(3, dtype=int), hi=np.array(raw.shape[::-1]), description={})
        events = []
        seeds = extra_seeds(rt, raw, parent, candidates, [0, 1, 2], domain, np.ones(3),
                            SimpleNamespace(emit=lambda **kwargs: events.append(kwargs)), 2)
        self.assertEqual([(kind, indices, len(cells)) for kind, indices, cells in seeds], [
            ('division', [0, 1, 2], 2), ('merge_correction', [0, 1, 2], 1),
            ('merge_correction', [0, 2], 1), ('merge_correction', [0, 2], 1),
            ('continuation', [1], 1), ('continuation', [1], 1)])
        self.assertEqual([e['kind'] for e in events], ['volume_pair_proposals', 'volume_single_region_proposals'])
        np.testing.assert_array_equal(seeds[0][2][0]['center_xyz'], [8, 8, 7])
        np.testing.assert_array_equal(seeds[0][2][1]['center_xyz'], [17, 10, 8])

    def test_constant_volume_proposes_no_cells(self):
        parent = dict(body(1), cell_id='parent')
        events = []
        rt = SimpleNamespace(cell_radius=lambda *args: 1.)
        domain = SimpleNamespace(lo=np.array([0, 0, 0]), hi=np.array([5, 5, 5]), description={})
        trace = SimpleNamespace(emit=lambda **kwargs: events.append(kwargs))
        self.assertEqual(extra_seeds(rt, np.ones((5, 5, 5)), parent, [], [], domain,
                                     np.ones(3), trace, 2), [])
        self.assertEqual(events[-1]['groups'], [])


if __name__ == '__main__':
    unittest.main()
