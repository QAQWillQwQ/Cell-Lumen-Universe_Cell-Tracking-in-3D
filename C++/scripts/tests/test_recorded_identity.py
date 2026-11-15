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
class ContactRecordTests(unittest.TestCase):
    def read(self, decision='evaluated', total=0.4):
        import tempfile
        from pathlib import Path
        from hayes_ownership_runtime import recorded_options, sha
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            body=dict(cell_id='seed', center_xyz=[1,2,3],shape_matrix=[[1,0,0],[0,1,0],[0,0,1]])
            event=dict(frame=2,hypothesis_id='shared_motion_seed',kind='contact_proposal',
                       decision=decision,proposed=[body],accepted=[body],terms=dict(exact_full_roi=True,total=total))
            (base/'events.jsonl').write_text(json.dumps(event)+'\n')
            (base/'detections.json').write_text(json.dumps(dict(cells=[body])))
            manifest=dict(events_file='events.jsonl',events_sha256=sha(base/'events.jsonl'),
                frames=[dict(frame=2,detections_path='detections.json',detection_sha256=sha(base/'detections.json'))])
            item=dict(hypothesis_id='shared_motion_seed',kind='continuation',parent_index=0,source_indices=[0],cost=0.4)
            h=dict(decisions=[dict(frame=2,solver=dict(alternatives=[item]),chosen_hypotheses=['shared_motion_seed'])],
                   frames=[dict(frame=1,cells=[body]),dict(frame=2,cells=[body])])
            return recorded_options(base,manifest,h,{2})
    def test_evaluated_contact_can_replay(self):
        self.assertEqual(self.read()[2]['options'][0]['cells'][0]['cell_id'],'seed')
    def test_rejected_contact_cannot_replay(self):
        with self.assertRaisesRegex(ValueError,'Missing recorded hypothesis'):self.read(decision='rejected')
    def test_contact_score_must_match(self):
        with self.assertRaisesRegex(ValueError,'score mismatch'):self.read(total=9)

if __name__=='__main__':unittest.main()
