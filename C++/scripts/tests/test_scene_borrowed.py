import copy,unittest,numpy as np
from hayes_tracking.scene_borrowed import review_borrowed_geometry
from hayes_tracking.scene_evidence import MODELS,geometry_key

def body(name,x):return dict(cell_id=name,center_xyz=[float(x),10.,10.],shape_matrix=np.diag([4.,4.,4.]).tolist())
def option(name,pi,sources,cells,kind='continuation',prior=.2):return dict(hypothesis_id=name,parent_index=pi,source_indices=sources,cells=cells,kind=kind,terms=dict(total=.8,motion=prior,shape=0.,complexity=0.))
def fixture():
 p=[body('A',10),body('B',30)];c=[body('source0',10),body('source1',30)]
 s=[option('A_wrong',0,[0],[body('oldA',15)]),option('B_wrong',1,[1],[body('oldB',25)])]
 donor=option('pair_as_division',0,[0,1],[body('d0',10),body('d1',30)],'division')
 o=s+[donor,option('A_other_source',0,[1],[body('a',30)]),option('B_other_source',1,[0],[body('b',10)])]
 return p,c,o,s,dict(roi_extent_multiplier=2.,birth_cost=1.2,disappearance_cost=1.05)
def history(_):return dict(complete=True,separated=True)
def score(pi,sources,cells):
 motion=((cells[0]['center_xyz'][0]-[10,30][pi])/20)**2
 return dict(exact_full_roi=True,residual=.2,normalized_residual=.5,motion=motion,shape=0.,complexity=0.,total=.5+motion),dict(roi='synthetic exact-scoring contract fixture')
def evidence(image,plans,neighbors,spacing,**kwargs):
 groups={}
 for n,c in plans.items():groups.setdefault(geometry_key(c),[]).append(n)
 groups=[sorted(g) for g in groups.values()];representatives=[g[0] for g in groups];dom={}
 for name in representatives:
  dom[name]=[]
  for other in representatives:
   if other==name:continue
   for bi,(b,t) in enumerate(MODELS):
    dom[name].append(dict(other=other,background=b,template=t,passes=name!='selected' and bi==0,cv_improvement=.1 if bi==0 else -.01,paired_improvement=.1 if bi==0 else -.01))
 return dict(status='needs_review',geometry_groups=groups,dominance=dom,model_reports=[dict(background=b,template=t,status='scored',plans={n:dict(body_count=2,target_weights=[1.]*(2 if t=='mask' else 4),cv_fits=[dict(body_weights=[1.]*(2 if t=='mask' else 4)) for _ in range(2)]) for n in representatives}) for b,t in MODELS])
