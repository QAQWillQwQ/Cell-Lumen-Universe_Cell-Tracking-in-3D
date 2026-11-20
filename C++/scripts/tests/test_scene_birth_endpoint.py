import unittest,sys
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import numpy as np
from hayes_tracking.scene_persistence import historical_basin_separation,persistent_scene_choice
from hayes_tracking.scene_evidence import MODELS

def body(cid,x):return dict(cell_id=cid,center_xyz=[float(x),0.,0.],shape_matrix=np.eye(3).tolist())
def fixture():
 mother=body('mother',0);left=dict(body('left',-3),parent_id='mother');right=dict(body('right',3),parent_id='mother')
 lineage=dict(frames=[dict(frame=0,cells=[mother]),dict(frame=1,cells=[left,right])],edges=[dict(from_frame=0,from_cell_id='mother',to_frame=1,to_cell_id=c,kind='division') for c in ('left','right')])
 return lineage,lineage['frames'][1]['cells']
def current_evidence():
 def opt(kind,parent,n=1):return dict(kind=kind,parent_index=parent,cells=[{}]*n,source_indices=[parent] if n else [])
 scenes={'selected':[opt('merge_correction',0),opt('disappearance',1,0)],'independent':[opt('continuation',0),opt('continuation',1)]}
 e=dict(status='needs_review',geometry_groups=[['selected'],['independent']],model_reports=[],dominance={'independent':[]})
 for b,t in MODELS:
  n=2 if t=='mask' else 4
  e['model_reports'].append(dict(background=b,template=t,status='scored',plans={'independent':dict(body_count=2,target_weights=[1.]*n,cv_fits=[dict(body_weights=[1.]*n),dict(body_weights=[1.]*n)])}))
  e['dominance']['independent'].append(dict(background=b,template=t,other='selected',cv_improvement=.02,paired_improvement=.02,passes=True))
 return scenes,e,{'independent':.1},dict(complete=True,separated=True,observed_division_endpoint_used=True)
class BirthEndpointTests(unittest.TestCase):
 def run_history(self,lin,parents,value=.3,enabled=True):
  reads=[]
  with patch('hayes_joint.physical_evidence._saddle',return_value=value):
   audit=historical_basin_separation(lin,2,parents,[0,1],[1,1,1],lambda f:reads.append(f) or np.ones((2,2,2)),observed_division_endpoints=enabled)
  return audit,reads
 def test_default_same_mother_remains_disabled(self):
  a,reads=self.run_history(*fixture(),enabled=False);self.assertFalse(a['separated']);self.assertEqual(reads,[])
 def test_actual_birth_image_only_not_duplicated_mother(self):
  lin,parents=fixture();old=deepcopy(lin);a,reads=self.run_history(lin,parents)
  self.assertTrue(a['separated']);self.assertTrue(a['observed_division_endpoint_used']);self.assertEqual(reads,[1]);self.assertTrue(a['frames'][0]['common_parent']);self.assertEqual(a['frames'][0]['cell_ids'],['left','right']);self.assertEqual(lin,old)
 def test_no_dark_valley_stops_before_shared_mother(self):
  a,reads=self.run_history(*fixture(),value=0.);self.assertFalse(a['separated']);self.assertEqual(reads,[1]);self.assertFalse(a['observed_division_endpoint_used'])
 def test_nonfinite_basin_is_incomplete(self):
  a,_=self.run_history(*fixture(),value=float('nan'));self.assertFalse(a['complete']);self.assertFalse(a['separated'])
 def test_missing_fake_mixed_nonadjacent_binary_records_fail_before_pixels(self):
  for mode in ('missing_edge','missing_child','fake_parent','mixed','gap','missing_mother','extra_child','continuation_relabel'):
   lin,parents=fixture()
   if mode=='missing_edge':lin['edges'].pop()
   elif mode=='missing_child':lin['frames'][1]['cells'].pop();parents=deepcopy(fixture()[1])
   elif mode=='fake_parent':lin['frames'][1]['cells'][1]['parent_id']='not_mother'
   elif mode=='mixed':lin['edges'][1]['kind']='continuation'
   elif mode=='gap':lin['edges'][1]['from_frame']=-1
   elif mode=='missing_mother':lin['frames'][0]['cells']=[]
   elif mode=='extra_child':lin['edges'].append(dict(from_frame=0,from_cell_id='mother',to_frame=1,to_cell_id='third',kind='division'))
   elif mode=='continuation_relabel':
    for e in lin['edges']:e['kind']='continuation'
   with self.subTest(mode=mode):
    a,reads=self.run_history(lin,parents);self.assertFalse(a['separated']);self.assertEqual(reads,[])
 def test_duplicate_and_center_contained_shapes_not_independent(self):
  for mode in ('duplicate','same_center_different_shape','contained'):
   lin,parents=fixture()
   if mode=='duplicate':parents[1]['center_xyz']=deepcopy(parents[0]['center_xyz'])
   elif mode=='same_center_different_shape':parents[1]['center_xyz']=deepcopy(parents[0]['center_xyz']);parents[1]['shape_matrix']=(np.eye(3)*2).tolist()
   else:parents[1]['center_xyz']=[-2.5,0.,0.]
   a,reads=self.run_history(lin,parents);self.assertFalse(a['separated'],mode);self.assertEqual(reads,[])
 def test_explicit_boolean_only(self):
  lin,p=fixture()
  with self.assertRaises(ValueError):historical_basin_separation(lin,2,p,[0,1],[1,1,1],lambda f:None,observed_division_endpoints='true')
 def test_current_support_required_after_birth_witness(self):
  args=current_evidence();self.assertEqual(persistent_scene_choice(*args)[0],'independent')
  for mode in ('zero_full','zero_fold','missing_fold','missing_model','no_current_dominance'):
   scenes,e,p,h=current_evidence()
   if mode=='zero_full':e['model_reports'][0]['plans']['independent']['target_weights'][1]=0.
   elif mode=='zero_fold':e['model_reports'][0]['plans']['independent']['cv_fits'][1]['body_weights'][1]=0.
   elif mode=='missing_fold':e['model_reports'][0]['plans']['independent']['cv_fits'].pop()
   elif mode=='missing_model':e['model_reports'].pop()
   else:e['dominance']['independent'][0]['cv_improvement']=-.1
   self.assertIsNone(persistent_scene_choice(scenes,e,p,h)[0],mode)
 def test_valid_history_never_certifies_division_ancestry(self):
  a,_=self.run_history(*fixture());self.assertNotIn('division_verified',a);self.assertNotIn('ancestry_verified',a)
if __name__=='__main__':unittest.main()
