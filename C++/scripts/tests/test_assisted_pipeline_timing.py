import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import assisted_pipeline_timing as telemetry


class TimingIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT'))
        self.root=Path(self.tmp.name);self.loc=self.root/'transitions/f0002';self.job=self.loc/'Pos'
    def tearDown(self):self.tmp.cleanup()
    def write(self,path,value):telemetry.write(path,value)
    def report(self,path,elapsed,rows,status='complete',**extra):
        self.write(path,dict(elapsed_seconds=elapsed,status=status,stages=[dict(stage=n,inclusive_seconds=i,exclusive_seconds=e,calls=1,failures=f) for n,i,e,f in rows],**extra))
    def fixture(self):
        self.write(self.job/'run_state.json',dict(status='complete',started_unix=100,completed_unix=112))
        self.report(self.job/'timing/timing_summary.json',12,[('whole_pipeline',12,1,0),('baseline_process',8,8,0),('joint',2,2,0)])
        self.report(self.job/'baseline/timing/timing_summary.json',7,[('baseline_total',7,1,0),('native_detection_process',3,3,0),('perturbation',2,1,0),('residual_score_full',1,1,0)])
    def test_child_process_replaces_wait_and_nested_residual_is_not_counted_twice(self):
        self.fixture();value=telemetry.update(self.root,self.loc,'Pos',2)
        rows={r['key']:r for r in value['components']}
        self.assertAlmostEqual(sum(r['exclusive_seconds'] or 0 for r in rows.values()),12)
        self.assertEqual(rows['segmentation']['exclusive_seconds'],3)
        self.assertEqual(rows['perturbation']['inclusive_seconds'],2)
        self.assertEqual(rows['perturbation']['exclusive_seconds'],1)
        self.assertEqual(rows['residual_cost']['exclusive_seconds'],1)
        index=telemetry.read(self.root/'timing/index.json')
        self.assertNotIn('report_dir',index['frames'][0])
        self.assertNotIn('label',index['frames'][0]['components'][0])
    def test_failed_span_is_marked_failed_and_not_a_completed_frame(self):
        self.fixture();self.write(self.job/'run_state.json',dict(status='failed'))
        self.report(self.job/'timing/timing_summary.json',4,[('joint',4,4,1)],status='failed')
        value=telemetry.frame_timing(self.loc,'Pos',2)
        self.assertFalse(value['completed']);self.assertFalse(value['timing_complete'])
        self.assertEqual(next(r for r in value['components'] if r['key']=='multiframe_joint')['status'],'failed')
    def test_initial_frame_has_no_applicable_temporal_stage(self):
        self.fixture();self.write(self.job/'run_state.json',dict(status='complete',not_applicable_stages=list(telemetry.POST)))
        self.report(self.job/'timing/timing_summary.json',8,[('baseline_process',8,8,0)])
        row=next(r for r in telemetry.frame_timing(self.loc,'Pos',1)['components'] if r['key']=='multiframe_joint')
        self.assertEqual(row['status'],'not_applicable');self.assertIsNone(row['exclusive_seconds'])
    def test_live_projection_keeps_volume_as_owner_of_nested_image_model(self):
        self.write(self.job/'run_state.json',dict(status='running',stage='final_volume_review',started_unix=100))
        self.report(self.job/'timing/timing_live.json',5,[('final_volume_review',5,2,0),('scene_model',3,3,0)],status='running',generated_unix=105,active_details=[dict(stage='final_volume_review',elapsed_seconds=5),dict(stage='scene_model',elapsed_seconds=3)])
        value=telemetry.frame_timing(self.loc,'Pos',2,live=True,now=107)
        self.assertEqual(value['active_component'],'volume_review')
        self.assertEqual(value['current_stage'],'scene_model')
        self.assertEqual(value['current_stage_seconds'],5)
        self.assertAlmostEqual(sum(r['exclusive_seconds'] or 0 for r in value['components']),7)
    def test_telemetry_failure_is_observable_and_cannot_cancel_algorithm(self):
        with patch.object(telemetry,'update',side_effect=ValueError('index too big')):
            self.assertIsNone(telemetry.safe_update(self.root,self.loc,'Pos',2))
        self.assertIn('index too big',telemetry.read(self.root/'timing/warning.json')['message'])
    def test_human_wait_is_idempotent_and_automatic_has_no_human_wait(self):
        request=dict(request_id='r',created_unix=100)
        revision=dict(method='human',accepted_unix=130)
        telemetry.record_review(self.root,request,revision);telemetry.record_review(self.root,request,revision)
        telemetry.record_review(self.root,dict(request_id='auto',created_unix=0),dict(method='automatic',accepted_unix=900))
        self.assertEqual(telemetry.read(self.root/'timing/index.json')['review_wait_seconds'],30)

if __name__=='__main__':unittest.main()
