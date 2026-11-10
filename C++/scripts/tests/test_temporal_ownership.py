"""Geometric counterexamples and conservation checks for the opt-in review."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from hayes_joint.temporal_ownership import (
    correct_final_frame, final_conflicts, owners, select_exchange, witnesses,
)
from hayes_tracking.ellipsoid_contact import body_intersection


def body(cid, x, radius=1.):
    return dict(cell_id=cid, center_xyz=[float(x), 0., 0.],
                shape_matrix=(np.eye(3)*radius**2).tolist())


def scenario():
    native = [body('n0', 0), body('n1', 5), body('n2', 6)]
    old = [body('old_a', 2.5, 3), body('old_b', 6, .4)]
    desired = [body('new_a', 0), body('new_b', 5.5)]
    surrounding = [body('a', 0), body('b', 5.5)]
    specs = [('old_a', 0, [0, 1], old[0], .1), ('old_b', 1, [2], old[1], .1),
             ('new_a', 0, [0], desired[0], .3), ('new_b', 1, [1, 2], desired[1], .3)]
    options = [dict(hypothesis_id=hid, parent_index=p, source_indices=ix,
                    cells=[c], cost=cost, kind='continuation') for hid,p,ix,c,cost in specs]
    data = dict(options=options, original_choice=['old_a','old_b'],
                native_candidates=native, parents=surrounding)
    return data, old, surrounding


class TemporalOwnershipTests(unittest.TestCase):
    def test_changed_recorded_trace_cannot_supply_hypotheses(self):
        from hayes_ownership_runtime import recorded_options
        with patch('hayes_ownership_runtime.sha', return_value='changed'), \
             patch('hayes_ownership_runtime.gzip.open') as reader:
            with self.assertRaisesRegex(ValueError, 'trace hash mismatch'):
                recorded_options(Path('/unused'),
                                 {'events_file': 'events.jsonl.gz', 'events_sha256': 'original'},
                                 {'decisions': []}, set())
            reader.assert_not_called()

    def test_two_sided_distinct_owners_are_required(self):
        data, _, surrounding = scenario()
        protected = witnesses(data['native_candidates'], surrounding, surrounding)
        self.assertEqual([p['indices'] for p in protected], [[0,1],[0,2]])
        one_body = [body('all', 3, 10)]
        self.assertEqual(witnesses(data['native_candidates'], surrounding, one_body), [])
        self.assertEqual(witnesses(data['native_candidates'], [], surrounding), [])

    def test_ambiguous_owner_is_not_evidence(self):
        data, _, surrounding = scenario()
        ambiguous = surrounding + [body('another_a', 0)]
        self.assertEqual(witnesses(data['native_candidates'], ambiguous, surrounding), [])

    def test_identity_names_do_not_drive_the_rule(self):
        data, _, surrounding = scenario()
        future = deepcopy(surrounding)
        future[0]['cell_id'], future[1]['cell_id'] = 'different_7', 'different_9'
        a = witnesses(data['native_candidates'], surrounding, surrounding)
        b = witnesses(data['native_candidates'], surrounding, future)
        self.assertEqual([p['indices'] for p in a], [p['indices'] for p in b])

    def test_coordinate_units_rotation_and_translation_preserve_membership(self):
        data, _, surrounding = scenario()
        A = np.array([[0.,-2.,0.],[3.,0.,0.],[0.,0.,.25]])
        offset = np.array([11.,-7.,4.])
        def transform(c):
            return dict(c,center_xyz=(A@np.array(c['center_xyz'])+offset).tolist(),
                        shape_matrix=(A@np.array(c['shape_matrix'])@A.T).tolist())
        old = owners(data['native_candidates'],surrounding)
        new = owners(list(map(transform,data['native_candidates'])),list(map(transform,surrounding)))
        for a,b in zip(old,new):
            self.assertEqual([x['cell_id'] for x in a],[x['cell_id'] for x in b])
            np.testing.assert_allclose([x['rho2'] for x in a],[x['rho2'] for x in b],atol=1e-12)

    def test_explicit_ellipsoid_boundary(self):
        contained = owners([body('at',1.),body('out',1.+1e-8)],[body('owner',0)])
        self.assertEqual(len(contained[0]),1)
        self.assertEqual(contained[1],[])

    def test_lower_cost_cannot_reuse_two_witnessed_bodies_as_one(self):
        data, old, surrounding = scenario()
        protected = witnesses(data['native_candidates'],surrounding,surrounding)
        result = select_exchange(data,protected)
        self.assertTrue(result['changed'])
        self.assertGreater(result['selected_cost'],result['original_cost'])
        self.assertEqual(result['selected_ids'],['new_a','new_b'])
        corrected,report = correct_final_frame(data,old,surrounding,surrounding)
        self.assertEqual(report['status'],'corrected')
        self.assertEqual(len(corrected),len(old))
        self.assertEqual([c['cell_id'] for c in corrected],[c['cell_id'] for c in old])
        self.assertFalse(body_intersection(*corrected))
        self.assertEqual(final_conflicts(data['native_candidates'],corrected,protected),[])

    def test_already_corrected_final_geometry_is_preserved(self):
        data, _, surrounding = scenario()
        current = deepcopy(surrounding)
        result,report = correct_final_frame(data,current,surrounding,surrounding)
        self.assertEqual(report['status'],'no_final_conflict')
        self.assertIs(result,current)

    def test_missing_alternative_keeps_geometry_with_explicit_unresolved_report(self):
        data, old, surrounding = scenario()
        data['options'] = data['options'][:2]
        result,report = correct_final_frame(data,old,surrounding,surrounding)
        self.assertEqual(report['status'],'no_recorded_feasible_correction')
        self.assertTrue(report['selection']['unresolved'])
        self.assertIs(result,old)

    def test_input_and_human_metadata_preserved(self):
        data, old, surrounding = scenario()
        old[0].update(label='Human label',human_confirmed=True,review_note={'x':[1]})
        snapshot=deepcopy((data,old,surrounding))
        result,_=correct_final_frame(data,old,surrounding,surrounding)
        self.assertEqual((data,old,surrounding),snapshot)
        for k in ('label','human_confirmed','review_note'):
            self.assertEqual(result[0][k],old[0][k])


if __name__=='__main__':
    unittest.main()
