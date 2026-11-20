"""Timing accounting stays independent of algorithm decisions and retries."""
import json,os,tempfile,unittest
from pathlib import Path

from hayes_tracking import run_timing as timing

class Clock:
    def __init__(self):self.t=0.
    def __call__(self):return self.t
    def advance(self,s):self.t+=s

class TimingFixture:
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT'))
        self.root=Path(self.tmp.name);self.clock=Clock()
    def tearDown(self):self.tmp.cleanup()
    def recorder(self):return timing.Recorder(self.root,clock=self.clock,console=False)
    def events(self):return [json.loads(s) for s in (self.root/'timing_events.jsonl').read_text().splitlines()]

class TimingTests(TimingFixture, unittest.TestCase):
    def test_live_projection_accounts_nested_spans_without_double_counting(self):
        with self.recorder() as rec,timing.activate(rec):
            with timing.span('tracking_frame',frame=2):
                self.clock.advance(1)
                with timing.span('perturbation'):
                    self.clock.advance(2)
                    with timing.span('residual_score_full',events=False):
                        self.clock.advance(3);rec._live_snapshot(force=True)
                        value=json.loads((self.root/'timing_live.json').read_text())
                        rows={r['stage']:r for r in value['stages']}
                        self.assertEqual(sum(r['exclusive_seconds'] for r in rows.values()),6)
                        self.assertEqual(rows['perturbation']['inclusive_seconds'],5)
                        self.assertEqual(rows['perturbation']['exclusive_seconds'],2)
                        self.assertEqual(rows['residual_score_full']['exclusive_seconds'],3)
                        before=(self.root/'timing_live.json').read_bytes()
                        with timing.span('score_detail',events=False):pass
                        self.assertEqual((self.root/'timing_live.json').read_bytes(),before)

    def test_long_native_post_stage_publishes_without_waiting_for_next_span(self):
        with self.recorder() as rec,timing.activate(rec):
            with timing.span('whole_pipeline'):
                for stage in ('baseline_process','joint','final_volume_review','csv_export_validation'):
                    with timing.span(stage):
                        value=json.loads((self.root/'timing_live.json').read_text())
                        self.assertEqual(value['active_details'][-1]['stage'],stage)

    def test_live_activity_restores_outer_stage_without_per_candidate_writes(self):
        with self.recorder() as rec,timing.activate(rec):
            with timing.span('tracking_frame',frame=83):
                path=self.root/'live_activity.json'
                tracking=path.read_bytes()
                self.assertEqual(json.loads(tracking)['stage'],'tracking_frame')
                with timing.span('perturbation',cell_id='a'):
                    with timing.span('residual_score_full',events=False):
                        self.assertEqual(path.read_bytes(),tracking)
                with timing.span('initial_assignment'):
                    self.assertEqual(json.loads(path.read_text())['stage'],'initial_assignment')
                restored=json.loads(path.read_text())
                self.assertEqual((restored['stage'],restored['frame']),('tracking_frame',83))
                self.assertIsNone(restored['fraction'])
        self.assertEqual(json.loads(path.read_text())['status'],'complete')
        self.assertIsNone(json.loads(path.read_text())['stage'])

    def test_nested_exclusive_inherited_frame_and_suppressed_events(self):
        with self.recorder() as rec,timing.activate(rec):
            self.clock.advance(2)
            with timing.span('run'):
                self.clock.advance(1)
                with timing.span('frame_total',frame=81):
                    self.clock.advance(2)
                    with timing.span('perturbation',cell_id='A'):
                        self.clock.advance(3)
                        with timing.span('residual_score_full',events=False):self.clock.advance(4)
                        self.clock.advance(1)
                    self.clock.advance(2)
                self.clock.advance(1)
            self.clock.advance(3)
        result=json.loads((self.root/'timing_summary.json').read_text())
        rows={r['stage']:r for r in result['stages']}
        self.assertEqual(result['elapsed_seconds'],19)
        self.assertEqual(result['completed_exclusive_seconds'],14)
        self.assertEqual(result['outside_completed_spans_seconds'],5)
        self.assertEqual(rows['run']['inclusive_seconds'],14)
        self.assertEqual(rows['run']['exclusive_seconds'],2)
        self.assertEqual(rows['frame_total']['inclusive_seconds'],12)
        self.assertEqual(rows['frame_total']['exclusive_seconds'],4)
        self.assertEqual(rows['perturbation']['inclusive_seconds'],8)
        self.assertEqual(rows['perturbation']['exclusive_seconds'],4)
        self.assertEqual(rows['residual_score_full']['exclusive_seconds'],4)
        frame_rows=[r for r in result['frame_stages'] if r['stage']=='residual_score_full']
        self.assertEqual(frame_rows[0]['frame'],81)
        events=self.events()
        self.assertFalse(any(e.get('stage')=='residual_score_full' for e in events))
        end=next(e for e in events if e.get('stage')=='perturbation' and e['event']=='stage_end')
        self.assertEqual((end['frame'],end['cell_id']),(81,'A'))
    def test_failure_persists_partial_timing_and_exception(self):
        with self.assertRaisesRegex(RuntimeError,'detector failed'):
            with self.recorder() as rec,timing.activate(rec):
                with timing.span('frame_total',frame=82):
                    self.clock.advance(1)
                    with timing.span('native_detection_process'):
                        self.clock.advance(2)
                        raise RuntimeError('detector failed')
        self.assertIsNone(timing.current())
        result=json.loads((self.root/'timing_summary.json').read_text())
        self.assertEqual(result['status'],'failed')
        self.assertEqual(result['active_spans'],[])
        self.assertEqual(result['completed_exclusive_seconds'],3)
        failures=[e for e in self.events() if e.get('event')=='stage_end' and e['status']=='failed']
        self.assertEqual(len(failures),2)
        self.assertEqual(failures[0]['inclusive_seconds'],2)
    def test_resume_preserves_attempt_history_and_latest_view(self):
        with self.recorder() as first,timing.activate(first):
            with timing.span('native_detection_process',frame=1):self.clock.advance(20)
        first_summary=(self.root/f'timing_summary_{first.session_id}.json').read_bytes()
        with self.recorder() as second,timing.activate(second):
            with timing.span('checkpoint_read',frame=1,reused=True):self.clock.advance(1)
        self.assertNotEqual(first.session_id,second.session_id)
        self.assertEqual(first_summary,(self.root/f'timing_summary_{first.session_id}.json').read_bytes())
        latest=json.loads((self.root/'timing_summary.json').read_text())
        self.assertEqual(latest['elapsed_seconds'],1)
        self.assertEqual([r['stage'] for r in latest['stages']],['checkpoint_read'])
        self.assertEqual(len({e['session_id'] for e in self.events()}),2)
    def test_inactive_span_is_a_noop_and_nested_activation_restores(self):
        with timing.span('disabled',frame=0):self.clock.advance(1)
        self.assertFalse((self.root/'timing_events.jsonl').exists())
        with self.recorder() as first,timing.activate(first):
            with timing.activate(None):
                with timing.span('disabled'):self.clock.advance(1)
            self.assertIs(timing.current(),first)
            with timing.span('enabled'):self.clock.advance(1)
        self.assertIsNone(timing.current())
        summary=json.loads((self.root/'timing_summary.json').read_text())
        self.assertEqual([r['stage'] for r in summary['stages']],['enabled'])
    def test_suppressed_failed_span_still_has_error_event(self):
        with self.recorder() as rec,timing.activate(rec):
            with self.assertRaises(KeyboardInterrupt):
                with timing.span('score',events=False):
                    self.clock.advance(2)
                    raise KeyboardInterrupt()
        ends=[e for e in self.events() if e.get('stage')=='score']
        self.assertEqual(len(ends),1);self.assertEqual(ends[0]['status'],'failed')
        self.assertEqual(ends[0]['inclusive_seconds'],2)


