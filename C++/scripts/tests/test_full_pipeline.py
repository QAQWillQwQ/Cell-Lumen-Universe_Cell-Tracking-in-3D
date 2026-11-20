import importlib.util,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import run_cell_universe_pipeline as p
class Tests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def test_uri_resolution_does_not_depend_on_yaml_parent(self):
  cpp=self.root/'C++';(cpp/'scripts').mkdir(parents=True);(cpp/'scripts/a.py').write_text('test')
  self.assertEqual(p.resolve('celluniverse://scripts/a.py',cpp),cpp/'scripts/a.py')
  for bad in ('../a.py','celluniverse://../a.py','celluniverse:///etc/passwd'):
   with self.assertRaises(ValueError):p.resolve(bad,cpp)
 def test_inventory_last_frame_ignores_apple_sidecars(self):
  for f in range(1,4):(self.root/f'SPIMA_t{f:03d}.tif').write_bytes(b'not_read_here')
  (self.root/'._SPIMA_t999.tif').write_bytes(b'')
  actual=p.discover(dict(input_dir=str(self.root),start=1,end='last'))
  self.assertEqual([f for f,_ in actual],[1,2,3])
 def test_inventory_rejects_missing_or_duplicate_frames(self):
  (self.root/'SPIMA_t001.tif').write_bytes(b'')
  (self.root/'SPIMA_t003.tif').write_bytes(b'')
  with self.assertRaises(ValueError):p.discover(dict(input_dir=str(self.root),start=1,end='last'))
  (self.root/'other_t001.tiff').write_bytes(b'')
  with self.assertRaises(ValueError):p.discover(dict(input_dir=str(self.root),start=1,end=1))
 def test_inventory_prefers_original_and_records_excluded_crop(self):
  from tiff_sequence_inputs import discover_frames
  original=self.root/'SPIMA_t001.tif';original.write_bytes(b'original')
  crop=self.root/'SPIMA_t001_left_half.tif';crop.write_bytes(b'crop')
  (self.root/'SPIMA_t002.TIFF').write_bytes(b'next')
  audit=[];actual=p.discover(dict(input_dir=str(self.root),start=1,end='last'),audit)
  self.assertEqual([f for f,_ in actual],[1,2])
  self.assertEqual(actual[0][1],original.resolve())
  self.assertEqual(discover_frames(self.root,1,2)[1],original.resolve())
  self.assertEqual(audit[0]['excluded'],[str(crop.resolve())])
  self.assertEqual(crop.read_bytes(),b'crop')
 def test_crop_only_sequence_remains_usable(self):
  crop=self.root/'SPIMA_t001_left_half.tif';crop.write_bytes(b'crop')
  self.assertEqual(p.discover(dict(input_dir=str(self.root),start=1,end=1)),[(1,crop.resolve())])
 def test_baseline_shebang_uses_active_python_with_dock_path(self):
  import subprocess,sys
  adapter=self.root/'adapter.py'
  adapter.write_text('#!/usr/bin/env python3\nimport sys,yaml,json\nprint(json.dumps(dict(python=sys.executable,prefix=sys.prefix,yaml=yaml.__version__)))\n')
  adapter.chmod(0o755)
  driver=self.root/'driver.py'
  driver.write_text('import subprocess,sys\nsubprocess.run([sys.argv[1]],check=True)\n')
  from contextlib import redirect_stdout
  import io
  output=io.StringIO()
  with patch.dict(os.environ,{'PATH':'/usr/bin:/bin'}),redirect_stdout(output):
   p.run_baseline_process([sys.executable,str(driver),str(adapter)],lambda **kw:None)
  report=json.loads(output.getvalue())
  self.assertEqual(Path(report['python']).absolute().parent,Path(sys.executable).absolute().parent)
  self.assertEqual(report['prefix'],sys.prefix)
  self.assertTrue(report['yaml'])
 def base(self):
  base=self.root/'job/baseline';(base/'scene_reviews').mkdir(parents=True);(base/'timing').mkdir()
  from hayes_tracking.run_timing import Recorder
  with Recorder(base/'timing',console=False):pass
  (base/'manifest.json').write_text(json.dumps(dict(status='complete')))
  (base/'lineage.json').write_text('{}');(base/'events.jsonl').write_text('')
  self.reseal(base)
  return base
 def reseal(self,base):
  seal=dict(status='complete',scene_review_hashes={q.name:p.sha(q) for q in (base/'scene_reviews').glob('*.json')})
  for name in ('manifest','lineage','events'):seal[name+'_sha256']=p.sha(base/(name+('.jsonl' if name=='events' else '.json')))
  (base/'prediction_seal.json').write_text(json.dumps(seal))
 def test_model_execution_failure_blocks_delivery(self):
  for status in ('resource_limit','fit_failed','invalid_input','unknown'):
   base=self.base() if not (self.root/'job').exists() else self.root/'job/baseline'
   (base/'scene_reviews/f0002.json').write_text(json.dumps(dict(frame=2,model_reports=[dict(status=status)])))
   self.reseal(base)
   with self.assertRaises(RuntimeError):p.quality_gate(base)
 def test_legitimate_lack_of_evidence_is_visible_warning(self):
  base=self.base();(base/'scene_reviews/f0002.json').write_text(json.dumps(dict(frame=2,model_reports=[dict(status='flat_image')])))
  self.reseal(base)
  result=p.quality_gate(base)
  self.assertTrue(result['algorithm_execution_complete']);self.assertFalse(result['all_requested_comparisons_scored']);self.assertEqual(len(result['evidence_warnings']),1)
 def test_complete_needs_review_is_not_fabricated_failure(self):
  base=self.base();(base/'scene_reviews/f0002.json').write_text(json.dumps(dict(frame=2,status='needs_review',model_reports=[dict(status='scored')]*6)))
  self.reseal(base)
  result=p.quality_gate(base);self.assertTrue(result['all_requested_comparisons_scored']);self.assertFalse(result['accuracy_verified'])
 def test_missing_or_failed_timing_blocks(self):
  base=self.base();(base/'timing/timing_summary.json').unlink()
  with self.assertRaises(RuntimeError):p.quality_gate(base)
  (base/'timing/timing_summary.json').write_text(json.dumps(dict(status='complete',stages=[dict(failures=1)],active_spans=[])))
  with self.assertRaises(RuntimeError):p.quality_gate(base)
 def test_delivery_never_overwrites_user_data(self):
  source=self.root/'prediction.csv';source.write_text('data');source.with_suffix('.review.json').write_text('{}')
  dest=p.deliver(source,self.root/'user')
  self.assertEqual(dest.read_text(),'data')
  with self.assertRaises(FileExistsError):p.deliver(source,self.root/'user')
 def test_seal_checks_actual_lineage_bytes(self):
  (self.root/'lineage.json').write_text('{}');seal=dict(status='complete',lineage_sha256=p.sha(self.root/'lineage.json'))
  (self.root/'prediction_seal.json').write_text(json.dumps(seal));p.seal(self.root)
  (self.root/'lineage.json').write_text('{"changed":true}')
  with self.assertRaises(ValueError):p.seal(self.root)
 def test_queue_is_serial_and_continues_other_dataset_after_failure(self):
  plan=dict(cpp_root=str(self.root/'C++'),execution={},jobs=[dict(name='A'),dict(name='B')])
  (self.root/'plan.json').write_text(json.dumps(plan));events=[]
  class Child:
   def __init__(self,command,**kw):self.name=command[5];events.append(('start',self.name))
   def wait(self):events.append(('finish',self.name));return 1 if self.name=='A' else 0
  with patch.object(p,'verify_snapshot'),patch.object(p.subprocess,'Popen',Child):p.queue(self.root)
  self.assertEqual(events,[('start','A'),('finish','A'),('start','B'),('finish','B')])
  self.assertEqual(json.loads((self.root/'run_state.json').read_text())['status'],'completed_with_failures')
 def test_failed_worker_cleanup_waits_for_owned_child(self):
  events=[]
  class Child:
   pid=34567
   def poll(self):return None
   def wait(self,timeout=None):events.append(('wait',timeout));return 0
  p.CHILD=Child()
  with patch.object(p.os,'killpg',side_effect=lambda pid,sig:events.append(('signal',pid,sig))):p.stop_child()
  self.assertEqual(events[0][0],'signal');self.assertEqual(events[1],('wait',60));self.assertIsNone(p.CHILD)
 def test_completed_child_cleanup_does_not_signal_another_process(self):
  class Child:
   def poll(self):return 0
  p.CHILD=Child()
  with patch.object(p.os,'killpg') as signal:p.stop_child()
  signal.assert_not_called();self.assertIsNone(p.CHILD)
if __name__=='__main__':unittest.main()
