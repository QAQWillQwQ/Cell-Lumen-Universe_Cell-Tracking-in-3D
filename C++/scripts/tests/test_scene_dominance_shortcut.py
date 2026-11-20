import copy, json, unittest
from unittest.mock import patch
from hayes_tracking import scene_evidence as fast
from hayes_tracking import scene_completion as completion
import test_scene_evidence as controls

class ShortcutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        controls.SceneEvidenceTests.setUpClass(); cls.data=controls.SceneEvidenceTests
    def compare(self,image,plans,**kwargs):
        return fast.compare_scenes(image,plans,[],self.data.spacing,selected_name='one',required_dominance=('two','one'),**kwargs)
    def test_real_supported_division_still_scores_all_six(self):
        d=self.data; before=fast.compare_scenes(d.two_image,d.plans,[],d.spacing,selected_name='one')
        after=self.compare(d.two_image,d.plans)
        self.assertEqual(before,after);self.assertEqual(len(after['model_reports']),6)
    def test_real_single_body_proves_rejection_without_false_alternative_claim(self):
        d=self.data;plans={'one':[d.one],'two':d.inner}
        before=fast.compare_scenes(d.one_image,plans,[],d.spacing,selected_name='one')
        after=self.compare(d.one_image,plans)
        self.assertEqual(before['selected_name'],'one');self.assertEqual(after['status'],'ruled_out')
        self.assertFalse(after['changed']);self.assertNotIn('geometry_winner',after)
        self.assertTrue(fast.validate_dominance_rejection(after))
        self.assertLess(len(after['model_reports']),6)
        for i,report in enumerate(after['model_reports']):self.assertEqual(report,before['model_reports'][i])
        json.dumps(after,allow_nan=False)
    def test_resource_failure_before_proof_is_not_rejection(self):
        d=self.data;r=self.compare(d.two_image,d.plans,memory_budget_bytes=1)
        self.assertEqual(r['status'],'resource_limit')
        with self.assertRaises(ValueError):fast.validate_dominance_rejection(r)
    def test_flat_image_remains_insufficient_observation(self):
        import numpy as np
        d=self.data;r=self.compare(np.ones_like(d.two_image),d.plans)
        self.assertEqual(r['status'],'flat_image')
    def test_default_call_completes_all_models_without_rejection_shortcut(self):
        d=self.data
        with patch.object(fast, 'score_scenes', wraps=fast.score_scenes) as score:
            result=fast.compare_scenes(d.one_image,{'one':[d.one],'two':d.inner},[],d.spacing,selected_name='one')
        self.assertEqual(score.call_count,len(fast.MODELS))
        self.assertEqual(result['status'],'selected')
        self.assertEqual(result['selected_name'],'one')
        self.assertEqual(len(result['model_reports']),len(fast.MODELS))
    def test_forged_partial_receipt_is_rejected(self):
        d=self.data;r=self.compare(d.one_image,{'one':[d.one],'two':d.inner})
        for mutate in (lambda r:r.update(changed=True),lambda r:r.update(omitted_models=[]),lambda r:r['model_reports'][-1].update(status='resource_limit'),lambda r:r['rejection_proof'].update(passes=True),lambda r:r.update(representative_dominance=['one','two'])):
            value=copy.deepcopy(r);mutate(value)
            with self.assertRaises(ValueError):fast.validate_dominance_rejection(value)
    def test_completed_counterexample_is_accepted_but_incomplete_proof_is_not(self):
        d=self.data;r=self.compare(d.one_image,{'one':[d.one],'two':d.inner})
        completion.require_completed_scene_evidence({'review':r})
        bad=copy.deepcopy(r);bad['model_reports'][-1]['status']='fit_failed'
        with self.assertRaises(RuntimeError):completion.require_completed_scene_evidence({'review':bad})
        bad=copy.deepcopy(r);bad.pop('rejection_proof')
        with self.assertRaises(RuntimeError):completion.require_completed_scene_evidence({'review':bad})
    def test_missing_or_same_geometry_requirement_fails_explicitly(self):
        d=self.data
        r=fast.compare_scenes(d.one_image,{'one':[d.one],'two':[d.one]},[],d.spacing,required_dominance=('two','one'))
        self.assertEqual(r['status'],'invalid_input')

if __name__=='__main__':unittest.main()
