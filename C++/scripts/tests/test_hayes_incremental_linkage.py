from pathlib import Path
import sys,importlib.util,unittest
from copy import deepcopy
from unittest.mock import patch
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking import temporal_linkage as link
from hayes_tracking.temporal_timing import retime

def cell(i,x): return dict(cell_id=f'cell_{i:05}',center_xyz=[x,0.,0.],shape_matrix=np.eye(3).tolist(),parent_id=None)
def edge(f,a,b,kind='continuation'):return dict(from_frame=f-1,to_frame=f,from_cell_id=f'cell_{a:05}',to_cell_id=f'cell_{b:05}',kind=kind)
def affinity(lineage):
 return {new['frame']:dict(parents=[c['cell_id']for c in old['cells']],children=[c['cell_id']for c in new['cells']],values=[[dict(normalized_residual=.2,gain=1.,positive_correlation=.8)for c in new['cells']]for p in old['cells']])for old,new in zip(lineage['frames'][:-1],lineage['frames'][1:])}
def manifest(lineage):return dict(coordinate_system=dict(spacing_xyz=[1,1,1]),frames=[dict(frame=f['frame'],shape_zyx=[30,30,30])for f in lineage['frames']])
def run(lineage,policy='incremental'):
 return link.link_sequence(lineage,manifest(lineage),affinity(lineage),reference_policy=policy)

class IncrementalTests(unittest.TestCase):
 def basic(self):return dict(frames=[dict(frame=1,cells=[cell(1,0)]),dict(frame=2,cells=[cell(1,1)])],edges=[edge(2,1,1)])
 def test_large_appearance_change_does_not_erase_supported_identity(self):
  data=self.basic()
  with patch.object(link,'appearance_cost',return_value=100.):
   legacy=run(data,'legacy');incremental=run(data)
  self.assertEqual(legacy['edges'],[])
  self.assertEqual([e['kind']for e in incremental['edges']],['continuation'])
  self.assertEqual(incremental['frames'][1]['cells'][0]['cell_id'],'cell_00001')
  self.assertEqual(len(incremental['decisions'][0]['solver']['reference_events']),1)
 def test_supported_division_is_one_ownership_unit(self):
  data=self.basic();data['frames'][1]['cells']=[cell(2,-3),cell(3,3)];data['edges']=[edge(2,1,2,'division'),edge(2,1,3,'division')]
  with patch.object(link,'appearance_cost',return_value=100.):result=run(data)
  self.assertEqual([e['kind']for e in result['edges']],['division','division'])
 def test_removed_replaced_body_never_silently_drops_edge(self):
  data=self.basic();data['frames'][1]['cells'][0]['cell_id']='cell_00002'
  with self.assertRaisesRegex(ValueError,'stale'):run(data)
 def test_incomplete_division_fails_review(self):
  data=self.basic();data['edges'][0]['kind']='division'
  with self.assertRaisesRegex(ValueError,'incomplete'):run(data)
 def test_ambiguous_provenance_fails_review(self):
  data=self.basic();data['frames'][1]['cells']=[cell(1,1),cell(1,8)]
  with self.assertRaisesRegex(ValueError,'ambiguous'):run(data)
 def test_overlapping_reference_bodies_fail_review(self):
  data=self.basic();data['frames'][1]['cells'].append(cell(2,1.1))
  with self.assertRaisesRegex(ValueError,'geometrically feasible'):run(data)
 def test_geometry_change_is_not_accepted_against_stale_reference(self):
  data=self.basic();parents=[dict(data['frames'][0]['cells'][0],geometry_source_id='cell_00001')];children=[dict(data['frames'][1]['cells'][0],geometry_source_id='cell_00001',center_xyz=[5,0,0])]
  with self.assertRaisesRegex(ValueError,'geometry changed'):link.reference_events_for_frame(data,2,parents,children)
 def test_actual_upstream_image_evidence_can_change_wrong_baseline(self):
  data=dict(frames=[dict(frame=1,cells=[cell(1,0)]),dict(frame=2,cells=[cell(1,0)]),dict(frame=3,cells=[cell(2,-3),cell(3,3)])],edges=[edge(2,1,1),edge(3,1,2,'division'),edge(3,1,3,'division')])
  def score(v):return dict(cv_nll=v,folds=[dict(blocks=[dict(id=[i,0,0],weight=.25,nll=v)for i in range(4)])])
  fixed,evidence=retime(data,[dict(frame=2,parent='cell_00001',children=['cell_00002','cell_00003'],cells=[cell(2,-3),cell(3,3)],scores=dict(pair=score(.1),mother=score(1.)))])
  self.assertTrue(evidence[0]['applied'])
  result=run(fixed)
  self.assertEqual([e['kind']for e in result['edges']if e['to_frame']==2],['division','division'])
  self.assertEqual([e['kind']for e in result['edges']if e['to_frame']==3],['continuation','continuation'])

 def test_geometry_only_stage_keeps_unaffected_reference_edges(self):
  data=self.basic();geometry=deepcopy(data);geometry.pop('edges')
  restored=link.reference_after_body_merges(geometry,data,[])
  self.assertEqual(restored['edges'],data['edges'])
 def test_actual_merge_receipt_releases_whole_division_component(self):
  data=dict(frames=[dict(frame=1,cells=[cell(1,0),cell(4,20)]),dict(frame=2,cells=[cell(2,-3),cell(3,3),cell(4,20)])],edges=[edge(2,1,2,'division'),edge(2,1,3,'division'),edge(2,4,4)])
  geometry=deepcopy(data);geometry['frames'][1]['cells']=[cell(2,-3),cell(4,20)]
  with self.assertRaisesRegex(ValueError,'no accepted'):link.reference_after_body_merges(geometry,data,[])
  receipt=dict(frame=2,source_ids=['cell_00002','cell_00003'],merge=True,saddle=.01,registration_uncertainty=.1)
  restored=link.reference_after_body_merges(geometry,data,[receipt])
  self.assertEqual(restored['edges'],[edge(2,4,4)])
  self.assertEqual(len(restored['topology_evidence']['released_reference_edges']),2)

if __name__=='__main__':unittest.main()
