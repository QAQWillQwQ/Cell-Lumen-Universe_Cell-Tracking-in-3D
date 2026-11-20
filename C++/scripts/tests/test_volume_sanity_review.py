import unittest
from copy import deepcopy
from unittest.mock import patch
import numpy as np

from hayes_tracking import volume_sanity_review as module
from hayes_tracking.scene_evidence import MODELS


def body(i, volume):
    return dict(cell_id=str(i), center_xyz=[i * 10., 10., 10.],
                shape_matrix=(np.eye(3) * volume ** (2 / 3)).tolist())


def fixture(old=None, new=None, birth=False):
    old = [10.] * 8 if old is None else old
    new = [10.] * 7 + [1000.] if new is None else new
    parents = [body(i, v) for i, v in enumerate(old)]
    chosen = [dict(hypothesis_id=str(i), parent_index=i, source_indices=[i],
                   cells=[body(i, v)], kind='continuation',
                   terms=dict(total=1., motion=0., shape=0., complexity=0.))
              for i, v in enumerate(new)]
    if birth:
        chosen[-1]['parent_index'] = None
        chosen[-1]['kind'] = 'birth'
    return parents, chosen


def settings():
    # Synthetic values exercise behavior, not real calibrated thresholds.
    return dict(roi_extent_multiplier=1.5, volume_sanity_review=dict(
        schema='volume_sanity_review_v1', same_frame_volume_ratio=[.1, 4.],
        continuation_volume_ratio=[.25, 4.],
        calibration_sha256='0' * 64))


def evidence():
    return dict(status='selected', selected_name='selected', changed=False,
        geometry_groups=[['absent'], ['selected']], model_reports=[
            dict(status='scored', background=b, template=t,
                 plans={'selected': dict(body_count=1,
                    target_weights=[1.] * (1 if t == 'mask' else 2),
                    cv_fits=[dict(body_weights=[1.] * (1 if t == 'mask' else 2)) for _ in range(2)])})
            for b, t in MODELS])