class BorrowedTests(unittest.TestCase):
 def test_outside_image_does_not_abort_scene_review(self):
  from hayes_tracking.scene_dropout import GeometryOutsideImage
  def outside(*args):
   raise GeometryOutsideImage("No image support")
  selected,generated,audit=self.run_review(scorer=outside)
  self.assertFalse(audit['changed'])
  self.assertEqual(generated,[])
  self.assertEqual([o['hypothesis_id'] for o in selected],['A_wrong','B_wrong'])
  self.assertTrue(audit['reviews'][0]['donors'][0]['outside_image_assignments'])

 def run_review(self,compare=evidence,history_fn=history,scorer=score,**kwargs):
  p,c,o,s,k=fixture();return review_borrowed_geometry(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],compare,history_fn,scorer,**kwargs)
 def test_reuses_complete_geometry_without_changing_identities_or_sources(self):
  new,generated,a=self.run_review();self.assertTrue(a['changed']);self.assertEqual(len(generated),4)
  self.assertEqual({o['parent_index']:o['cells'][0]['center_xyz'][0] for o in new},{0:10.,1:30.})
  self.assertEqual(sorted(i for o in new for i in o['source_indices']),[0,1]);self.assertTrue(all(o['kind']=='continuation' for o in new))
 def test_main_review_records_generated_candidates_for_downstream_resolution(self):
  from hayes_tracking.scene_assignment import review_assignment
  p,c,o,s,k=fixture();solver={'alternatives':[dict(hypothesis_id=x['hypothesis_id'],parent_index=x['parent_index'],source_indices=x['source_indices'],kind=x['kind'],cost=x['terms']['total'],selected=x in s) for x in o]}
  new,report=review_assignment(np.zeros((30,30,50)),p,c,o,s,solver,k,[1.,1.,1.],evidence,historical_separation=history,score_option=score)
  self.assertTrue(report['scene_review']['borrowed_geometry_review']['changed'])
  recorded={x['hypothesis_id']:x for x in report['alternatives']}
  for x in new:
   self.assertIn(x['hypothesis_id'],recorded);self.assertEqual(recorded[x['hypothesis_id']]['recorded_proposal'],x)
  self.assertTrue({x['hypothesis_id'] for x in new}<={x['hypothesis_id'] for x in o})
 def test_strong_support_for_old_geometry_prevents_change(self):
  def against(*a,**k):
   d=evidence(*a,**k)
   for x in d['dominance']['selected']:x['passes']=True
   return d
  self.assertFalse(self.run_review(compare=against)[2]['changed'])
 def test_positive_amplitudes_without_strong_image_improvement_are_not_enough(self):
  def weak(*a,**k):
   d=evidence(*a,**k)
   for ds in d['dominance'].values():
    for x in ds:x['passes']=False
   return d
  self.assertFalse(self.run_review(compare=weak)[2]['changed'])
 def test_unknown_history_prevents_relabeling_internal_peaks(self):self.assertFalse(self.run_review(history_fn=lambda _:dict(complete=True,separated=False))[2]['changed'])
 def test_all_models_and_folds_required(self):
  for case in ('model','full','fold'):
   def bad(*a,**k):
    d=evidence(*a,**k)
    if case=='model':d['model_reports'].pop()
    else:
     for n,p in d['model_reports'][0]['plans'].items():
      if n=='selected':continue
      if case=='full':p['target_weights'][0]=0.
      else:p['cv_fits'][1]['body_weights'][0]=0.
    return d
   self.assertFalse(self.run_review(compare=bad)[2]['changed'])
 def test_resource_failure_distinct_from_uninformative_image(self):
  for status in ('resource_limit','flat_image'):
   _,_,a=self.run_review(compare=lambda *a,**k:dict(status=status))
   self.assertFalse(a['changed']);self.assertEqual(a['status'],'incomplete' if status=='resource_limit' else 'complete')
 def test_complete_source_union_required(self):
  p,c,o,s,k=fixture();c.append(body('source2',14));s[0]['source_indices'].append(2)
  _,_,a=review_borrowed_geometry(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],evidence,history,score)
  self.assertFalse(a['changed']);self.assertEqual(a['reviews'],[])
 def test_nearest_source_tie_is_not_arbitrarily_broken(self):
  p,c,o,s,k=fixture();c[0]['center_xyz'][0]=20.
  _,_,a=review_borrowed_geometry(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],evidence,history,score)
  self.assertFalse(a['changed']);self.assertIsNone(a['reviews'][0]['donors'][0]['source_partition'])
 def test_identity_prior_tie_stays_unresolved(self):
  def tied(*a):
   t,d=score(*a);t['motion']=0.;return t,d
  self.assertFalse(self.run_review(scorer=tied)[2]['changed'])
 def test_fixed_geometry_cannot_be_changed_by_scorer(self):
  def mutation(pi,sources,cells):cells[0]['center_xyz'][0]+=1;return score(pi,sources,cells)
  with self.assertRaisesRegex(ValueError,'changed'):self.run_review(scorer=mutation)
 def test_previously_accepted_repairs_are_protected(self):self.assertFalse(self.run_review(protected_hypotheses=['A_wrong'])[2]['changed'])
 def test_input_order_invariant_and_no_mutation(self):
  p,c,o,s,k=fixture();before=copy.deepcopy((p,c,o,s,k));a,_,_=review_borrowed_geometry(np.zeros((30,30,50)),p,c,o,s,k,[1.,1.,1.],evidence,history,score)
  b,_,_=review_borrowed_geometry(np.zeros((30,30,50)),p,c,list(reversed(o)),list(reversed(s)),k,[1.,1.,1.],evidence,history,score)
  self.assertEqual({x['hypothesis_id'] for x in a},{x['hypothesis_id'] for x in b});self.assertEqual(before,(p,c,o,s,k))
if __name__=='__main__':unittest.main()
