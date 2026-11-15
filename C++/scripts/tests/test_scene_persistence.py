import sys, unittest
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hayes_tracking.scene_persistence import persistent_scene_choice, historical_basin_separation
from hayes_tracking.scene_evidence import MODELS

def option(kind,pi,n=1):return dict(kind=kind,parent_index=pi,cells=[{}]*n,source_indices=[] if n==0 else [pi])
def body(cid):return dict(cell_id=cid,center_xyz=[0.,0.,0.],shape_matrix=np.eye(3).tolist())
class PersistenceTests(unittest.TestCase):
 def fixture(self):
  scenes={'selected':[option('merge_correction',0),option('disappearance',1,0)],'a':[option('continuation',0),option('continuation',1)],'b':[option('continuation',0),option('continuation',1)]}
  e=dict(status='needs_review',model_reports=[dict(background=b,template=t,status='scored') for b,t in MODELS],dominance={})
  for n in ['a','b']:e['dominance'][n]=[dict(background=b,template=t,other='selected',cv_improvement=.01,paired_improvement=.01,passes=i==0) for i,(b,t) in enumerate(MODELS)]
  return scenes,e,{'a':.1,'b':.2},dict(complete=True,separated=True)
 def test_lower_unique_structural_prior_resolves_geometry_choice(self):
  args=self.fixture();win,a=persistent_scene_choice(*args);self.assertEqual(win,'a');self.assertTrue(a['changed'])
 def test_missing_negative_model_no_full_pass_tie_history_and_competition_refuse(self):
  for mode in ['missing','negative','weak','tie','numeric_tie','history','competing','division']:
   scenes,e,p,h=self.fixture();kw={}
   if mode=='missing':e['model_reports'].pop()
   if mode=='negative':
    for x in e['dominance'].values():x[0]['cv_improvement']=-.01
   if mode=='weak':
    for x in e['dominance'].values():
     for v in x:v['passes']=False
   if mode=='tie':p['a']=p['b']
   if mode=='numeric_tie':p['a']=p['b']+1e-15
   if mode=='history':h['separated']=False
   if mode=='competing':kw['competing']=True
   if mode=='division':scenes['selected'][0]['cells']=[{},{}]
   self.assertIsNone(persistent_scene_choice(scenes,e,p,h,**kw)[0],mode)
 def history(self):
  init=[dict(body(c),initialization='human_reviewed_boundary') for c in ['a','b']]
  parents=[body(c) for c in ['a','b']]
  edges=[dict(from_frame=0,from_cell_id=c,to_frame=1,to_cell_id=c,kind='continuation') for c in ['a','b']]
  return dict(frames=[dict(frame=0,cells=init),dict(frame=1,cells=parents)],edges=edges),parents
 def test_history_walk_uses_prior_only_and_preserves_input(self):
  lin,parents=self.history();old=deepcopy(lin);reads=[]
  with patch('hayes_joint.physical_evidence._saddle',side_effect=lambda im,*a: float(im)):
   audit=historical_basin_separation(lin,2,parents,[0,1],[1,1,1],lambda f: reads.append(f) or (1-f))
  self.assertEqual(reads,[1,0]);self.assertTrue(audit['separated']);self.assertEqual(lin,old)
 def test_reviewed_contact_establishes_identity_without_claiming_a_valley(self):
  lin,parents=self.history()
  for record in lin['frames']: record['cells'][1]['center_xyz']=[0.,0.,2.]
  parents=lin['frames'][-1]['cells']
  with patch('hayes_joint.physical_evidence._saddle',return_value=0.):
   a=historical_basin_separation(lin,2,parents,[0,1],[1,1,1],lambda f:0)
  self.assertFalse(a['separated'])
  self.assertTrue(a['reviewed_independent_boundary'])
  self.assertEqual(a['reviewed_independent_initialization'],dict(frame=0,cell_ids=['a','b']))
 def test_identical_reviewed_geometry_is_not_two_independent_contact_regions(self):
  lin,parents=self.history()
  with patch('hayes_joint.physical_evidence._saddle',return_value=0.):
   a=historical_basin_separation(lin,2,parents,[0,1],[1,1,1],lambda f:0)
  self.assertFalse(a['separated']);self.assertFalse(a['reviewed_independent_boundary'])
 def test_missing_division_gap_branch_stale_parent_and_shared_source_stop(self):
  for mode in ['missing','division','gap','branch','stale','shared','missing_source']:
   lin,parents=self.history()
   if mode=='missing':lin['edges'].pop()
   if mode=='division':lin['edges'][0]['kind']='division'
   if mode=='gap':lin['edges'][0]['from_frame']=-1
   if mode=='branch':lin['edges'].append(dict(from_frame=0,from_cell_id='a',to_frame=1,to_cell_id='third',kind='continuation'))
   if mode=='stale':parents=deepcopy(parents);parents[0]['center_xyz']=[1,1,1]
   if mode=='shared':lin['edges'][1]['from_cell_id']='a'
   if mode=='missing_source':lin['frames'][0]['cells'].pop()
   with patch('hayes_joint.physical_evidence._saddle',return_value=1.):
    a=historical_basin_separation(lin,2,parents,[0,1],[1,1,1],lambda f:0)
   self.assertFalse(a['separated'],mode)
 def division_history(self):
  def edge(f,a,b,kind):return dict(from_frame=f,from_cell_id=a,to_frame=f+1,to_cell_id=b,kind=kind)
  f0=[body('a'),body('mother')]
  f1=[body('a'),dict(body('b'),parent_id='mother'),dict(body('sibling'),parent_id='mother')]
  f1[1]['center_xyz']=[0.,0.,4.]
  f2=deepcopy(f1)
  edges=[edge(0,'a','a','continuation'),edge(0,'mother','b','division'),edge(0,'mother','sibling','division')]
  edges += [edge(1,c['cell_id'],c['cell_id'],'continuation') for c in f1]
  return dict(frames=[dict(frame=0,cells=f0),dict(frame=1,cells=f1),dict(frame=2,cells=f2)],edges=edges),f2[:2]
 def test_observes_division_endpoint_without_substituting_mother(self):
  lin,parents=self.division_history();old=deepcopy(lin);reads=[]
  with patch('hayes_joint.physical_evidence._saddle',side_effect=lambda im,*a:float(im)):
   a=historical_basin_separation(lin,3,parents,[0,1],[1,1,1],lambda f:reads.append(f) or (2-f))
  self.assertEqual(reads,[2,1]);self.assertTrue(a['separated'])
  self.assertTrue(a['frames'][-1]['division_endpoint'])
  self.assertEqual(a['frames'][-1]['cell_ids'],['a','b']);self.assertEqual(lin,old)
 def test_unseparated_division_endpoint_stops_before_mother(self):
  lin,parents=self.division_history();reads=[]
  with patch('hayes_joint.physical_evidence._saddle',side_effect=lambda im,*a:float(im)):
   a=historical_basin_separation(lin,3,parents,[0,1],[1,1,1],lambda f:reads.append(f) or int(f==0))
  self.assertEqual(reads,[2,1]);self.assertFalse(a['separated'])
  self.assertIn('mother identities were not substituted',a['reason'])
 def test_division_endpoint_needs_complete_different_parent_links(self):
  for mode in ['missing_sibling','missing_child','bad_parent','mixed_edge','gap','missing_mother','shared_mother','immediate']:
   lin,parents=self.division_history();frame=3;reads=[]
   if mode=='missing_sibling':lin['edges'].pop(2)
   if mode=='missing_child':lin['frames'][1]['cells'].pop()
   if mode=='bad_parent':lin['frames'][1]['cells'][2]['parent_id']='other'
   if mode=='mixed_edge':lin['edges'][2]['kind']='continuation'
   if mode=='gap':lin['edges'][1]['from_frame']=-1
   if mode=='missing_mother':lin['frames'][0]['cells'].pop()
   if mode=='shared_mother':parents=lin['frames'][2]['cells'][1:]
   if mode=='immediate':
    lin['frames'].pop();lin['edges']=lin['edges'][:3];parents=lin['frames'][1]['cells'][:2];frame=2
   with patch('hayes_joint.physical_evidence._saddle',side_effect=lambda im,*a:float(im)):
    a=historical_basin_separation(lin,frame,parents,[0,1],[1,1,1],lambda f:reads.append(f) or int(f==1))
   self.assertFalse(a['separated'],mode);self.assertNotIn(1,reads,mode)
if __name__=='__main__':unittest.main()
