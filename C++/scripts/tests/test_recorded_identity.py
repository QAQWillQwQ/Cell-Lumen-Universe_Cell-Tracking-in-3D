import hashlib
import json
import unittest
from hayes_ownership_runtime import restore_identity

class RecordedIdentityTests(unittest.TestCase):
    def fixture(self):
        key=('owner','death',(0,(0,),0))
        item=dict(hypothesis_id='fixed_identity_'+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:20], parent_index=0,source_indices=[0],cost=0.4)
        body=dict(center_xyz=[1,2,3],shape_matrix=[[1,0,0],[0,2,0],[0,0,3]])
        record=dict(source_hypotheses=['owner','death'],assignment=dict(parent_index=0,source_indices=[0],center_xyz=[1,2,3],terms=dict(total=0.4)))
        events={'owner':dict(proposed=[body,dict(center_xyz=[4,5,6],shape_matrix=body['shape_matrix'])])}
        return item,record,events,[{'cell_id':'parent'}],[{'cell_id':'native'}]
    def test_exact_geometry(self):
        args=self.fixture(); cells=restore_identity(*args)
        self.assertEqual(cells[0]['shape_matrix'],args[2]['owner']['proposed'][0]['shape_matrix'])
        self.assertEqual(cells[0]['cell_id'],'parent')
    def test_missing_source_rejected(self):
        args=list(self.fixture());args[2]={}
        with self.assertRaises(ValueError):restore_identity(*args)
    def test_changed_score_rejected(self):
        args=self.fixture();args[0]['cost']=0.5
        with self.assertRaises(ValueError):restore_identity(*args)
    def test_changed_id_rejected(self):
        args=self.fixture();args[0]['hypothesis_id']+='bad'
        with self.assertRaises(ValueError):restore_identity(*args)
if __name__=='__main__':unittest.main()
