from copy import deepcopy
import unittest
import numpy as np
import test_scene_shared_identity as fixtures
import test_scene_identity as original
from hayes_tracking.scene_shared_identity import review_shared_fixed_identities
from hayes_tracking.scene_evidence import geometry_key


class SharedPassTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.SharedFixedTests();self.fixture.setUp();self.f=self.fixture.f
        self.calls=[]
    def compare(self,*args,**kwargs):
        self.calls.append((args,kwargs));return self.fixture.proof()['image_evidence']
    def run_pass(self,**kw):
        return review_shared_fixed_identities(self.f.image,self.f.parents,self.f.candidates,
            self.f.scenes['selected'],self.f.settings,np.ones(3),kw.pop('compare',self.compare),
            kw.pop('history',lambda _:dict(complete=True,separated=True)),self.fixture.score,**kw)
    def test_single_source_two_body_case_enters_explicit_pass(self):
        chosen,generated,audit=self.run_pass()
        self.assertTrue(audit['changed']);self.assertEqual(audit['changed_count'],1)
        self.assertEqual(len(self.calls),1);self.assertTrue(generated)
        self.assertEqual(geometry_key([c for o in chosen for c in o['cells']]),geometry_key(self.f.div['cells']))
        self.assertEqual([i for o in chosen for i in o['source_indices']],[0])
        identity=audit['reviews'][0]['identity_evidence']
        self.assertIn('image_evidence_reference',identity['shared_identity_evidence'])
        self.assertNotIn('image_evidence',identity['shared_identity_evidence'])
        self.assertEqual([o['parent_index'] for o in chosen],[0,1])
    def test_same_owner_competing_deaths_remain_unresolved_and_fit_once(self):
        self.f.parents.append(original.body('c',19.))
        self.f.scenes['selected'].append(original.option('c_death',2,[],[],'disappearance'))
        before=deepcopy(self.f.scenes['selected'])
        chosen,generated,audit=self.run_pass()
        self.assertEqual(chosen,before);self.assertFalse(audit['changed']);self.assertTrue(generated)
        self.assertEqual(len(audit['competition_components']),1);self.assertEqual(len(self.calls),1)
        self.f.scenes['selected'].reverse()
        again,_,report=self.run_pass()
        self.assertEqual({o['hypothesis_id'] for o in chosen},{o['hypothesis_id'] for o in again})
        self.assertFalse(report['changed'])
    def test_same_death_claimed_by_two_owners_remains_unresolved(self):
        self.f.parents[1]['center_xyz'][0]=23.
        self.f.parents.append(original.body('c',38.))
        self.f.candidates.append(original.body('d1',38.))
        other=original.option('other_division',2,[1],[original.body('x',28.),original.body('y',38.)],'division',.03)
        self.f.scenes['selected'].append(other)
        self.f.image=np.pad(self.f.image,((0,0),(0,0),(0,30)))
        chosen,_,audit=self.run_pass()
        self.assertFalse(audit['changed']);self.assertEqual(len(audit['competition_components']),1)
        self.assertEqual(len(self.calls),2)
        self.assertEqual({o['hypothesis_id'] for o in chosen},{o['hypothesis_id'] for o in self.f.scenes['selected']})
    def test_protected_previously_verified_event_is_not_reinterpreted(self):
        chosen,generated,audit=self.run_pass(protected_hypotheses=[self.f.div['hypothesis_id']])
        self.assertFalse(audit['changed']);self.assertEqual(generated,[]);self.assertEqual(self.calls,[])
    def test_invalid_history_does_not_fall_back_to_ancestors(self):
        def forbidden(_):raise AssertionError('Conflicting direct history cannot fall back')
        _,generated,audit=self.run_pass(history=lambda _:dict(complete=False,separated=False),ancestral_separation=forbidden)
        self.assertEqual(generated,[]);self.assertFalse(audit['changed'])
    def test_different_ancestor_fallback_is_explicitly_recorded(self):
        called=[]
        def ancestor(ids):called.append(ids);return dict(complete=True,separated=True,ancestral_steps=['verified'])
        _,_,audit=self.run_pass(history=lambda _:dict(complete=True,separated=False),ancestral_separation=ancestor)
        self.assertEqual(len(called),1);self.assertTrue(audit['changed'])
        self.assertIn('direct_continuation_history',audit['reviews'][0]['history'])
    def test_failed_image_execution_cannot_become_partial_output(self):
        before=deepcopy(self.f.scenes['selected'])
        with self.assertRaises(RuntimeError):self.run_pass(compare=lambda *a,**k:dict(status='resource_limit'))
        self.assertEqual(self.f.scenes['selected'],before)


if __name__=='__main__':unittest.main()
