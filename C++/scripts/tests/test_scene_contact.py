import copy
import unittest
from hayes_tracking.scene_evidence import MODELS
from hayes_tracking.scene_contact import contact_scene_choice, is_independent_continuation_scene


def option(parent, kind, sources, count):
    return dict(parent_index=parent, kind=kind, source_indices=sources, cells=[{} for _ in range(count)])


def fixture():
    scenes = {'selected': [option(0, 'merge_correction', [0, 1], 1), option(1, 'disappearance', [], 0)],
              'stay': [option(0, 'continuation', [0], 1), option(1, 'continuation', [1], 1)],
              'swap': [option(0, 'continuation', [1], 1), option(1, 'continuation', [0], 1)]}
    models = []
    for b,t in MODELS:
        weights = [2., 3.] if t == 'mask' else [0., 2., 0., 3.]
        plan = dict(body_count=2, target_weights=weights,
                    cv_fits=[dict(body_weights=[9.] + weights),dict(body_weights=[8.] + weights)])
        models.append(dict(status='scored', background=b, template=t,
                           plans={n:copy.deepcopy(plan) for n in ('stay','swap')}))
    evidence = dict(status='needs_review', selected_name='selected', model_reports=models,
                    geometry_groups=[['selected'], ['stay'], ['swap']])
    history = dict(complete=True, separated=True, frames=[dict(frame=3, saddle=.02)])
    return scenes, evidence, {'selected':1.1, 'stay':.01, 'swap':.2}, history


