"""Evidence logging must describe, and never change, the original optimizer."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import hayes_hierarchy_runtime as rt
from hayes_tracking.perturb_audit import observe_pull, summarize_selection


class MemoryTrace:
    def __init__(self):
        self.events = []

    def emit(self, **event):
        self.events.append(deepcopy(event))
        return len(self.events) - 1


def terms(residual=1., prior=0., exact=False):
    return dict(total=residual+prior, normalized_residual=residual,
                residual=residual*.2, null_residual=.2,
                complexity=0., motion=0., shape=prior,
                evaluated_voxels=100 if exact else 10, exact_full_roi=exact)


class ScriptedDomain:
    """Only the first proposal is valid; all other attempts test rejection accounting."""
    spacing = np.array([1., 1., 2.])
    description = dict(test='synthetic scores on fixed support')

    def __init__(self, seed_terms=None, trial_terms=None, fitted_terms=None,
                 fail_trial=False):
        self.seed_terms = seed_terms or terms()
        self.trial_terms = trial_terms or terms(.5)
        self.fitted_terms = fitted_terms or terms(.5, exact=True)
        self.fail_trial = fail_trial
        self.valid_calls = self.sample_calls = self.exact_calls = 0
        self.returned_terms = []

    def valid(self, cells):
        self.valid_calls += 1
        return self.valid_calls == 1

    def score(self, cells, exact=False):
        if exact:
            self.exact_calls += 1
            result = deepcopy(self.seed_terms if self.exact_calls == 1 else self.fitted_terms)
        else:
            self.sample_calls += 1
            if self.sample_calls == 2 and self.fail_trial:
                raise RuntimeError('Synthetic scoring failure')
            result = deepcopy(self.seed_terms if self.sample_calls == 1 else self.trial_terms)
        result.update(exact_full_roi=exact, evaluated_voxels=100 if exact else 10)
        self.returned_terms.append(result)
        return result


class PerturbAuditTests(unittest.TestCase):
    def setUp(self):
        self.parent = rt.geometry('parent', [12., 12., 12.], np.diag([9., 16., 4.]))
        self.seed = [deepcopy(self.parent)]
        self.settings = dict(step_fractions=[.1])

    def observe(self, domain, trace=None, settings=None):
        trace = trace or MemoryTrace()
        result = observe_pull(rt.pull, domain, self.seed, trace, 9, self.parent,
                              'candidate_1', settings or self.settings)
        return result, trace

    def summary(self, trace):
        found = [e for e in trace.events if e['kind'] == 'pull_summary']
        self.assertEqual(len(found), 1)
        return found[0]

    def test_real_voxel_scores_and_geometry_identical_to_original(self):
        z, y, x = np.mgrid[:25, :25, :25]
        volume = 3. + 40*np.exp(-((x-13)**2/12+(y-12)**2/16+(z-12)**2/6))
        settings = dict(self.settings, step_fractions=[.1, .04], roi_extent_multiplier=1.5,
                        screen_voxels=500, extra_body_penalty=.03, motion_weight=.01,
                        volume_weight=.01, minimum_axis=.5)
        parent_before, seed_before = deepcopy(self.parent), deepcopy(self.seed)
        original = rt.pull(rt.Domain(volume, self.parent, self.seed, settings, np.ones(3)),
                           self.seed, MemoryTrace(), 9, self.parent, 'candidate_1', settings)
        observed, trace = self.observe(rt.Domain(volume, self.parent, self.seed,
                                                 settings, np.ones(3)), settings=settings)
        self.assertEqual(observed, original)
        self.assertEqual(self.parent, parent_before)
        self.assertEqual(self.seed, seed_before)
        report = self.summary(trace)
        self.assertEqual(report['attempt_counts']['attempted'], 36)
        self.assertEqual(report['retained_full_roi_terms'], observed[1])
        self.assertAlmostEqual(report['full_roi_delta_after_minus_before']['total'],
                               observed[1]['total']-report['seed_full_roi_terms']['total'])
        for event in trace.events:
            if event['kind'] == 'perturb':
                self.assertEqual(event['score_terms_before']['total'], event['cost_before'])
                self.assertFalse(event['score_terms_before']['exact_full_roi'])
                self.assertIn('screening', event['comparison_basis'])

    def test_full_roi_worsening_restores_seed_and_reports_fitted_failure(self):
        domain = ScriptedDomain(fitted_terms=terms(1.2, exact=True))
        result, trace = self.observe(domain)
        expected = rt.pull(ScriptedDomain(fitted_terms=terms(1.2, exact=True)),
                           self.seed, MemoryTrace(), 9, self.parent, 'candidate_1', self.settings)
        self.assertEqual(result, expected)
        report = self.summary(trace)
        self.assertTrue(report['exact_seed_restored'])
        self.assertEqual(report['fitted_full_roi_terms_before_fallback']['total'], 1.2)
        self.assertEqual(report['retained_full_roi_terms']['total'], 1.)
        self.assertFalse(report['geometry_effect']['changed'])
        self.assertTrue(report['fitted_geometry_effect_before_fallback']['changed'])
        self.assertEqual(report['full_roi_delta_after_minus_before']['total'], 0.)
        self.assertEqual(report['attempt_counts']['accepted'], 1)
        self.assertEqual(report['attempt_counts']['invalid_not_scored'], 17)
        self.assertEqual(report['score_calls']['screen']['calls'], 2)
        self.assertEqual(report['score_calls']['full_roi']['calls'], 2)
        self.assertEqual(report['score_calls']['full_roi']['evaluated_voxels'], 200)

    def test_residual_improvement_can_be_rejected_by_priors(self):
        domain = ScriptedDomain(trial_terms=terms(.8, .3), fitted_terms=terms(1., exact=True))
        result, trace = self.observe(domain)
        self.assertEqual(result[0], self.seed)
        report = self.summary(trace)
        self.assertEqual(report['attempt_counts']['accepted'], 0)
        self.assertEqual(report['attempt_counts']['residual_improved_but_total_rejected'], 1)
        trial = next(e for e in trace.events if e['kind'] == 'perturb' and e['evaluated'])
        self.assertAlmostEqual(trial['score_terms_delta_after_minus_before']['normalized_residual'], -.2)
        self.assertAlmostEqual(trial['score_terms_delta_after_minus_before']['prior_sum'], .3)
        self.assertAlmostEqual(trial['score_terms_delta_after_minus_before']['total'], .1)

    def test_total_improvement_does_not_imply_residual_improvement(self):
        domain = ScriptedDomain(seed_terms=terms(1., .5), trial_terms=terms(1.1, .1),
                                fitted_terms=terms(1.1, .1, exact=True))
        result, trace = self.observe(domain)
        report = self.summary(trace)
        self.assertEqual(report['attempt_counts']['accepted_without_residual_improvement'], 1)
        self.assertGreater(report['full_roi_delta_after_minus_before']['normalized_residual'], 0.)
        self.assertLess(report['full_roi_delta_after_minus_before']['total'], 0.)
        self.assertIs(result[1], domain.returned_terms[-1])
        self.assertEqual(report['operations']['translation']['accepted'], 1)
        self.assertEqual(report['operations']['axis_scale']['invalid_not_scored'], 6)

    def test_decisions_trace_keeps_summary_without_perturb_events(self):
        # Small ephemeral evidence, not an experiment output; no TIFF or cache created.
        with tempfile.TemporaryDirectory() as temporary:
            trace = rt.Trace(Path(temporary), level='decisions')
            self.observe(ScriptedDomain(), trace)
            trace.close()
            events = [json.loads(line) for line in (Path(temporary)/'events.jsonl').read_text().splitlines()]
        self.assertNotIn('perturb', [e['kind'] for e in events])
        report = next(e for e in events if e['kind'] == 'pull_summary')
        self.assertEqual(report['frame'], 9)
        self.assertEqual(report['hypothesis_id'], 'candidate_1')
        self.assertEqual(report['attempt_counts']['attempted'], 18)
        self.assertIn('Not a causal GT accuracy', report['interpretation'])
        self.assertIn('pending', report['final_selection'])

    def test_score_failure_is_not_reported_as_completed_hypothesis(self):
        trace = MemoryTrace()
        with self.assertRaisesRegex(RuntimeError, 'Synthetic scoring failure'):
            self.observe(ScriptedDomain(fail_trial=True), trace)
        report = self.summary(trace)
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['decision'], 'failed')
        self.assertEqual(report['score_calls']['screen']['failed_calls'], 1)
        self.assertNotIn('retained_full_roi_terms', report)

    def test_zero_rounds_reports_zero_attempts_and_unchanged_geometry(self):
        _, trace = self.observe(ScriptedDomain(fitted_terms=terms(1., exact=True)),
                                settings=dict(step_fractions=[]))
        report = self.summary(trace)
        self.assertEqual(report['attempt_counts']['attempted'], 0)
        self.assertEqual(report['attempt_counts']['accepted'], 0)
        self.assertFalse(report['geometry_effect']['changed'])

    def test_selection_distinguishes_trial_acceptance_from_selected_hypothesis(self):
        _, trace = self.observe(ScriptedDomain())
        chosen = self.summary(trace)
        unchosen = deepcopy(chosen)
        unchosen['hypothesis_id'] = 'unchosen'
        unchosen['exact_seed_restored'] = True
        events = [chosen, unchosen]
        original = deepcopy(events)
        report = summarize_selection(events, ['candidate_1', 'c_birth', 'p_disappearance', 'fixed_identity_x'])
        self.assertEqual(report['all_completed_pulls']['hypotheses'], 2)
        self.assertEqual(report['selected_pulls']['hypotheses'], 1)
        self.assertEqual(report['all_completed_pulls']['attempt_counts']['accepted'], 2)
        self.assertEqual(report['selected_pulls']['attempt_counts']['accepted'], 1)
        self.assertEqual(report['selected_pulls']['full_roi_seed_rollbacks'], 0)
        self.assertEqual(report['all_completed_pulls']['full_roi_seed_rollbacks'], 1)
        self.assertEqual(report['selected_without_complete_pull'], 3)
        self.assertEqual(report['selected_hypotheses'][0]['full_roi_delta_after_minus_before']['normalized_residual'], -.5)
        for record in report['selected_hypotheses'][1:]:
            self.assertFalse(record['pull_observed'])
            self.assertIsNone(record['full_roi_delta_after_minus_before'])
        self.assertIn('birth_uses_fixed_cost', report['selected_hypotheses'][1]['reason'])
        self.assertIn('disappearance_uses_fixed_cost', report['selected_hypotheses'][2]['reason'])
        self.assertIn('scene_identity_reuses_fixed_geometry', report['selected_hypotheses'][3]['reason'])
        self.assertEqual(events, original)
        self.assertEqual(report['scope'], 'initial_tracking_frame_selection')

    def test_selection_never_counts_failed_pull_as_completed(self):
        failed = dict(kind='pull_summary', frame=9, hypothesis_id='bad', status='failed')
        report = summarize_selection([failed], ['bad'])
        self.assertEqual(report['failed_or_incomplete_pulls'], 1)
        self.assertEqual(report['selected_pulls']['hypotheses'], 0)
        self.assertEqual(report['selected_pulls']['attempt_counts']['attempted'], 0)
        self.assertEqual(report['selected_hypotheses'][0]['reason'], 'pull_failed_or_incomplete')

    def test_selection_refuses_cross_frame_identity_join(self):
        with self.assertRaisesRegex(ValueError, 'only one frame'):
            summarize_selection([dict(kind='pull_summary', frame=f) for f in [1, 2]], [])


if __name__ == '__main__':
    unittest.main()
