import unittest
from hayes_tracking.scene_completion import require_completed_scene_evidence
from hayes_tracking.scene_evidence import MODELS


class SceneCompletionTests(unittest.TestCase):
    def test_inconclusive_evidence_is_not_an_execution_failure(self):
        for status in ('flat_image', 'insufficient_blocks', 'outside_image', 'needs_review'):
            require_completed_scene_evidence(dict(status=status))

    def test_every_nested_resource_or_fit_failure_blocks_the_frame(self):
        for status in ('resource_limit', 'fit_failed', 'invalid_input'):
            with self.subTest(status=status), self.assertRaisesRegex(RuntimeError, status):
                require_completed_scene_evidence(dict(status='unchanged', division_review={
                    'reviews': [{'image_evidence': {'status': status, 'reason': 'test failure'}}]}))

    def test_success_label_cannot_hide_partial_or_duplicate_models(self):
        complete = [dict(background=b, template=t, status='scored') for b,t in MODELS]
        require_completed_scene_evidence(dict(status='selected', model_reports=complete))
        for models in (complete[:-1], complete[:-1] + [complete[0]],
                       complete[:-1] + [dict(complete[-1], status='resource_limit')]):
            with self.assertRaisesRegex(RuntimeError, 'Incomplete'):
                require_completed_scene_evidence(dict(status='needs_review', model_reports=models))

    def test_compact_receipt_keeps_decisions_without_duplicating_model_arrays(self):
        from hayes_tracking.scene_completion import compact_scene_review
        original = {'division_review': {'reviews': [{'changed': True, 'alternatives': [
            {'hypothesis_id': 'candidate', 'eligible': True,
             'positive_support': {'supported': True, 'models': ['large arrays']},
             'image_evidence': {'status': 'selected', 'model_reports': ['large arrays']}}]}]}}
        small = compact_scene_review(original)
        record = small['division_review']['reviews'][0]['alternatives'][0]
        self.assertNotIn('image_evidence', record)
        self.assertEqual(record['positive_support'], {'supported': True})
        self.assertTrue(record['eligible'])
        self.assertIn('image_evidence', original['division_review']['reviews'][0]['alternatives'][0])
