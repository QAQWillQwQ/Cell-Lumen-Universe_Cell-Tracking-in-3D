import unittest
from unittest.mock import patch
from copy import deepcopy
import numpy as np
from hayes_tracking.scene_ancestry import ancestral_basin_separation


def body(name,x,parent=None):
    return dict(cell_id=name,center_xyz=[x,5.,5.],shape_matrix=np.eye(3).tolist(),parent_id=parent)
def edge(a,b,kind):return dict(from_frame=1,from_cell_id=a,to_frame=2,to_cell_id=b,kind=kind)


class AncestorTests(unittest.TestCase):
    def setUp(self):
        self.a=body('A',5.);self.p=body('P',15.)
        self.b=body('B',14.,'P');self.c=body('C',16.,'P')
        self.lineage=dict(frames=[dict(frame=1,cells=[self.a,self.p]),dict(frame=2,cells=[self.a,self.b,self.c])],
            edges=[edge('A','A','continuation'),edge('P','B','division'),edge('P','C','division')])
        self.loads=[]
    def run_history(self,parents=None):
        def load(frame):self.loads.append(frame);return np.ones((20,20,20))
        with patch('hayes_joint.physical_evidence._saddle',return_value=.2):
            return ancestral_basin_separation(self.lineage,3,parents or [self.a,self.b],[0,1],np.ones(3),load)
    def test_new_daughter_and_different_lineage_use_distinct_earlier_bodies(self):
        out=self.run_history();self.assertTrue(out['separated']);self.assertEqual(self.loads,[1])
        self.assertEqual(out['frames'][0]['cell_ids'],['A','P'])
        self.assertTrue(out['ancestral_steps'][0][1]['complete_binary_division'])
    def test_same_mother_is_never_duplicated_into_two_historical_bodies(self):
        out=self.run_history([self.b,self.c]);self.assertFalse(out['separated']);self.assertEqual(self.loads,[])
        self.assertIn('same ancestor',out['reason'])
    def test_incomplete_binary_division_rejects_ancestor_claim(self):
        self.lineage['edges'].pop()
        out=self.run_history();self.assertFalse(out['complete']);self.assertEqual(self.loads,[])
    def test_sibling_parent_metadata_must_match_recorded_division(self):
        self.c['parent_id']='different'
        out=self.run_history();self.assertFalse(out['complete']);self.assertEqual(self.loads,[])
    def test_duplicate_incoming_history_is_rejected(self):
        self.lineage['edges'].append(edge('A','B','continuation'))
        out=self.run_history();self.assertFalse(out['complete']);self.assertEqual(self.loads,[])
    def test_geometry_mismatch_does_not_reuse_other_history(self):
        changed=deepcopy(self.b);changed['center_xyz'][0]+=.1
        out=self.run_history([self.a,changed]);self.assertFalse(out['complete']);self.assertEqual(self.loads,[])
    def test_future_observations_and_edges_are_not_used(self):
        self.lineage['frames'].append(dict(frame=3,cells=[body('future',0.)]))
        self.lineage['edges'] += [dict(from_frame=2,from_cell_id='B',to_frame=3,to_cell_id='future',kind='continuation'),dict(from_frame=2,from_cell_id='C',to_frame=3,to_cell_id='future',kind='continuation')]
        out=self.run_history();self.assertTrue(out['separated']);self.assertEqual(self.loads,[1])


if __name__=='__main__':unittest.main()