class ContactSceneTests(unittest.TestCase):
    def shared_scene(self):
        scene=[option(0, 'continuation', [3], 1), option(1, 'continuation', [], 1)]
        for o in scene:
            o['shared_observation']=dict(group_id='observed_group',parent_indices=[0,1],source_indices=[3])
        return scene

    def test_shared_observation_consumes_one_token_for_two_known_identities(self):
        scene=self.shared_scene()
        self.assertTrue(is_independent_continuation_scene(scene))
        self.assertTrue(is_independent_continuation_scene(list(reversed(scene))))
        scenes,evidence,prior,history=fixture()
        scenes['selected'][0]['source_indices']=[3]
        scenes['stay']=scene;del scenes['swap']
        self.assertEqual(contact_scene_choice(scenes,evidence,prior,history)[0],'stay')

    def test_shared_observation_rejects_duplicate_ownership_or_unrelated_group(self):
        for case in ('duplicate','other_group','wrong_parents','missing_group','wrong_source','extra_source'):
            scene=self.shared_scene()
            if case=='duplicate':scene[1]['source_indices']=[3]
            elif case=='other_group':scene[1]['shared_observation']['group_id']='different'
            elif case=='wrong_parents':scene[1]['shared_observation']['parent_indices']=[0,2]
            elif case=='missing_group':del scene[1]['shared_observation']
            elif case=='wrong_source':scene[1]['shared_observation']['source_indices']=[4]
            else:scene[1]['source_indices']=[4]
            with self.subTest(case=case):self.assertFalse(is_independent_continuation_scene(scene))

    def test_empty_source_without_explicit_joint_observation_is_not_observed(self):
        scene=self.shared_scene()
        for o in scene:del o['shared_observation']
        self.assertFalse(is_independent_continuation_scene(scene))
        scene[1]['source_indices']=[4]
        self.assertTrue(is_independent_continuation_scene(scene))
        scene[1]['source_indices']=[3]
        self.assertFalse(is_independent_continuation_scene(scene))

    def test_detector_fragment_merge_is_one_identity_continuation(self):
        scenes,evidence,prior,history=fixture()
        scenes['selected'][0]['source_indices']=[0,1,2]
        scenes['stay'][1].update(kind='merge_correction',source_indices=[1,2])
        scenes['swap'][0].update(kind='merge_correction',source_indices=[1,2])
        self.assertTrue(is_independent_continuation_scene(scenes['stay']))
        self.assertEqual(contact_scene_choice(scenes,evidence,prior,history)[0],'stay')
        for case in ('two_bodies','same_parent','duplicate_source','unobserved','division'):
            scene=copy.deepcopy(scenes['stay'])
            if case=='two_bodies':scene[1]['cells'].append({})
            elif case=='same_parent':scene[1]['parent_index']=0
            elif case=='duplicate_source':scene[1]['source_indices']=[0,1]
            elif case=='unobserved':scene[1]['source_indices']=[]
            else:scene[1]['kind']='division'
            with self.subTest(case=case):
                self.assertFalse(is_independent_continuation_scene(scene))

    def test_positive_history_and_current_targets_override_worse_image_rank(self):
        scenes,evidence,prior,history=fixture()
        evidence['status']='selected'
        evidence['dominance']={'stay':[dict(cv_improvement=-.07, paired_improvement=-.05,passes=False)]}
        before=copy.deepcopy((scenes,evidence,prior,history))
        winner,audit=contact_scene_choice(scenes,evidence,prior,history)
        self.assertEqual(winner,'stay'); self.assertTrue(audit['image_ranking_overridden'])
        self.assertEqual((scenes,evidence,prior,history),before)

    def test_reviewed_distinct_initialization_survives_zero_valley(self):
        scenes,evidence,prior,history=fixture()
        history=dict(complete=True,separated=False,reviewed_independent_initialization=dict(frame=10,cell_ids=['A','B']))
        winner,audit=contact_scene_choice(scenes,evidence,prior,history)
        self.assertEqual(winner,'stay')
        self.assertIn('reviewed',audit['established_identity_basis'])

    def test_unestablished_oversplit_is_not_protected(self):
        scenes,evidence,prior,history=fixture();history['separated']=False
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_incomplete_or_conflicting_history_is_not_protected(self):
        scenes,evidence,prior,history=fixture();history['complete']=False
        history['reviewed_independent_initialization']=dict(frame=0,cell_ids=['A','B'])
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_same_reviewed_identity_twice_is_not_two_cells(self):
        scenes,evidence,prior,history=fixture();history=dict(complete=True,separated=False,
            reviewed_independent_initialization=dict(frame=0,cell_ids=['A','A']))
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_disappeared_target_has_zero_model_amplitude(self):
        scenes,evidence,prior,history=fixture()
        for m in evidence['model_reports']:
            for p in m['plans'].values():
                p['target_weights'][-1]=0.
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_zero_in_one_cross_validation_fold_rejects_that_plan(self):
        scenes,evidence,prior,history=fixture()
        evidence['model_reports'][0]['plans']['stay']['cv_fits'][1]['body_weights'][-1]=0.
        winner,audit=contact_scene_choice(scenes,evidence,prior,history)
        self.assertEqual(winner,'swap')
        self.assertFalse(audit['candidates']['stay']['all_models_and_folds_support_both_bodies'])

    def test_missing_cross_validation_fit_is_not_support(self):
        scenes,evidence,prior,history=fixture()
        for p in evidence['model_reports'][0]['plans'].values():p['cv_fits'].pop()
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_missing_or_failed_model_never_overrides_identity(self):
        for missing in (True,False):
            scenes,evidence,prior,history=fixture()
            if missing:evidence['model_reports'].pop()
            else:evidence['model_reports'][0]['status']='resource_limit'
            self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_duplicate_model_does_not_satisfy_six_models(self):
        scenes,evidence,prior,history=fixture()
        evidence['model_reports'][-1]=copy.deepcopy(evidence['model_reports'][0])
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_tied_identity_and_competing_component_stay_unresolved(self):
        scenes,evidence,prior,history=fixture();prior['swap']=prior['stay']
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])
        prior['swap']=2.
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history,competing=True)[0])

    def test_invalid_coefficients_are_not_positive_evidence(self):
        for value in (-1.,float('nan'),1e-300):
            scenes,evidence,prior,history=fixture()
            for p in evidence['model_reports'][0]['plans'].values():p['target_weights'][0]=value
            self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_geometry_alias_uses_actual_representative_model(self):
        scenes,evidence,prior,history=fixture()
        evidence['geometry_groups']=[['selected'],['stay','swap']]
        for m in evidence['model_reports']:del m['plans']['swap']
        prior['swap']=.001
        self.assertEqual(contact_scene_choice(scenes,evidence,prior,history)[0],'swap')

    def test_zero_motion_seed_cannot_freeze_geometry_against_all_models(self):
        scenes,evidence,prior,history=fixture();prior['stay']=0.
        evidence['dominance']={'swap':[dict(background=b,template=t,other='stay',passes=True)
                                        for b,t in MODELS]}
        winner,audit=contact_scene_choice(scenes,evidence,prior,history)
        self.assertEqual(winner,'swap')
        self.assertEqual(audit['candidates']['stay']['dominated_by_independent_scenes'],['swap'])

    def test_partial_or_unsupported_geometric_winner_cannot_eliminate_supported_seed(self):
        for case in ('missing_model','disagreement','unsupported_body','merged_winner'):
            scenes,evidence,prior,history=fixture();prior['stay']=0.
            comparisons=[dict(background=b,template=t,other='stay',passes=True) for b,t in MODELS]
            evidence['dominance']={'swap':comparisons}
            if case=='missing_model':comparisons.pop()
            elif case=='disagreement':comparisons[0]['passes']=False
            elif case=='unsupported_body':
                evidence['model_reports'][0]['plans']['swap']['target_weights'][-1]=0.
            else:evidence['dominance']={'selected':comparisons}
            with self.subTest(case=case):
                self.assertEqual(contact_scene_choice(scenes,evidence,prior,history)[0],'stay')

    def test_finite_coefficients_with_overflowing_total_are_rejected(self):
        scenes,evidence,prior,history=fixture()
        smooth=next(m for m in evidence['model_reports'] if m['template']=='smooth')
        for p in smooth['plans'].values():p['target_weights']=[1e308]*4
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

    def test_other_parent_or_two_body_division_is_not_contact_repair(self):
        scenes,evidence,prior,history=fixture()
        for n in ('stay','swap'):scenes[n][1]['parent_index']=2
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])
        scenes,evidence,prior,history=fixture();scenes['selected'][0]['cells'].append({})
        self.assertIsNone(contact_scene_choice(scenes,evidence,prior,history)[0])

if __name__=='__main__':unittest.main()
