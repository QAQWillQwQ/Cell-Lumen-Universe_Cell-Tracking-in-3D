"""Checkpoint integrity and explicit boundary tests using a tiny fake detector."""
import argparse,copy,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import tifffile
import hayes_reviewed_baseline_runtime as driver

class ReviewedBaselineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT'))
        self.root=Path(self.tmp.name)
        self.seed=dict(frame=10,cells=[dict(cell_id='cell_00001',center_xyz=[1,1,1],
            shape_matrix=np.eye(3).tolist(),parent_id=None,event='initialization')])
        (self.root/'seed.json').write_text(json.dumps(self.seed))
        self.config=self.root/'config.yaml';self.config.write_text('{}\n')
        self.paths={f:self.root/f'SPIMA_t{f:03d}.tif' for f in (10,11)}
        for f,p in self.paths.items():tifffile.imwrite(p,np.full((3,4,5),f,dtype=np.uint16),photometric='minisblack')
        self.out=self.root/'result'
        for f,p in self.paths.items():
            d=self.out/'segmentation'/f'f{f:04d}';d.mkdir(parents=True)
            (d/'cells.csv').write_text('fake detector csv');(d/'native.log').write_text('fake detector log')
            driver.write(d/'parsed_receipt.json',dict(image_sha256=driver.rt.sha(p),config_sha256=driver.rt.sha(self.config),
                csv_sha256=driver.rt.sha(d/'cells.csv'),log_sha256=driver.rt.sha(d/'native.log')))
        self.args=argparse.Namespace(config=self.config,seed=self.root/'seed.json',input_dir=self.root,
            output=self.out,end=11,solver_seconds=120.,resume_budget_only=False)
        self.calls=0
    def tearDown(self):self.tmp.cleanup()
    def fake_track(self,volume,previous,candidates,frame,trace,settings,spacing,serial):
        self.calls+=1;current=copy.deepcopy(previous);current[0]['center_xyz'][0]+=1
        trace.emit(frame=frame,cell_id='cell_00001',kind='decision',hypothesis_id='test',
            previous=previous,proposed=[],accepted=current,cost_before=2.,cost_after=1.,terms={},
            decision='accepted',reason='Synthetic test only')
        return current,[dict(from_frame=10,to_frame=11,from_cell_id='cell_00001',to_cell_id='cell_00001',kind='continuation')],serial,None
    def run_driver(self):
        resources={k:self.config for k in ('binary','runtime','source_config')}
        section=dict(spacing_xyz=[1,1,4],optimization={})
        with patch.object(driver.rt,'load_config',return_value=({},section,resources)), \
             patch.object(driver.rt,'brightness_config',return_value={}), \
             patch.object(driver.rt,'discover_frames',return_value=self.paths), \
             patch.object(driver.rt,'read_native_csv',return_value=([],4.)), \
             patch.object(driver.rt,'track_frame',side_effect=self.fake_track), \
             patch.object(driver.rt,'solve_assignment'):
            driver.run(self.args)
    def test_resume_does_not_repeat_inference_or_change_boundary(self):
        self.run_driver();self.assertEqual(self.calls,1)
        before=driver.rt.sha(self.out/'events.jsonl');self.run_driver()
        self.assertEqual(self.calls,1);self.assertEqual(before,driver.rt.sha(self.out/'events.jsonl'))
        result=json.loads((self.out/'lineage.json').read_text())
        self.assertEqual(result['frames'][0]['cells'],self.seed['cells'])
        self.assertEqual(len(result['edges']),1)
    def test_changed_image_rejects_checkpoint(self):
        self.run_driver()
        tifffile.imwrite(self.paths[11],np.ones((3,4,5),dtype=np.uint16),photometric='minisblack')
        with self.assertRaisesRegex(ValueError,'Changed frame checkpoint'):self.run_driver()
    def test_budget_resume_is_explicit_and_cannot_change_driver(self):
        self.run_driver();self.args.solver_seconds=240.
        with self.assertRaisesRegex(ValueError,'Run inputs changed'):self.run_driver()
        self.args.resume_budget_only=True;self.run_driver();self.assertEqual(self.calls,1)
        old=json.loads((self.out/'run_inputs.json').read_text());old['runner_sha256']='different-code'
        driver.write(self.out/'run_inputs.json',old);self.args.solver_seconds=480.
        with self.assertRaisesRegex(ValueError,'Run inputs changed'):self.run_driver()
    def test_incomplete_stack_fails_before_tracking(self):
        tifffile.imwrite(self.paths[11],np.ones((4,5),dtype=np.uint16))
        with self.assertRaisesRegex(ValueError,'complete 3D stack'):self.run_driver()
        self.assertEqual(self.calls,0)
    def test_compact_trace_preserves_candidates_and_rejects_changed_policy_on_resume(self):
        self.args.trace_level='decisions'
        track=self.fake_track
        def with_events(volume,previous,candidates,frame,trace,settings,spacing,serial):
            for kind in ('perturb','hypothesis','pull_summary'):
                trace.emit(frame=frame,kind=kind,hypothesis_id='candidate',
                    previous=previous,proposed=previous,accepted=previous,
                    terms={'total':1.},decision='evaluated')
            return track(volume,previous,candidates,frame,trace,settings,spacing,serial)
        self.fake_track=with_events
        self.run_driver()
        events=[json.loads(line) for line in (self.out/'events.jsonl').read_text().splitlines()]
        self.assertNotIn('perturb',[e['kind'] for e in events])
        for kind in ('hypothesis','pull_summary','decision'):
            self.assertIn(kind,[e['kind'] for e in events])
        manifest=json.loads((self.out/'manifest.json').read_text())
        self.assertEqual(manifest['trace_scope'],'decisions')
        self.args.trace_level='full'
        with self.assertRaisesRegex(ValueError,'Run inputs changed'):self.run_driver()

if __name__=='__main__':unittest.main()
