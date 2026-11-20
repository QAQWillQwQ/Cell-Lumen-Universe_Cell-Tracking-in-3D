import copy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
from hayes_tracking.scene_evidence import MODELS
import hayes_tracking.temporal_timing as timing


def cell(cid,x):
    return dict(cell_id=cid,center_xyz=[x,10.,10.],shape_matrix=np.eye(3).tolist())

def score(nll):
    return dict(cv_nll=nll,folds=[dict(blocks=[dict(id=[i,0,0],weight=.25,nll=nll) for i in range(4)])])

class TimingReviewTests(unittest.TestCase):
    def setUp(self):
        self.lineage=dict(frames=[dict(frame=1,cells=[cell('p',10)]),dict(frame=2,cells=[cell('p',10)]),dict(frame=3,cells=[cell('a',8),cell('b',12)])],edges=[dict(from_frame=1,to_frame=2,from_cell_id='p',to_cell_id='p',kind='continuation')]+[dict(from_frame=2,to_frame=3,from_cell_id='p',to_cell_id=c,kind='division') for c in ('a','b')])
        self.case=dict(frame=2,parent='p',children=['a','b'],cells=[cell('a',8),cell('b',12)],scores=dict(pair=score(.5),mother=score(1.)))
        self.models=[dict(background=b,template=t,status='scored') for b,t in MODELS]
    def review(self,status='selected',winner='pair'):
        return dict(status=status,selected_name=winner,model_reports=copy.deepcopy(self.models))
    def test_legacy_event_policy_unchanged(self):
        out,decisions=timing.retime(self.lineage,[self.case])
        self.assertTrue(decisions[0]['applied'])
        self.assertEqual(out['temporal_timing']['accepted'][0]['frame'],2)
    def test_texture_advantage_cannot_override_spatial_ambiguity(self):
        case=dict(self.case,common_scene_evidence=self.review('needs_review','selected'))
        out,decisions=timing.retime(self.lineage,[case],require_scene_evidence=True)
        self.assertEqual(out['frames'],self.lineage['frames'])
        self.assertEqual(out['edges'],self.lineage['edges'])
        self.assertFalse(decisions[0]['applied'])
    def test_unanimous_current_image_can_still_move_division(self):
        case=dict(self.case,common_scene_evidence=self.review())
        out,decisions=timing.retime(self.lineage,[case],require_scene_evidence=True)
        self.assertTrue(decisions[0]['applied'])
        self.assertEqual([e['kind'] for e in out['edges'] if e['to_frame']==2],['division','division'])
    def test_missing_or_partial_evidence_never_certifies_event(self):
        with self.assertRaisesRegex(ValueError,'lacks its required'):
            timing.retime(self.lineage,[self.case],require_scene_evidence=True)
        r=self.review();r['model_reports'].pop()
        out,decisions=timing.retime(self.lineage,[dict(self.case,common_scene_evidence=r)],require_scene_evidence=True)
        self.assertFalse(decisions[0]['applied'])
        self.assertEqual(out['edges'],self.lineage['edges'])
    def test_resource_failure_blocks_stage_instead_of_silent_retention(self):
        r=self.review();r['model_reports'][0]['status']='resource_limit'
        with self.assertRaisesRegex(RuntimeError,'did not finish'):
            timing.retime(self.lineage,[dict(self.case,common_scene_evidence=r)],require_scene_evidence=True)
    def test_scene_comparison_contains_current_mother_and_exact_pair(self):
        frames={f['frame']:f['cells'] for f in self.lineage['frames']}
        image=np.zeros((20,20,20));calls=[]
        def compare(raw,plans,neighbors,spacing,**kwargs):
            self.assertIs(raw,image)
            self.assertEqual(plans['selected'],frames[2])
            self.assertEqual(plans['pair'],self.case['cells'])
            self.assertEqual(neighbors,[])
            return self.review()
        with patch('hayes_tracking.scene_evidence.compare_scenes',side_effect=compare) as mocked:
            out=timing.review_timing_case(self.case,frames,lambda f:image,[1,1,1])
        self.assertEqual(out['common_scene_evidence']['selected_name'],'pair')
        self.assertEqual(mocked.call_count,1)
if __name__=='__main__':unittest.main()
