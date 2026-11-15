import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import hayes_hierarchy_runtime as rt
from hayes_tracking.scene_tracking import nearest_candidates, track_frame


class CoverageTests(unittest.TestCase):
    def test_empty_and_all_exact_distance_ties(self):
        self.assertEqual(nearest_candidates([]), [])
        self.assertEqual(nearest_candidates([3., 1., 1.]), [1, 2])
        with self.assertRaises(ValueError):
            nearest_candidates([float('nan')])

    def test_fast_parent_gets_proposal_before_roi_is_built(self):
        parent = rt.geometry('cell_00001', [5., 10., 10.], np.eye(3)*4)
        neighbor = rt.geometry('cell_00002', [34., 10., 10.], np.eye(3)*4)
        target = rt.geometry('d1', [35., 10., 10.], np.eye(3)*4)
        parents, candidates = [parent, neighbor], [target]
        events, domains, captured = [], [], []
        def domain(volume, p, nearby, settings, spacing):
            domains.append((p['cell_id'], deepcopy(nearby)))
            return SimpleNamespace(parent=p, nearby=nearby)
        def pull(d, seed, trace, frame, p, hid, settings):
            self.assertIn(target, d.nearby)
            return seed, dict(total=1., residual=1.)
        def solver(previous, detections, hypotheses, birth, death):
            captured.extend(hypotheses)
            return [hypotheses[0]], {}
        settings = dict(search_radius_multiplier=2.5, birth_cost=.6,
                        disappearance_cost=1.05, unobserved_penalty=.5)
        trace = SimpleNamespace(emit=lambda **event: events.append(event))
        with patch.object(rt, 'Domain', side_effect=domain), patch.object(rt, 'pull', side_effect=pull), \
             patch.object(rt, 'solve_assignment', side_effect=solver), patch.object(rt, 'progress'), \
             patch('hayes_tracking.hierarchy.extra_seeds', return_value=[]):
            track_frame(rt, np.zeros((24,24,44)), parents, candidates, 2, trace,
                        settings, np.ones(3), 3)
        self.assertEqual(domains[0][1], [target])
        coverage = next(e for e in events if e['kind'] == 'bidirectional_nearest_supplement'
                        and e['cell_id'] == 'cell_00001')
        self.assertEqual(coverage['original_indices'], [])
        self.assertEqual(coverage['nearest_parent_indices'], [])
        self.assertEqual(coverage['nearest_candidate_indices'], [0])
        options = [h for h in captured if h['parent_index'] == 0]
        self.assertEqual(len(options), 2)
        self.assertTrue(all(h['kind'] == 'continuation' and h['source_indices'] == [0] for h in options))
        self.assertEqual(parents, [parent, neighbor])


if __name__ == '__main__':
    unittest.main()
