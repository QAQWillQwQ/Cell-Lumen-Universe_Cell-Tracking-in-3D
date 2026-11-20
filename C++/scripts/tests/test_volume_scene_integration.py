import unittest
from copy import deepcopy
from unittest.mock import patch
import numpy as np
from hayes_tracking import volume_sanity_review
from hayes_tracking import scene_assignment as candidate
from test_volume_sanity_review import fixture, settings, evidence, body


class VolumeSceneIntegrationTests(unittest.TestCase):
    def run_case(self, new=None, component=None, fail=False):
        parents, chosen = fixture(new=new)
        for i, (p, o) in enumerate(zip(parents, chosen)):
            p['center_xyz'][0] = i * 100.
            o['cells'][0]['center_xyz'][0] = i * 100.
        candidates = [o['cells'][0] for o in chosen]
        s = settings(); s.update(birth_cost=1.2, disappearance_cost=1.05, extra_body_penalty=.03)
        calls = []
        def compare(*a, **k):
            calls.append(a[1])
            return dict(status='resource_limit', reason='fixture') if fail else evidence()
        with patch('hayes_tracking.scene_component.review_components',
                   side_effect=component or (lambda *a, **k: (a[4], dict(components=[], changed=False)))):
            selected, report = candidate.review_assignment(np.zeros((1, 1, 1)), parents, candidates,
                chosen, chosen, {}, s, np.ones(3), compare)
        return selected, report['scene_review']['volume_sanity_review'], calls

    def test_initial_and_final_share_exact_completed_image_evidence(self):
        selected, audits, calls = self.run_case()
        self.assertEqual(len(calls), 1)
        self.assertEqual(audits['initial']['comparison_count'], 1)
        self.assertEqual(audits['final']['cached_comparison_count'], 1)
        self.assertTrue(audits['initial']['reviews'][0]['original_geometry_still_present'])

    def test_new_final_outlier_gets_its_own_image_review(self):
        def revised(*a, **k):
            chosen = deepcopy(a[4]); chosen[-1]['cells'][0]['shape_matrix'] = body(7, 1000.)['shape_matrix']
            return chosen, dict(components=[], changed=True)
        selected, audits, calls = self.run_case([10.] * 8, component=revised)
        self.assertEqual(audits['initial']['triggered_body_count'], 0)
        self.assertEqual(audits['final']['triggered_body_count'], 1)
        self.assertEqual(audits['final']['comparison_count'], 1)
        self.assertEqual(len(calls), 1)

    def test_failed_review_cannot_return_completed_scene(self):
        with self.assertRaises(volume_sanity_review.VolumeReviewFailure):
            self.run_case(fail=True)

    def test_empirical_only_alarm_also_enters_available_geometry_review(self):
        new = np.geomspace(5., 160., 8); old = new.copy(); old[-1] /= 8.
        parents, chosen = fixture(old, new)
        for i, (p, o) in enumerate(zip(parents, chosen)):
            p['center_xyz'][0] = i * 100.
            o['cells'][0]['center_xyz'][0] = i * 100.
        self.assertEqual(candidate.volume_flags(parents, chosen), [])
        alternative = deepcopy(chosen[-1]); alternative['hypothesis_id'] = 'two_body_proposal'
        alternative['kind'] = 'division'; alternative['cells'] = [body(69, 80.), body(71, 80.)]
        for x, c in zip([690., 710.], alternative['cells']): c['center_xyz'][0] = x
        calls = []
        def compare(*a, **k):
            calls.append(a[1]); value = evidence(); value['status'] = 'needs_review'; return value
        s = settings(); s.update(birth_cost=1.2, disappearance_cost=1.05, extra_body_penalty=.03)
        selected, report = candidate.review_assignment(np.zeros((1, 1, 1)), parents,
            [o['cells'][0] for o in chosen], chosen + [alternative], chosen, {}, s, np.ones(3), compare)
        flags = report['scene_review']['volume_flags']
        self.assertEqual(len(flags), 1)
        self.assertIn('continuation_volume_above_calibrated_limit', flags[0]['triggers'])
        self.assertTrue(any(set(plans) == {'selected', 'bodies_2'} for plans in calls))
        self.assertEqual(selected, chosen)


if __name__ == '__main__':
    unittest.main()
