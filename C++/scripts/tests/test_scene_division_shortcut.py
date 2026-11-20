import copy,sys,unittest
import numpy as np
import hayes_tracking.scene_division as division
import hayes_tracking.scene_evidence as scorer
import hayes_tracking.scene_completion as completion
import test_scene_division as controls
import test_scene_evidence as image_controls

class ShortcutDivisionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  image_controls.SceneEvidenceTests.setUpClass();d=image_controls.SceneEvidenceTests
  cls.proof=scorer.compare_scenes(d.one_image,{'selected':[d.one],'division':d.inner},[],d.spacing,
      selected_name='selected',required_dominance=('division','selected'))
  assert cls.proof['status']=='ruled_out'
 def run_fixture(self,compare,second=False):
  p,c,o,s,k=controls.fixture()
  if second:
   q=copy.deepcopy(o[-1]);q['hypothesis_id']='pair2';q['cells'][0]['center_xyz'][0]+=.1;q['terms']['total']=.57;o.append(q)
  return division.review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],compare,controls.history)
 def test_valid_rejection_is_complete_and_never_claims_all_models_scored(self):
  selected,a=self.run_fixture(lambda *a,**kw:copy.deepcopy(self.proof))
  self.assertEqual(selected[0]['hypothesis_id'],'single');self.assertEqual(a['status'],'complete')
  r=a['reviews'][0]['alternatives'][0];self.assertTrue(r['logically_ruled_out']);self.assertFalse(r['eligible'])
  self.assertLess(len(r['image_evidence']['model_reports']),6);self.assertTrue(r['image_evidence']['omitted_models'])
  completion.require_completed_scene_evidence(a)
 def test_rejected_candidate_does_not_skip_later_supported_geometry(self):
  calls=[]
  def compare(*a,**kw):
   self.assertEqual(kw['required_dominance'],('division','selected'));calls.append(kw)
   return copy.deepcopy(self.proof) if len(calls)==1 else controls.evidence(*a,**kw)
  selected,a=self.run_fixture(compare,second=True)
  self.assertEqual(len(calls),2);self.assertEqual(selected[0]['hypothesis_id'],'pair2')
  self.assertEqual(len(a['reviews'][0]['alternatives'][1]['image_evidence']['model_reports']),6)
 def test_forged_rejection_cannot_silently_keep_mother(self):
  bad=copy.deepcopy(self.proof);bad['rejection_proof']['passes']=True
  with self.assertRaises(ValueError):self.run_fixture(lambda *a,**kw:bad)
 def test_failure_before_a_counterexample_remains_incomplete(self):
  _,a=self.run_fixture(lambda *a,**kw:dict(status='resource_limit',reason='test allocation'))
  self.assertEqual(a['status'],'incomplete')
  with self.assertRaises(RuntimeError):completion.require_completed_scene_evidence(a)

if __name__=='__main__':unittest.main()
