from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import hayes_hierarchy_runtime as rt
from hayes_tracking.scene_contact import contact_scene_choice, is_independent_continuation_scene
from hayes_tracking.scene_contact_proposals import shared_observation_hypotheses, shared_observation_supported, shared_observation_basis
from hayes_tracking.scene_evidence import compare_scenes


class Trace:
    def __init__(self):self.events=[]
    def emit(self,**event):self.events.append(deepcopy(event))


class SharedObservationTests(unittest.TestCase):
    def setUp(self):
        self.parents=[rt.geometry('left',[8.,12.,12.],np.eye(3)*4),
                      rt.geometry('right',[16.,12.,12.],np.eye(3)*9)]
        self.candidates=[rt.geometry('coarse',[13.,12.,12.],np.diag([81.,16.,16.]))]
        self.merge=dict(parent_index=0,source_indices=[0],cells=[self.candidates[0]],kind='continuation')
        self.death=dict(parent_index=1,source_indices=[],cells=[],kind='disappearance')
        self.settings=dict(step_fractions=[],roi_extent_multiplier=1.5,screen_voxels=300,
            extra_body_penalty=.03,motion_weight=.01,volume_weight=.01,minimum_axis=.5)
        z,y,x=np.mgrid[:25,:25,:25]
        self.volume=3.+40*np.exp(-((x-8)**2+(y-12)**2+(z-12)**2)/5.)+30*np.exp(-((x-16)**2+(y-12)**2+(z-12)**2)/9.)
        self.trace=Trace()
    def generate(self, runtime=rt, volume=None, existing_hypotheses=()):
        return shared_observation_hypotheses(runtime,self.volume if volume is None else volume,
            self.parents,self.candidates,self.merge,self.death,self.settings,np.ones(3),self.trace,11,
            existing_hypotheses=existing_hypotheses)

    def test_actual_voxel_fitting_preserves_two_identities_and_one_source_token(self):
        before=deepcopy((self.parents,self.candidates,self.merge,self.death))
        options=self.generate()
        self.assertEqual(len(options),4)
        self.assertEqual((self.parents,self.candidates,self.merge,self.death),before)
        self.assertEqual(len({o['hypothesis_id'] for o in options}),4)
        left=[o for o in options if o['parent_index']==0]
        right=[o for o in options if o['parent_index']==1]
        for a in left:
            for b in right:
                self.assertTrue(is_independent_continuation_scene([a,b]))
                self.assertEqual(a['source_indices']+b['source_indices'],[0])
                self.assertEqual(a['cells'][0]['cell_id'],'left')
                self.assertEqual(b['cells'][0]['cell_id'],'right')
                self.assertEqual(a['kind'],b['kind']);self.assertEqual(a['kind'],'continuation')
        for o in options:
            self.assertTrue(o['terms']['exact_full_roi'])
            self.assertTrue(np.isfinite(o['terms']['total']))
            self.assertNotIn('selected',o)

    def test_common_translation_uses_volume_centroid_and_preserves_relative_positions(self):
        received=[]
        def pull(domain,seeds,trace,frame,parent,hid,settings):
            received.append((parent['cell_id'],deepcopy(seeds[0])))
            return deepcopy(seeds),dict(total=.5)
        with patch.object(rt,'pull',side_effect=pull):options=self.generate()
        expected=(np.asarray(self.candidates[0]['center_xyz'])-
                  np.average(np.asarray([p['center_xyz'] for p in self.parents]),axis=0,weights=[8.,27.]))
        shifted=[]
        for pi,parent in enumerate(self.parents):
            own=[o for o in options if o['parent_index']==pi]
            self.assertEqual(own[0]['cells'][0]['center_xyz'],parent['center_xyz'])
            moved=np.asarray(own[1]['cells'][0]['center_xyz'])-parent['center_xyz']
            np.testing.assert_allclose(moved,expected)
            self.assertEqual(own[1]['cells'][0]['shape_matrix'],parent['shape_matrix'])
            shifted.append(own[1]['cells'][0]['center_xyz'])
        np.testing.assert_allclose(np.subtract(*shifted),np.subtract(self.parents[0]['center_xyz'],self.parents[1]['center_xyz']))

    def test_zero_translation_does_not_duplicate_seeds(self):
        self.parents[1]=rt.geometry('right',[16.,12.,12.],np.eye(3)*4)
        self.candidates[0]=rt.geometry('coarse',[12.,12.,12.],np.diag([81.,16.,16.]))
        self.merge['cells']=[self.candidates[0]]
        self.assertEqual(len(self.generate()),2)

    def test_real_tiny_translation_above_roundoff_is_still_proposed(self):
        self.parents[1]=rt.geometry('right',[16.,12.,12.],np.eye(3)*4)
        self.candidates[0]=rt.geometry('coarse',[12.+1e-8,12.,12.],np.diag([81.,16.,16.]))
        self.merge['cells']=[self.candidates[0]]
        with patch.object(rt,'pull',side_effect=lambda domain,seeds,*args:(deepcopy(seeds),dict(total=.5))):
            options=self.generate()
        self.assertEqual(len(options),4)
        moved=[o for o in options if o['parent_index']==0][1]['cells'][0]['center_xyz']
        self.assertGreater(moved[0],8.)
        self.assertAlmostEqual(moved[0]-8.,1e-8,places=13)

    def test_separated_body_does_not_get_synthetic_observation(self):
        self.parents[1]=rt.geometry('far',[100.,100.,100.],np.eye(3)*4)
        self.assertFalse(shared_observation_supported(self.parents,self.candidates,self.merge,self.death))
        with patch.object(rt,'pull') as pull:self.assertEqual(self.generate(),[])
        pull.assert_not_called()

    def competing_option(self):
        self.candidates=[deepcopy(self.parents[0])]
        self.candidates[0]['cell_id']='small_detection'
        self.merge['cells']=[self.candidates[0]]
        domain=rt.Domain(self.volume,self.parents[1],self.candidates+self.parents,self.settings,np.ones(3))
        return dict(parent_index=1,source_indices=[0],cells=[deepcopy(self.candidates[0])],
            kind='continuation',hypothesis_id='scored_competitor',
            terms=domain.score([self.candidates[0]],exact=True))

    def test_missing_native_body_can_request_review_from_scored_competition(self):
        competitor=self.competing_option()
        self.assertFalse(shared_observation_supported(self.parents,self.candidates,self.merge,self.death))
        basis=shared_observation_basis(self.parents,self.candidates,self.merge,self.death,
            existing_hypotheses=[competitor])
        self.assertEqual(basis['reason'],'scored_existing_identity_competes_for_same_observation')
        self.assertGreater(basis['contact_values'][1],1.)
        options=self.generate(existing_hypotheses=[competitor])
        self.assertEqual({o['parent_index'] for o in options},{0,1})
        for i in (0,1):
            own=[o for o in options if o['parent_index']==i]
            self.assertTrue(any(o['terms']['foreground_level']>o['terms']['background_level'] for o in own))
        for left in (o for o in options if o['parent_index']==0):
            for right in (o for o in options if o['parent_index']==1):
                self.assertTrue(is_independent_continuation_scene([left,right]))
                self.assertEqual(left['source_indices']+right['source_indices'],[0])
                self.assertEqual(left['shared_observation']['review_trigger'],basis)

    def test_missing_native_trigger_requires_existing_full_support_image_fit(self):
        competitor=self.competing_option()
        for field,value in [('exact_full_roi',False),('normalized_residual',1.),
                            ('foreground_level',competitor['terms']['background_level']),('total',float('nan'))]:
            changed=deepcopy(competitor);changed['terms'][field]=value
            self.assertIsNone(shared_observation_basis(self.parents,self.candidates,self.merge,self.death,
                existing_hypotheses=[changed]))
        for field,value in [('parent_index',0),('source_indices',[1]),('kind','division'),
                            ('shared_observation',{'group_id':'recursive'})]:
            changed=deepcopy(competitor);changed[field]=value
            self.assertIsNone(shared_observation_basis(self.parents,self.candidates,self.merge,self.death,
                existing_hypotheses=[changed]))

    def test_wrong_event_or_same_parent_is_not_shared_contact(self):
        for key,value in [('kind','continuation'),('parent_index',0)]:
            original=deepcopy(self.death);self.death[key]=value
            self.assertEqual(self.generate(),[])
            self.death=original
        self.merge['source_indices']=[0,0]
        self.assertEqual(self.generate(),[])

    def test_invalid_seed_is_logged_and_never_scored(self):
        domain=SimpleNamespace(valid=lambda cells:False)
        with patch.object(rt,'Domain',return_value=domain),patch.object(rt,'pull') as pull:
            self.assertEqual(self.generate(),[])
        pull.assert_not_called()
        self.assertEqual(len(self.trace.events),4)
        self.assertTrue(all(e['kind']=='contact_proposal' and e['decision']=='rejected' for e in self.trace.events))

    def test_valid_and_invalid_seeds_do_not_mix_ownership(self):
        def domain(*args,**kwargs):return SimpleNamespace(valid=lambda cells:cells[0]['center_xyz'][0]>10.)
        def pull(domain,seeds,*args):return deepcopy(seeds),dict(total=.5)
        with patch.object(rt,'Domain',side_effect=domain),patch.object(rt,'pull',side_effect=pull):
            options=self.generate()
        self.assertTrue(options);self.assertTrue(all(o['parent_index']==1 for o in options))
        self.assertTrue(all(o['source_indices']==[] for o in options))
        self.assertFalse(is_independent_continuation_scene(options[:2]))

    def test_blank_image_or_unconfirmed_history_cannot_accept_a_proposal(self):
        options=self.generate()
        pair=[next(o for o in options if o['parent_index']==i) for i in (0,1)]
        scenes={'selected':[self.merge,self.death],'pair':pair}
        image=np.zeros_like(self.volume)
        evidence=compare_scenes(image,{name:[c for o in s for c in o['cells']] for name,s in scenes.items()},[],np.ones(3))
        history=dict(complete=True,separated=True)
        self.assertIsNone(contact_scene_choice(scenes,evidence,{'selected':1.,'pair':.01},history)[0])
        evidence=compare_scenes(self.volume,{name:[c for o in s for c in o['cells']] for name,s in scenes.items()},[],np.ones(3))
        self.assertIsNone(contact_scene_choice(scenes,evidence,{'selected':1.,'pair':.01},dict(complete=True,separated=False))[0])

    def test_isolated_pull_cannot_discard_motion_prediction_before_joint_fit(self):
        def captured_by_neighbor(domain,seeds,*args):
            shifted=deepcopy(seeds)
            shifted[0]['center_xyz'][0]+=1.
            return shifted,domain.score(shifted,exact=True)
        with patch.object(rt,'pull',side_effect=captured_by_neighbor):
            options=self.generate()
        self.assertEqual(len(options),8)
        raw=[o for o in options if o['hypothesis_id'].endswith('_motion_seed')]
        self.assertEqual(len(raw),4)
        for pi,parent in enumerate(self.parents):
            own=[o for o in raw if o['parent_index']==pi]
            self.assertTrue(any(o['cells'][0]['center_xyz']==parent['center_xyz'] for o in own))
        self.assertTrue(all(o['terms']['exact_full_roi'] for o in raw))
        recorded=[e for e in self.trace.events if e['kind']=='contact_proposal']
        self.assertEqual(len(recorded),4)
        self.assertTrue(all(e['decision']=='evaluated' for e in recorded))

if __name__=='__main__':unittest.main()
