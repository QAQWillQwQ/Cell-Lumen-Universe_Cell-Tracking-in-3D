import unittest,sys,tempfile,os
from pathlib import Path
from copy import deepcopy
from hayes_temporal_runtime import write_json,sha,canonical,digest_bytes
from hayes_replay_body_evidence import load_body_evidence

class BodyEvidenceReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT'))
        self.root=Path(self.temp.name)
        self.before=dict(cell_id='source_8',center_xyz=[1,2,3],shape_matrix=[[2,0,0],[0,2,0],[0,0,2]])
        self.input=dict(frames=[dict(frame=12,cells=[self.before])])
        write_json(self.root/'ownership/lineage.json',self.input)
        self.output=deepcopy(self.input)
        self.output['frames'][0]['cells'][0].update(cell_id='final_2',presence_source_id='source_8')
        write_json(self.root/'evidence/lineage.json',self.output)
        scores=[dict(frame=12,cell_id='source_8',status='scored',conditional_log_evidence=4.)]
        self.score_path=self.root/'evidence/stages/body/f0012.json'
        write_json(self.score_path,dict(result=scores,result_sha256=digest_bytes(canonical(scores))))
        self.seal=dict(status='complete',lineage_sha256=sha(self.root/'evidence/lineage.json'),
            stamp=dict(tracked_lineage_sha256=sha(self.root/'ownership/lineage.json')),
            stage_hashes={'body/f0012.json':sha(self.score_path)},removed_observations=[])
        self.save_seal()
    def save_seal(self):write_json(self.root/'evidence/prediction_seal.json',self.seal)
    def tearDown(self):self.temp.cleanup()
    def test_renamed_identity_keeps_exact_body_score(self):
        mapped,removed=load_body_evidence(self.root)
        self.assertEqual(mapped[12,'final_2']['input_cell']['cell_id'],'source_8')
        self.assertEqual(mapped[12,'final_2']['score']['conditional_log_evidence'],4.)
        self.assertEqual(removed,[])
    def test_changed_geometry_cannot_borrow_score(self):
        self.output['frames'][0]['cells'][0]['center_xyz'][0]=10
        write_json(self.root/'evidence/lineage.json',self.output)
        self.seal['lineage_sha256']=sha(self.root/'evidence/lineage.json');self.save_seal()
        with self.assertRaisesRegex(ValueError,'different geometry'):load_body_evidence(self.root)
    def test_altered_score_cannot_be_replayed(self):
        self.score_path.write_text('{}')
        with self.assertRaisesRegex(ValueError,'score changed'):load_body_evidence(self.root)
    def test_removed_endpoint_keeps_input_body(self):
        self.output['frames'][0]['cells']=[]
        write_json(self.root/'evidence/lineage.json',self.output)
        self.seal.update(lineage_sha256=sha(self.root/'evidence/lineage.json'),removed_observations=[[12,'source_8']])
        self.save_seal()
        mapped,removed=load_body_evidence(self.root)
        self.assertEqual(mapped,{})
        self.assertEqual(removed[0]['input_cell'],self.before)

if __name__=='__main__':unittest.main()
