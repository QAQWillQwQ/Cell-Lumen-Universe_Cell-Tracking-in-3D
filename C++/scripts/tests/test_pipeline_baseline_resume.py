"""Recovery must reuse a verified baseline only through the explicit option."""
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import run_cell_universe_pipeline as p


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.storage=Path(self.temp.name);self.root=self.storage/'batch';self.root.mkdir()
        self.loc=self.root/'Pos3';self.base=self.loc/'baseline';self.base.mkdir(parents=True)
        self.cpp=self.root/'frozen/C++';(self.cpp/'scripts').mkdir(parents=True)
        (self.cpp/'config').mkdir()
        self.profile=self.cpp/'config/profile.yaml';self.profile.write_text('profile: frozen\n')
        self.driver=self.cpp/'scripts/baseline.py';self.driver.write_text('# frozen algorithm\n')
        self.frames=[dict(frame=f,image_path=f'/external/f{f}.tif',image_sha256=str(f)) for f in (91,92,93)]
        self.job=dict(name='Pos3',start=91,end=93,delivery_dir=str(self.storage/'deliver'),
                      input_dir='/external',raw_images=[dict(frame=x['frame'],path=x['image_path'],sha256=x['image_sha256']) for x in self.frames])
        self.plan=dict(cpp_root=str(self.cpp),run_tag='test',jobs=[self.job],execution={},
                       baseline_profile='celluniverse://config/profile.yaml',baseline_runner='celluniverse://scripts/baseline.py',
                       final_profile='celluniverse://config/profile.yaml')
        self.dump(self.root/'plan.json',self.plan);self.dump(self.root/'source_receipt.json',dict(frozen=True))
        self.dump(self.loc/'run_state.json',dict(status='failed',stage='stopped_without_final_delivery'))
        self.dump(self.loc/'baseline_quality_gate.json',dict(original_failure='kept'))
        self.dump(self.base/'manifest.json',dict(status='complete',start=91,end=93,frames=self.frames,
            config_path=str(self.profile),config_sha256=p.sha(self.profile),driver_sha256=p.sha(self.driver),future_gt_reads=0,
            scene_review=dict(sources={str(self.driver):p.sha(self.driver)})))
        self.dump(self.base/'lineage.json',dict(frames=[dict(frame=f,cells=[]) for f in (91,92,93)]))
        (self.base/'events.jsonl').write_text('')
        (self.base/'timing').mkdir();self.dump(self.base/'timing/timing_summary.json',dict(original=True))
        (self.base/'timing/timing_events.jsonl').write_text('original timing\n')
        self.reseal()
        self.proof=dict(execution_failures=[],handled_rejections=[dict(frame=92)],evidence_bindings=[])
        self.patches=[patch.object(p,'EXPERIMENTS',self.storage),patch.object(p,'mounted'),
                      patch.object(p,'verify_snapshot'),patch.object(p,'verify_frozen_imports'),
                      patch.object(p,'audit_baseline_timing',return_value=self.proof)]
        for item in self.patches:item.start()

    def tearDown(self):
        for item in reversed(self.patches):item.stop()
        self.temp.cleanup()

    def dump(self,path,value):path.write_text(json.dumps(value))

    def reseal(self):
        seal=dict(status='complete')
        for name in ('manifest','lineage','events'):
            seal[name+'_sha256']=p.sha(self.base/(name+('.jsonl' if name=='events' else '.json')))
        self.dump(self.base/'prediction_seal.json',seal)

    def prepare(self):return p.prepare_baseline_resume(self.root,self.job,self.plan)

    def test_valid_resume_archives_state_and_preserves_baseline(self):
        before={q.relative_to(self.base):p.sha(q) for q in self.base.rglob('*') if q.is_file()}
        state=p.sha(self.loc/'run_state.json');gate=p.sha(self.loc/'baseline_quality_gate.json')
        attempt=self.prepare();receipt=json.loads((attempt/'recovery_receipt.json').read_text())
        self.assertFalse(receipt['baseline_recomputed']);self.assertEqual(receipt['frames'],[91,92,93])
        self.assertEqual(p.sha(attempt/'previous_run_state.json'),state)
        self.assertEqual(p.sha(attempt/'previous_baseline_quality_gate.json'),gate)
        self.assertEqual(p.sha(self.loc/'run_state.json'),state)
        self.assertEqual(before,{q.relative_to(self.base):p.sha(q) for q in self.base.rglob('*') if q.is_file()})
        p.verify_baseline_resume(self.root,attempt)

    def test_partial_or_wrong_range_is_blocked(self):
        self.dump(self.base/'lineage.json',dict(frames=[dict(frame=91,cells=[])]));self.reseal()
        with self.assertRaisesRegex(ValueError,'exact requested range'):self.prepare()

    def test_mutated_baseline_seal_is_blocked(self):
        (self.base/'events.jsonl').write_text('tampered')
        with self.assertRaisesRegex(ValueError,'seal differs'):self.prepare()

    def test_existing_downstream_is_blocked(self):
        (self.loc/'temporal').mkdir()
        with self.assertRaisesRegex(FileExistsError,'Downstream output'):self.prepare()

    def test_existing_delivery_is_blocked(self):
        folder=Path(self.job['delivery_dir']);folder.mkdir()
        (folder/'Pos3_f91_93_FullPipeline_NeedsReview_test.csv').write_text('user data')
        with self.assertRaises(FileExistsError):self.prepare()

    def test_running_job_is_blocked(self):
        self.dump(self.loc/'run_state.json',dict(status='running'))
        with self.assertRaisesRegex(ValueError,'failed, stopped'):self.prepare()

    def test_unhandled_failure_is_blocked(self):
        with patch.object(p,'audit_baseline_timing',return_value=dict(execution_failures=[dict(status='fit_failed')])):
            with self.assertRaisesRegex(RuntimeError,'unhandled failures'):self.prepare()

    def test_snapshot_failure_cannot_create_resume_attempt(self):
        with patch.object(p,'verify_snapshot',side_effect=ValueError('changed source')):
            with self.assertRaisesRegex(ValueError,'changed source'):self.prepare()
        self.assertFalse((self.loc/'resume_attempts').exists())

    def test_profile_mismatch_is_blocked(self):
        self.profile.write_text('different profile')
        with self.assertRaisesRegex(ValueError,'algorithm provenance'):self.prepare()

    def test_raw_input_mismatch_is_blocked(self):
        self.job['raw_images'][0]['sha256']='changed'
        with self.assertRaisesRegex(ValueError,'raw image binding'):self.prepare()

    def test_baseline_changed_after_validation_is_blocked(self):
        attempt=self.prepare();(self.base/'timing/timing_events.jsonl').write_text('changed timing')
        with self.assertRaisesRegex(ValueError,'baseline was modified'):p.verify_baseline_resume(self.root,attempt)

    def test_only_explicit_resume_skips_baseline_process(self):
        for resume in (False,True):
            attempt=self.loc/'test_attempt';attempt.mkdir(exist_ok=True)
            with patch.object(p,'prepare_baseline_resume',return_value=attempt) as prepare, \
                 patch.object(p,'verify_baseline_resume'),patch.object(p,'seal'), \
                 patch.object(p,'quality_gate',return_value={}),patch.object(p,'run_baseline_process') as baseline, \
                 patch.object(p,'run_downstream',side_effect=RuntimeError('downstream sentinel')) as downstream:
                with self.assertRaisesRegex(RuntimeError,'downstream sentinel'):
                    p.worker(self.root,'Pos3',resume_baseline=resume)
                self.assertEqual(prepare.call_count,int(resume))
                self.assertEqual(baseline.call_count,int(not resume))
                downstream.assert_called_once()

    def test_non_frozen_import_is_rejected(self):
        self.patches[3].stop()
        try:
            with self.assertRaisesRegex(ValueError,'non-frozen algorithm module'):
                p.verify_frozen_imports(self.cpp)
        finally:self.patches[3].start()


if __name__=='__main__':unittest.main()
