from copy import deepcopy
import unittest
from hayes_reviewed_boundary_runtime import exact_boundary_map,rename_graph,restore_boundary_reference
from hayes_tracking.endpoint_completion import validate_graph

def body(cid,x):return dict(cell_id=cid,parent_id=None,center_xyz=[x,0,0],shape_matrix=[[1,0,0],[0,1,0],[0,0,1]],event='initialization')
class BoundaryTests(unittest.TestCase):
    def test_reordered_seed_and_division_remain_one_graph(self):
        a,b=body('cell_00009',0),body('cell_00001',5)
        seed=[body('cell_00001',0),body('cell_00002',5)]
        child=body('cell_00010',1);child.update(parent_id='cell_00009',event='division')
        payload=dict(frames=[dict(frame=20,cells=[b,a]),dict(frame=21,cells=[b,child])],edges=[
            dict(from_frame=20,to_frame=21,from_cell_id='cell_00001',to_cell_id='cell_00001',kind='continuation'),
            dict(from_frame=20,to_frame=21,from_cell_id='cell_00009',to_cell_id='cell_00010',kind='division')])
        original=deepcopy(payload)
        mapping=exact_boundary_map(payload['frames'][0]['cells'],seed)
        result=rename_graph(payload,mapping);validate_graph(result)
        self.assertEqual(result['frames'][1]['cells'][1]['parent_id'],'cell_00001')
        self.assertEqual(result['edges'][0]['from_cell_id'],'cell_00002')
        self.assertEqual(payload,original)
        self.assertEqual(result['frames'][1]['cells'][1]['center_xyz'],child['center_xyz'])
    def test_moved_or_removed_anchor_requires_relink(self):
        seed=[body('cell_00001',0),body('cell_00002',5)]
        changed=deepcopy(seed);changed[0]['center_xyz'][0]=.01
        self.assertIsNone(exact_boundary_map(changed,seed))
        self.assertIsNone(exact_boundary_map(seed[:1],seed))
    def test_different_shape_cannot_reuse_graph_as_unchanged(self):
        seed=[body('cell_00001',0)];changed=deepcopy(seed)
        changed[0]['shape_matrix'][0][0]=2
        self.assertIsNone(exact_boundary_map(changed,seed))
    def test_changed_boundary_releases_only_its_first_transition(self):
        payload=dict(reference_policy='incremental',frames=[
            dict(frame=20,cells=[body('cell_00009',0)]),
            dict(frame=21,cells=[body('cell_00009',1)]),
            dict(frame=22,cells=[body('cell_00009',2)])],edges=[
            dict(from_frame=20,to_frame=21,from_cell_id='cell_00009',to_cell_id='cell_00009',kind='continuation'),
            dict(from_frame=21,to_frame=22,from_cell_id='cell_00009',to_cell_id='cell_00009',kind='continuation')])
        seed=dict(frame=20,cells=[body('cell_00001',.1)])
        original=deepcopy(payload)
        result=restore_boundary_reference(payload,seed,'verified-seed-digest')
        self.assertEqual(result['frames'][0]['cells'],seed['cells'])
        self.assertEqual(result['frames'][1:],payload['frames'][1:])
        self.assertEqual(result['edges'],payload['edges'][1:])
        self.assertEqual(result['topology_evidence']['released_reference_edges'],payload['edges'][:1])
        self.assertEqual(payload,original)

if __name__=='__main__':unittest.main()
