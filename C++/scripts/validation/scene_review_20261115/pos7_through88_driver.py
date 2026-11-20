"""Verified recovery; resumes original automatic lineage, then full downstream chain."""
from pathlib import Path
import json,sys,time,os,importlib.util,traceback,gzip,signal
HERE=Path(__file__).resolve().parent
ORIGINAL=HERE.parent/'pos7_pos8_full_pipeline'
FROZEN=ORIGINAL/'source_snapshot/C++'
sys.path.insert(0,str(FROZEN/'scripts'));sys.path.insert(0,str(HERE))
import hayes_scene_review_runtime as scene
import run_cell_universe_pipeline as pipeline
from hayes_tracking.run_timing import Recorder,activate,span
import resume_adapter

def load(name,file):
 spec=importlib.util.spec_from_file_location(name,HERE/file);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def state(**kw):pipeline.write(HERE/'run_state.json',dict(time_unix=time.time(),pid=os.getpid(),**kw))
def main():
 try:
  state(status='running',stage='preflight')
  plan=json.loads((ORIGINAL/'plan.json').read_text());job=next(j for j in plan['jobs'] if j['name']=='Pos7')
  pipeline.verify_snapshot(ORIGINAL,job)
  assignment=load('recovered_assignment','assignment.py')
  fixed=load('recovered_ownership','ownership_fixed.py')
  review=load('recovered_scene_assignment','scene_assignment.py')
  scene.review_assignment=review.review_assignment
  loc=HERE/'Pos7';base=loc/'baseline';base.mkdir(parents=True,exist_ok=True)
  import argparse
  args=argparse.Namespace(config=FROZEN/'config/experimental/BasinHierarchyEmptyRouteDevelopment.yaml',
   input_dir=Path(job['input_dir']),output=base,cpp_root=FROZEN,start=job['start'],end=88,
   seed=None,seed_kind=None,seed_provenance=None,reuse_detections=None,trace_level='decisions',
   solver_seconds=120.,resume_budget_only=False,validate_only=False)
  overrides={name:pipeline.sha(HERE/name) for name in ['run.py','resume_adapter.py','assignment.py','ownership_fixed.py','scene_assignment.py']}
  receipt=resume_adapter.install(scene,scene.rt,args,ORIGINAL/'Pos7/baseline',overrides)
  # Frozen source stamps refer to the base version; override hashes are explicit.
  original_write=scene.rt.write_json
  def write(path,value):
   if Path(path).parent.name=='scene_reviews':
    value=dict(value,recovery_overrides=overrides)
   return original_write(path,value)
  scene.rt.write_json=write
  def solve(parents,candidates,hypotheses,birth,death,seconds):
   import re
   match=re.search(r'f(\d+)_',hypotheses[0]['hypothesis_id']) if hypotheses else None
   frame=int(match.group(1)) if match else 0
   folder=base/'solver_checkpoints';folder.mkdir(exist_ok=True)
   proposals=folder/f'f{frame:04}_proposals.json.gz'
   if not proposals.exists():
    with gzip.open(proposals,'wt',compresslevel=1) as f:
     json.dump(dict(parents=parents,candidates=candidates,hypotheses=hypotheses,
       birth_cost=birth,disappearance_cost=death),f,allow_nan=False,separators=(',',':'))
   prior=HERE.parent/'pos7_solver_recovery/Pos7/baseline/solver_checkpoints'/f'f{frame:04}_state.json'
   checkpoint=folder/f'f{frame:04}_state.json'
   if prior.exists() and not checkpoint.exists():
    import shutil
    shutil.copy2(prior,checkpoint)
   def progress(event):
    scene.rt.check_cancelled()
    event=dict(event,frame=frame)
    state(status='running',stage='spatial_assignment',latest_event=event)
    print(json.dumps(event),flush=True)
   return assignment.solve_assignment(parents,candidates,hypotheses,birth,death,seconds,
     checkpoint_path=folder/f'f{frame:04}_state.json',on_progress=progress)
  scene.budgeted_assignment=solve
  signal.signal(signal.SIGTERM,scene.rt.cancel);signal.signal(signal.SIGINT,scene.rt.cancel)
  with Recorder(HERE/'timing') as recorder,activate(recorder):
   with span('baseline_recovery'):scene.run(args)
   pipeline.seal(base);quality=pipeline.quality_gate(base)
   import hayes_ownership_runtime as ownership
   ownership.recorded_options=fixed.recorded_options
   with span('all_downstream'):
    final=pipeline.run_downstream(base,loc,pipeline.resolve(plan['final_profile'],FROZEN),lambda **kw:state(status='running',**kw))
   state(status='running',stage='export')
   from export_hayes_studio_review import export
   target=HERE/'Review_CSV'/'Pos7_f1_88_FullPipeline_Resumed_NeedsReview_20261115.csv'
   target.parent.mkdir(exist_ok=True)
   with span('export'):
    export(final/'lineage.json',base/'manifest.json',Path(plan['export']['schema_csv']),target,
       dataset='Pos7',studio_source=Path(plan['export']['studio_source']))
    details=json.loads(target.with_suffix('.review.json').read_text())
    details.update(accuracy_verified=False,full_algorithm_stages_completed=True,baseline_quality=quality,
      recovery_overrides=overrides,recovery_receipt=str(base/'recovery_receipt.json'),
      recovery_receipt_sha256=pipeline.sha(base/'recovery_receipt.json'))
    pipeline.write(target.with_suffix('.review.json'),details)
    for name,digest in overrides.items():
     if pipeline.sha(HERE/name)!=digest:raise ValueError('Recovery implementation changed')
    pipeline.verify_snapshot(ORIGINAL,job)
    delivered=pipeline.deliver(target,job['delivery_dir'])
  state(status='complete',stage='delivered',csv=str(delivered),csv_sha256=pipeline.sha(delivered),accuracy_verified=False)
 except BaseException as e:
  state(status='failed',error=str(e),traceback=traceback.format_exc());raise
if __name__=='__main__':main()