class VolumeSanityTests(unittest.TestCase):
    def test_standard_median_is_arithmetic_for_even_count(self):
        p, c = fixture([1, 1, 9, 9], [1, 1, 9, 9])
        s = settings(); s['volume_sanity_review']['same_frame_volume_ratio'] = [.1, 1.5]
        rows = module.collect_volume_triggers(p, c, s, [1, 1, 4])
        self.assertEqual([r['hypothesis_id'] for r in rows], ['2', '3'])
        self.assertAlmostEqual(rows[0]['ratio_to_frame_median'], 1.8)

    def test_uniform_growth_uses_calibrated_temporal_limits(self):
        p, c = fixture([10] * 8, [100] * 8)
        rows = module.collect_volume_triggers(p, c, settings(), [1, 1, 1])
        self.assertEqual(len(rows), 8)
        self.assertTrue(all('continuation_volume_above_calibrated_limit' in r['triggers'] for r in rows))

    def test_flagged_birth_has_mandatory_evidence_without_prior_identity(self):
        p, c = fixture(birth=True)
        calls = []
        def compare(*a, **k):
            calls.append((a, k)); return evidence()
        report = module.review_volume_sanity(np.ones((5, 5, 5)), p, c, settings(), [1, 1, 1],
                                             compare, phase='final')
        self.assertEqual(len(calls), 1)
        self.assertIsNone(report['reviews'][0]['parent_index'])
        self.assertFalse(report['reviews'][0]['continuation_ratio_eligible'])
        self.assertEqual(calls[0][0][1]['absent'], [])

    def test_supported_large_body_is_not_certified_as_correct_boundary(self):
        p, c = fixture(); original = deepcopy((p, c)); cache = {}
        calls = []
        def compare(*a, **k): calls.append(1); return evidence()
        first = module.review_volume_sanity(np.ones((5, 5, 5)), p, c, settings(), [1, 1, 1],
                                            compare, phase='initial', cache=cache)
        final = module.review_volume_sanity(np.ones((5, 5, 5)), p, c, settings(), [1, 1, 1],
                                            compare, phase='final', cache=cache)
        self.assertEqual((p, c), original)
        self.assertEqual(len(calls), 1)
        self.assertEqual(final['cached_comparison_count'], 1)
        row = final['reviews'][0]
        self.assertEqual(row['status'], 'completed_unresolved')
        self.assertTrue(row['signal_supported'])
        self.assertFalse(row['boundary_correctness_verified'])
        self.assertEqual(row['evidence_reference']['phase'], 'initial')
        self.assertEqual(len(row['image_evidence']['model_reports']), 6)

    def test_changed_target_neighbor_or_image_invalidates_cache(self):
        p, c = fixture(); cache = {}; calls = []
        def compare(*a, **k): calls.append(1); return evidence()
        image = np.ones((5, 5, 5))
        def run():
            return module.review_volume_sanity(image, p, c, settings(), [1, 1, 1], compare, phase='final', cache=cache)
        run()
        c[0]['cells'][0]['center_xyz'][0] += 1.; run()
        c[-1]['cells'][0]['center_xyz'][0] += 1.; run()
        image[0, 0, 0] += 1.; run()
        self.assertEqual(len(calls), 4)

    def test_no_flags_does_not_hash_or_score_image(self):
        p, c = fixture([10] * 8, [10] * 8)
        with patch.object(module, '_image_digest', side_effect=AssertionError('image accessed')):
            report = module.review_volume_sanity(None, p, c, settings(), [1, 1, 1],
                lambda *a, **k: self.fail('unexpected comparison'), phase='final')
        self.assertEqual(report['triggered_body_count'], 0)

    def test_resource_fit_invalid_or_missing_model_are_fatal(self):
        p, c = fixture()
        bad = [dict(status=s, reason='test') for s in ('resource_limit', 'fit_failed', 'invalid_input')]
        missing = evidence(); missing['model_reports'].pop(); bad.append(missing)
        bad += [dict(status='selected', selected_name='selected'), dict(status='incomplete')]
        for value in bad:
            with self.subTest(value=value.get('status')), self.assertRaises(module.VolumeReviewFailure) as caught:
                module.review_volume_sanity(np.ones((5, 5, 5)), p, c, settings(), [1, 1, 1],
                    lambda *a, **k: deepcopy(value), phase='initial')
            self.assertEqual(caught.exception.audit['status'], 'failed')
            self.assertEqual(caught.exception.audit['reviews'][0]['image_evidence'], value)

    def test_insufficient_image_evidence_remains_explicitly_unresolved(self):
        p, c = fixture()
        report = module.review_volume_sanity(np.ones((5, 5, 5)), p, c, settings(), [1, 1, 1],
            lambda *a, **k: dict(status='flat_image'), phase='final')
        self.assertEqual(report['reviews'][0]['status'], 'completed_unresolved')
        self.assertFalse(report['reviews'][0]['signal_supported'])

    def test_manual_labels_do_not_select_reference_or_outputs(self):
        p, c = fixture(); before = module.collect_volume_triggers(p, c, settings(), [1, 1, 1])
        for o in c: o['cells'][0]['label'] = 'Abnormal Spheroid'
        self.assertEqual(before, module.collect_volume_triggers(p, c, settings(), [1, 1, 1]))

    def test_division_is_not_a_continuation_growth_peer(self):
        p, c = fixture(); c[-1]['kind'] = 'division'; c[-1]['cells'] = [body(7, 500), body(8, 500)]
        rows = module.collect_volume_triggers(p, c, settings(), [1, 1, 1])
        self.assertTrue(rows)
        self.assertFalse(any(r['continuation_ratio_eligible'] for r in rows))

    def test_axis_information_does_not_invent_a_new_threshold(self):
        p, c = fixture([1] * 3, [1] * 3)
        c[0]['cells'][0]['shape_matrix'] = np.diag([400., .25, .01]).tolist()
        rows = module.collect_volume_triggers(p, c, settings(), [1, 1, 1])
        self.assertEqual(rows, [])
        report = module.review_volume_sanity(None, p, c, settings(), [1, 1, 1],
            lambda *a, **k: self.fail('Sparse peers alone must not trigger a fit'), phase='final')
        self.assertEqual(report['frame_reference']['status'], 'insufficient_peers')
        self.assertEqual(report['comparison_count'], 0)

    def test_sparse_peers_do_not_disable_an_actual_empirical_ratio_alarm(self):
        p, c = fixture([1, 100], [1, 100])
        rows = module.collect_volume_triggers(p, c, settings(), [1, 1, 1])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['peer_reference_status'], 'insufficient_peers')
        self.assertEqual(rows[0]['triggers'], ['frame_median_volume_below_calibrated_limit'])
        self.assertAlmostEqual(rows[0]['ratio_to_frame_median'], 1 / 50.5)

    def test_disabled_and_invalid_configuration(self):
        p, c = fixture()
        self.assertEqual(module.collect_volume_triggers(p, c, {}, [1, 1, 1]), [])
        for phase in (None, '', ' final '):
            with self.assertRaises(ValueError):
                module.review_volume_sanity(None, p, c, {}, [1, 1, 1], lambda: None, phase=phase)
        for key, value in [('calibration_sha256', 'missing'), ('same_frame_volume_ratio', [1, 4]),
                           ('review_sparse_peers', True), ('frame_exception', 47)]:
            s = settings(); s['volume_sanity_review'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                module.collect_volume_triggers(p, c, s, [1, 1, 1])

    def test_actual_scene_repair_is_linked_by_explicit_reference(self):
        p, c = fixture()
        context = dict(component_review=dict(components=[dict(selected_after=['7'], status='corrected', changed=True)]))
        report = module.review_volume_sanity(np.ones((5, 5, 5)), p, c, settings(), [1, 1, 1],
            lambda *a, **k: evidence(), phase='final', related_scene_review=context)
        links = report['reviews'][0]['linked_scene_reviews']
        self.assertEqual(links[0]['path'], 'scene_review/component_review/components/0')

    def test_initial_flags_link_later_replacement_without_claiming_correctness(self):
        p, c = fixture()
        report = module.review_volume_sanity(np.ones((5, 5, 5)), p, c, settings(), [1, 1, 1],
            lambda *a, **k: evidence(), phase='initial')
        revised = deepcopy(c); revised[-1]['cells'] = [body(7, 10.)]
        linked = module.link_actual_scene_repairs(report,
            dict(reviews=[dict(selected_before=['7'], status='corrected', changed=True)]), revised)
        self.assertFalse(linked['reviews'][0]['original_geometry_still_present'])
        self.assertFalse(linked['reviews'][0]['boundary_correctness_verified'])
        self.assertEqual(linked['reviews'][0]['linked_scene_reviews'][0]['status'], 'corrected')
        self.assertNotIn('original_geometry_still_present', report['reviews'][0])

    def test_actual_small_synthetic_six_model_comparison(self):
        from hayes_tracking.scene_evidence import compare_scenes
        p, c = fixture([1.], [64.])
        c[0]['cells'][0]['center_xyz'] = [10., 10., 10.]
        z, y, x = np.mgrid[:21, :21, :21]
        r = ((x-10)**2 + (y-10)**2 + (z-10)**2) / 16.
        image = 1. + .01*x + 10.*np.maximum(1-r, 0)
        report = module.review_volume_sanity(image, p, c, settings(), [1, 1, 1], compare_scenes, phase='final')
        self.assertEqual(len(report['reviews'][0]['image_evidence']['model_reports']), 6)
        self.assertEqual(report['reviews'][0]['status'], 'completed_unresolved')
        self.assertFalse(report['reviews'][0]['boundary_correctness_verified'])


if __name__ == '__main__':
    unittest.main()
