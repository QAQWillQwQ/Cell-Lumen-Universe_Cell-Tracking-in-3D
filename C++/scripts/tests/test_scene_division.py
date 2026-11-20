import copy,unittest,numpy as np
from hayes_tracking.scene_division import review_divisions
from hayes_tracking.scene_evidence import MODELS

def body(name,x,r=2.):return dict(cell_id=name,center_xyz=[x,10.,10.],shape_matrix=np.diag([r*r,4.,4.]).tolist())
def option(name,pi,sources,cells,kind='continuation',cost=.8,prior=.01):return dict(hypothesis_id=name,parent_index=pi,source_indices=sources,cells=cells,kind=kind,terms=dict(total=cost,motion=prior,shape=0.,complexity=.03 if kind=='division' else 0.))
def fixture():
 p=[body('mother',15,8),body('other',35)];c=[body('d0',10),body('d1',20),body('d2',35)]
 s=[option('single',0,[0,1],[body('single',15,8)],'merge_correction',.5),option('other',1,[2],[body('other',35)])]
 pair=option('pair',0,[0,1],[body('daughter0',10),body('daughter1',20)],'division',.55)
 return p,c,s+[pair],s,dict(roi_extent_multiplier=2.,disappearance_cost=1.05,birth_cost=1.2)
def evidence(image,plans,neighbors,spacing,**kwargs):
 return dict(status='selected',selected_name='division',geometry_groups=[['selected'],['division']],
   model_reports=[dict(background=b,template=t,status='scored',plans={'division':dict(body_count=2,target_weights=[1.]*(2 if t=='mask' else 4),cv_fits=[dict(body_weights=[1.]*(2 if t=='mask' else 4)) for _ in range(2)])}) for b,t in MODELS],
   dominance={'division':[dict(other='selected',background=b,template=t,passes=True) for b,t in MODELS]})
def history(_):return dict(complete=True,separated=True)
class DivisionTests(unittest.TestCase):
 def run_review(self,compare=evidence,history_fn=history,**kwargs):
  p,c,o,s,k=fixture();return review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],compare,history_fn,**kwargs)
 def test_main_review_invokes_division_and_preserves_ownership(self):
  from hayes_tracking.scene_assignment import review_assignment
  p,c,o,s,k=fixture()
  new,a=review_assignment(np.zeros((30,30,50)),p,c,o,s,{},k,[1.,1.,1.],evidence,historical_separation=history)
  self.assertEqual(new[0]['hypothesis_id'],'pair');self.assertTrue(a['scene_review']['division_review']['changed'])
  self.assertEqual(sorted(i for x in new for i in x['source_indices']),[0,1,2])
 def test_true_division_without_volume_flag(self):
  s,a=self.run_review();self.assertEqual(s[0]['hypothesis_id'],'pair');self.assertEqual(a['changed_count'],1)
 def test_early_single_body_double_peak_does_not_force_split(self):
  def ambiguous(*a,**k):
   r=evidence(*a,**k);r['status']='needs_review';r['dominance']['division'][0]['passes']=False;return r
  s,a=self.run_review(compare=ambiguous);self.assertFalse(a['changed']);self.assertEqual(s[0]['hypothesis_id'],'single')
 def test_all_models_and_both_folds_need_positive_body_support(self):
  for case in ('missing_model','missing_fold','zero_full','zero_fold','failed_gate'):
   def fail(*a,**k):
    r=evidence(*a,**k);p=r['model_reports'][0]['plans']['division']
    if case=='missing_model':r['model_reports'].pop()
    elif case=='missing_fold':p['cv_fits'].pop()
    elif case=='zero_full':p['target_weights'][0]=0.
    elif case=='zero_fold':p['cv_fits'][1]['body_weights'][0]=0.
    else:r['dominance']['division'][1]['passes']=False
    return r
   with self.subTest(case=case):self.assertFalse(self.run_review(compare=fail)[1]['changed'])
 def test_resource_failure_is_explicitly_incomplete(self):
  s,a=self.run_review(compare=lambda *a,**k:dict(status='resource_limit',reason='memory'))
  self.assertFalse(a['changed']);self.assertEqual(a['status'],'incomplete');self.assertEqual(a['reviews'][0]['status'],'incomplete')
 def test_completed_but_uninformative_observation_is_not_execution_failure(self):
  for status in ('flat_image','insufficient_blocks','outside_image'):
   _,a=self.run_review(compare=lambda *a,**k:dict(status=status))
   self.assertFalse(a['changed']);self.assertEqual(a['status'],'complete');self.assertEqual(a['reviews'][0]['status'],'needs_review')
 def test_independent_old_identity_is_not_renamed_as_daughter(self):
  p,c,o,s,k=fixture();s[1]['terms']['motion']=.9
  o +=[option('old_A',0,[0],[body('A',10)]),option('old_B',1,[1],[body('B',20)])]
  def forbidden(*a,**k):raise AssertionError('Must resolve independent identities before division')
  new,a=review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],forbidden,history)
  self.assertFalse(a['changed']);self.assertTrue(a['reviews'][0]['independent_identity_claims'][0]['established'])
 def test_unknown_independent_history_cannot_fabricate_division(self):
  p,c,o,s,k=fixture();s[1]['terms']['motion']=.9;o +=[option('old_A',0,[0],[body('A',10)]),option('old_B',1,[1],[body('B',20)])]
  _,a=review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],evidence,lambda _:dict(complete=False))
  self.assertFalse(a['changed'])
 def test_wrong_sources_and_infeasible_daughters_are_not_compared(self):
  for case in ('sources','geometry'):
   p,c,o,s,k=fixture()
   if case=='sources':o[-1]['source_indices']=[0]
   else:o[-1]['cells'][0]['center_xyz']=[35,10,10]
   def forbidden(*a,**k):raise AssertionError('invalid plan')
   _,a=review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],forbidden,history);self.assertFalse(a['changed'])
 def test_supported_shape_variants_use_same_k_cost_and_ties_stay_unresolved(self):
  p,c,o,s,k=fixture();q=copy.deepcopy(o[-1]);q['hypothesis_id']='pair2';q['cells'][0]['center_xyz'][0]+=.1;q['terms']['total']=.54;o.append(q)
  new,a=review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],evidence,history);self.assertEqual(new[0]['hypothesis_id'],'pair2')
  q['terms']['total']=.55;new,a=review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],evidence,history);self.assertFalse(a['changed'])
 def test_prior_accepted_repair_is_protected(self):self.assertFalse(self.run_review(protected_hypotheses=['single'])[1]['changed'])
 def test_no_mutation(self):
  p,c,o,s,k=fixture();original=copy.deepcopy((p,c,o,s,k));review_divisions(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],evidence,history);self.assertEqual(original,(p,c,o,s,k))
if __name__=='__main__':unittest.main()
