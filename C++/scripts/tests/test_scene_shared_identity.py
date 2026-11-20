import json, hashlib, unittest
from copy import deepcopy
import numpy as np
import test_scene_identity as original_tests
from hayes_tracking.scene_evidence import MODELS, geometry_key
from hayes_tracking.scene_contact import is_independent_continuation_scene
import hayes_hierarchy_runtime as rt


class SharedFixedTests(unittest.TestCase):
    def setUp(self):
        self.f = original_tests.FixedGeometryIdentityTests();self.f.setUp()
        self.f.div['source_indices'] = [0]
        self.f.candidates = self.f.candidates[:1]
        self.f.scenes = {'selected': [self.f.div, self.f.death]}
        def score(pi, sources, cells):
            d=rt.Domain(self.f.image,self.f.parents[pi],self.f.candidates+self.f.div['cells'],self.f.settings,np.ones(3))
            return d.score(cells,exact=True),d.description
        self.score=score

    def proof(self):
        models=[]
        for background,template in MODELS:
            weights=[1.] * (2 if template=='mask' else 4)
            models.append(dict(status='scored',background=background,template=template,
                plans=dict(selected=dict(body_count=2,target_weights=weights,
                    cv_fits=[dict(body_weights=weights),dict(body_weights=weights)]))))
        return dict(parent_ids=['a','b'],source_indices=[0],
            geometry_sha256=hashlib.sha256(json.dumps(geometry_key(self.f.div['cells'])).encode()).hexdigest(),
            history=dict(complete=True,separated=True),
            image_evidence=dict(status='needs_review',geometry_groups=[['selected']],model_reports=models))

    def test_single_shared_source_keeps_geometry_and_both_established_identities(self):
        replacement,generated,audit=self.f.run_review(score=self.score,shared_identity_evidence=self.proof())
        self.assertEqual(audit['status'],'corrected')
        self.assertTrue(is_independent_continuation_scene(replacement))
        self.assertEqual([i for o in replacement for i in o['source_indices']],[0])
        self.assertEqual({o['parent_index'] for o in replacement},{0,1})
        self.assertTrue(all(o['kind']=='continuation' for o in replacement))
        self.assertEqual(geometry_key([c for o in replacement for c in o['cells']]),geometry_key(self.f.div['cells']))
        self.assertEqual(len(audit['equivalent_source_ledgers']),2)
        self.assertEqual(audit['lowest_prior_identity_group_count'],1)
        self.assertTrue(all(o['shared_observation']['source_indices']==[0] for o in generated))

    def test_no_history_or_incomplete_image_support_produces_no_shared_option(self):
        proofs=[None,self.proof(),self.proof(),self.proof()]
        proofs[1]['history']['separated']=False
        proofs[2]['image_evidence']['model_reports'].pop()
        proofs[3]['image_evidence']['model_reports'][0]['plans']['selected']['cv_fits'][0]['body_weights']=[1.,0.]
        for proof in proofs:
            replacement,generated,audit=self.f.run_review(score=self.score,shared_identity_evidence=proof)
            self.assertIsNone(replacement);self.assertEqual(generated,[])

    def test_evidence_must_bind_to_exact_parents_source_and_selected_geometry(self):
        for key,value in [('parent_ids',['a','other']),('source_indices',[1]),('geometry_sha256','wrong')]:
            proof=self.proof();proof[key]=value
            replacement,generated,_=self.f.run_review(score=self.score,shared_identity_evidence=proof)
            self.assertIsNone(replacement);self.assertEqual(generated,[])

    def test_true_division_plus_unrelated_far_death_is_retained(self):
        self.f.parents[1]['center_xyz']=[150.,10.,10.]
        self.f.image=np.pad(self.f.image,((0,0),(0,0),(0,140)))
        replacement,_,audit=self.f.run_review(score=self.score,shared_identity_evidence=self.proof())
        self.assertIsNone(replacement);self.assertEqual(audit['selected_name'],'selected')

    def test_true_biological_identity_tie_is_not_resolved_by_source_ledger(self):
        def score(pi,sources,cells):
            terms,d=self.score(pi,sources,cells);terms.update(motion=0.,shape=0.,complexity=0.);return terms,d
        replacement,_,audit=self.f.run_review(score=score,shared_identity_evidence=self.proof())
        self.assertIsNone(replacement);self.assertEqual(audit['lowest_prior_identity_group_count'],2)

    def test_competing_identity_region_cannot_be_resolved_pairwise(self):
        replacement,generated,_=self.f.run_review(score=self.score,shared_identity_evidence=self.proof(),competition_requires_review=True)
        self.assertIsNone(replacement);self.assertEqual(generated,[])


if __name__=='__main__':unittest.main()