class AutomaticIOTests(TimingFixture, unittest.TestCase):
    def fake_runtime(self, returncode=0):
        from types import SimpleNamespace
        from contextlib import contextmanager
        clock=self.clock
        class Process:
            def __init__(self,*a,**k):clock.advance(1);self.n=0;self.returncode=None
            def poll(self):
                clock.advance(1);self.n+=1
                self.returncode=returncode if self.n>1 else None
                return self.returncode
        @contextmanager
        def tif(path):
            clock.advance(1);yield 'metadata';clock.advance(1)
        def read(path):clock.advance(3);return 'volume'
        def sha(path):clock.advance(2);return 'same_digest'
        def parse(*a):clock.advance(4);return ('cells',4.)
        return SimpleNamespace(load_config=lambda *a:'config',
            discover_frames=lambda *a:{81:self.root/'raw.tif'},sha=sha,
            write_json=lambda *a:None,read_native_csv=parse,
            subprocess=SimpleNamespace(Popen=Process,STDOUT=-2),
            tifffile=SimpleNamespace(TiffFile=tif,imread=read))
    def test_automatic_scoped_wrappers_preserve_return_values_and_restore(self):
        runtime=self.fake_runtime();originals=vars(runtime).copy()
        with self.recorder() as rec,timing.activate(rec):
            with timing.span('baseline_total'):
                with timing.observe_runtime_io(runtime):
                    paths=runtime.discover_frames(None)
                    image=paths[81]
                    self.assertEqual(runtime.sha(image),'same_digest')
                    process=runtime.subprocess.Popen(['binary','--cell-lumen',str(image)])
                    self.assertIsNone(process.poll());self.clock.advance(5)
                    self.assertEqual(process.poll(),0)
                    self.assertEqual(runtime.read_native_csv(None,None,81),('cells',4.))
                    with runtime.tifffile.TiffFile(image) as info:self.assertEqual(info,'metadata')
                    self.assertEqual(runtime.tifffile.imread(image),'volume')
        for key,value in originals.items():self.assertIs(getattr(runtime,key),value)
        result=json.loads((self.root/'timing_summary.json').read_text())
        rows={r['stage']:r for r in result['frame_stages'] if r['frame']==81}
        self.assertEqual(rows['native_detection_process']['inclusive_seconds'],8)
        self.assertEqual(rows['image_read']['inclusive_seconds'],3)
        self.assertEqual(rows['image_metadata_read']['inclusive_seconds'],2)
        self.assertEqual(rows['detection_parse']['inclusive_seconds'],4)
        self.assertEqual(result['elapsed_seconds'],19)
        self.assertEqual(result['completed_exclusive_seconds'],19)
    def test_automatic_nonzero_return_is_logged_without_altering_poll_result(self):
        runtime=self.fake_runtime(returncode=2)
        with self.recorder() as rec,timing.activate(rec):
            with timing.observe_runtime_io(runtime):
                runtime.discover_frames(None)
                process=runtime.subprocess.Popen(['binary','--cell-lumen',str(self.root/'raw.tif')])
                process.poll()
                self.assertEqual(process.poll(),2)
        failure=next(e for e in self.events() if e.get('stage')=='native_detection_process' and e['event']=='stage_end')
        self.assertEqual(failure['status'],'failed')
        self.assertIn('status 2',failure['error'])
    def test_automatic_exception_closes_process_timer_and_restores(self):
        runtime=self.fake_runtime();original=runtime.subprocess
        with self.assertRaisesRegex(RuntimeError,'cancelled'):
            with self.recorder() as rec,timing.activate(rec):
                with timing.observe_runtime_io(runtime):
                    runtime.discover_frames(None)
                    runtime.subprocess.Popen(['binary','--cell-lumen',str(self.root/'raw.tif')])
                    raise RuntimeError('cancelled')
        self.assertIs(runtime.subprocess,original)
        summary=json.loads((self.root/'timing_summary.json').read_text())
        self.assertEqual(summary['active_spans'],[])
        self.assertEqual(summary['status'],'failed')

if __name__=='__main__':unittest.main()

