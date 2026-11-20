import csv,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import yaml
import run_cell_universe_pipeline as p
from full_pipeline_review import *

class ReviewTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
 def tearDown(self):self.tmp.cleanup()
 def report(self):
  summary=dict(centers=dict(missing=0,extra=17),edges=dict(fn=0),divisions=dict(fn=0),unscorable_edges=0)
  return dict(normal={'gt_ellipsoid':summary},geometry={'gt_ellipsoid':summary},
   spatial_frames=[dict(frame=1,pairs=[dict(prediction=dict(cell_id='normal'),gt=dict(frame=1,cell_id='known'))],missing_gt=[])],
   spatial_lineage=dict(false_edges=[]),gt_identity_issues=[],matched_shape_iou={'median':.7})
 def test_extras_do_not_erase_normal_lineage_failure(self):
  r=self.report();self.assertEqual(validation_gate(r)['status'],'passed')
  r['spatial_lineage']['false_edges']=[dict(**{'from':dict(frame=1,cell_id='extra')},to=dict(frame=2,cell_id='other'))]
  self.assertEqual(validation_gate(r)['status'],'passed')
  r['spatial_lineage']['false_edges'][0]['from']['cell_id']='normal'
  self.assertEqual(validation_gate(r)['status'],'failed')
 def test_each_required_normal_criterion_blocks_continuation(self):
  for field in ('centers','edges','divisions'):
   r=self.report();r['normal']['gt_ellipsoid'][field]['missing' if field=='centers' else 'fn']=1
   self.assertEqual(validation_gate(r)['status'],'failed')
 def test_gate_does_not_claim_exact_segmentation(self):
  g=validation_gate(self.report());self.assertIn('not certified',g['accuracy_scope']);self.assertNotIn('accuracy_verified',g)
 def test_gt_snapshot_is_not_part_of_worker_job(self):
  csvpath=self.root/'gt.csv';csvpath.write_text('file,name\nSPIMA_t001.tif,A\n')
  root=self.root/'run';root.mkdir()
  j,ev,files=prepare_job_inputs(dict(name='A',start=1,end=1,evaluation=dict(gt_csv=str(csvpath))),root,p.sha,p.write)
  self.assertNotIn('evaluation',j);self.assertTrue(j['posthoc_evaluation']);self.assertNotIn(str(csvpath),str(j));self.assertEqual(p.sha(ev['gt_csv']),p.sha(csvpath))
  self.assertIn('evaluation_inputs/A.csv',files)
 def test_reviewed_prefix_excludes_future_annotation_and_preserves_original(self):
  csvpath=self.root/'gt.csv';fields=['file','name','nodeId','parentId','x','y','z','aRadius','bRadius','cRadius','theta_x','theta_y','theta_z','voxel_size_x','voxel_size_y','voxel_size_z','cellLabels']
  rows=[dict(file=f'SPIMA_t{f:03d}.tif',name='A',nodeId='A',parentId='',x='2',y='3',z='4',aRadius='1',bRadius='1',cRadius='1',theta_x='0',theta_y='0',theta_z='0',voxel_size_x='1',voxel_size_y='1',voxel_size_z='1',cellLabels='[]') for f in (1,2,3)]
  with csvpath.open('w') as stream:w=csv.DictWriter(stream,fieldnames=fields);w.writeheader();w.writerows(rows)
  before=p.sha(csvpath);root=self.root/'run';root.mkdir();j,ev,files=prepare_job_inputs(dict(name='A',start=2,end=5,initialization='reviewed_boundary',reviewed_boundary=dict(frame=2,csv=str(csvpath),csv_sha256=before)),root,p.sha,p.write)
  with Path(j['reviewed_boundary']['csv']).open(encoding='utf-8-sig') as stream:prefix=list(csv.DictReader(stream))
  self.assertEqual(prefix,rows[:2]);self.assertEqual(p.sha(csvpath),before)
  self.assertEqual(j['reviewed_boundary']['source_sha256'],before);self.assertEqual(j['reviewed_boundary']['csv_sha256'],p.sha(j['reviewed_boundary']['csv']));self.assertNotEqual(j['reviewed_boundary']['csv_sha256'],before)
  seed=json.loads(Path(j['reviewed_boundary']['seed']).read_text());self.assertEqual(seed['frame'],2);self.assertEqual(len(seed['cells']),1)
 def test_validation_dependencies_are_preceding_evaluated_jobs(self):
  valid=dict(jobs=[dict(name='A',start=1,evaluation=dict(gt_csv='/tmp/a.csv')),dict(name='B',start=5,initialization='reviewed_boundary',reviewed_boundary=dict(frame=5,csv='/tmp/b.csv'),requires_validation=['A'])])
  validate_jobs(valid);valid['jobs'][1]['requires_validation']=['C']
  with self.assertRaises(ValueError):validate_jobs(valid)
 def test_native_cache_requires_a_verified_complete_seal(self):
  cache=self.root/'cache';cache.mkdir();(cache/'manifest.json').write_text('{"status":"complete"}');(cache/'prediction_seal.json').write_text('{"status":"complete","manifest_sha256":"wrong"}')
  with self.assertRaises(ValueError):prepare_job_inputs(dict(name='A',reuse_detections=str(cache)),self.root,p.sha,p.write)
 def test_native_cache_binding_does_not_reuse_tracking(self):
  cache=self.root/'cache';cache.mkdir()
  manifest=dict(status='complete',config_sha256='old tracking configuration',settings={'motion_weight':999})
  (cache/'manifest.json').write_text(json.dumps(manifest))
  (cache/'prediction_seal.json').write_text(json.dumps(dict(status='complete',manifest_sha256=p.sha(cache/'manifest.json'))))
  job,_,_=prepare_job_inputs(dict(name='A',reuse_detections=str(cache)),self.root,p.sha,p.write)
  binding=job['reuse_detection_binding']
  self.assertFalse(binding['tracking_reused'])
  self.assertEqual(binding['manifest_sha256'],p.sha(cache/'manifest.json'))
  self.assertNotIn('settings',job)
 def test_known_historical_native_seal_needs_no_new_status_field(self):
  cache=self.root/'cache';cache.mkdir()
  (cache/'manifest.json').write_text(json.dumps(dict(schema='celluniverse_hayes_demo_v1',status='complete')))
  seal=dict(schema='celluniverse_hayes_demo_v1',manifest_sha256=p.sha(cache/'manifest.json'))
  (cache/'prediction_seal.json').write_text(json.dumps(seal))
  job,_,_=prepare_job_inputs(dict(name='A',reuse_detections=str(cache)),self.root,p.sha,p.write)
  self.assertFalse(job['reuse_detection_binding']['tracking_reused'])
  for changes in [dict(status='failed'),dict(schema='unknown_legacy')]:
   (cache/'prediction_seal.json').write_text(json.dumps(dict(seal,**changes)))
   with self.assertRaises(ValueError):prepare_job_inputs(dict(name='A',reuse_detections=str(cache)),self.root,p.sha,p.write)
 def test_policy_chain_is_new_and_rebinds_hashes(self):
  cpp=self.root/'C++';d=cpp/'config/experimental';d.mkdir(parents=True)
  joint=d/'joint.yaml';joint.write_text('schema: cell_lumen_joint_body_v1\n')
  final=d/'final.yaml';final.write_text(yaml.safe_dump(dict(schema='outer',upstream=dict(path='celluniverse://config/experimental/joint.yaml',sha256=p.sha(joint)))))
  before=p.sha(final);uri,files=freeze_profile_chain('celluniverse://config/experimental/final.yaml',cpp,'incremental',p.resolve,p.sha)
  result=yaml.safe_load(p.resolve(uri,cpp).read_text());child=p.resolve(result['upstream']['path'],cpp)
  self.assertEqual(result['upstream']['sha256'],p.sha(child));self.assertEqual(yaml.safe_load(child.read_text())['temporal_reference_policy'],'incremental');self.assertEqual(p.sha(final),before);self.assertEqual(len(files),2)
 def test_already_bound_policy_needs_no_second_copy(self):
  cpp=self.root/'C++';d=cpp/'config/experimental';d.mkdir(parents=True)
  joint=d/'joint.yaml';joint.write_text('schema: cell_lumen_joint_body_v1\ntemporal_reference_policy: incremental\n')
  final=d/'final.yaml';final.write_text(yaml.safe_dump(dict(schema='outer',upstream=dict(path='celluniverse://config/experimental/joint.yaml',sha256=p.sha(joint)))))
  (d/'dispatch').mkdir();(d/'dispatch/final.yaml').write_text('occupied')
  uri,files=freeze_profile_chain('celluniverse://config/experimental/final.yaml',cpp,'incremental',p.resolve,p.sha)
  self.assertEqual(uri,'celluniverse://config/experimental/final.yaml');self.assertEqual(files,{})
  self.assertEqual((d/'dispatch/final.yaml').read_text(),'occupied')
 def test_explicit_legacy_control_rebinds_an_incremental_chain(self):
  cpp=self.root/'C++';d=cpp/'config/experimental';d.mkdir(parents=True)
  joint=d/'joint.yaml';joint.write_text('schema: cell_lumen_joint_body_v1\ntemporal_reference_policy: incremental\n')
  final=d/'final.yaml';final.write_text(yaml.safe_dump(dict(schema='outer',upstream=dict(path='celluniverse://config/experimental/joint.yaml',sha256=p.sha(joint)))))
  uri,files=freeze_profile_chain('celluniverse://config/experimental/final.yaml',cpp,'legacy',p.resolve,p.sha)
  outer=yaml.safe_load(p.resolve(uri,cpp).read_text());leaf=yaml.safe_load(p.resolve(outer['upstream']['path'],cpp).read_text())
  self.assertEqual(leaf['temporal_reference_policy'],'legacy');self.assertEqual(len(files),2)
  self.assertEqual(yaml.safe_load(joint.read_text())['temporal_reference_policy'],'incremental')
 def test_failed_dependencies_never_start_extension_worker(self):
  root=self.root;plan=dict(cpp_root=str(root/'C++'),execution={},jobs=[dict(name='extension',requires_validation=['A'])]);(root/'plan.json').write_text(json.dumps(plan))
  with patch.object(p,'verify_snapshot'),patch.object(p.subprocess,'Popen') as process:p.queue(root)
  process.assert_not_called();self.assertEqual(json.loads((root/'extension/run_state.json').read_text())['status'],'skipped_validation_not_passed')
 def test_passed_gate_is_bound_to_unchanged_prediction(self):
  folder=self.root/'A/evaluation';folder.mkdir(parents=True);prediction=self.root/'pred.json';prediction.write_text('{}');gt=self.root/'gt.csv';gt.write_text('unchanged')
  report=self.report();report.update(prediction=dict(sha256=p.sha(prediction)),ground_truth=dict(path=str(gt),sha256=p.sha(gt)))
  (folder/'evaluation.json').write_text(json.dumps(report));gate=validation_gate(report)
  gate.update(prediction=str(prediction),prediction_sha256=p.sha(prediction),gt_sha256=p.sha(gt),evaluation_sha256=p.sha(folder/'evaluation.json'))
  (folder/'gate.json').write_text(json.dumps(gate))
  self.assertEqual(dependency_gate(self.root,dict(requires_validation=['A']),p.sha),[])
  prediction.write_text('{"changed":true}')
  self.assertEqual(dependency_gate(self.root,dict(requires_validation=['A']),p.sha),['A'])
 def gt_for_graph(self,labels):
  fields=['file','name','nodeId','parentId','x','y','z','aRadius','bRadius','cRadius','theta_x','theta_y','theta_z','voxel_size_x','voxel_size_y','voxel_size_z','cellLabels','objectCategory']
  rows=[dict(file=f'SPIMA_t{f:03d}.tif',name='X',nodeId='X',parentId='',x='2',y='3',z='4',aRadius='1',bRadius='1',cRadius='1',theta_x='0',theta_y='0',theta_z='0',voxel_size_x='1',voxel_size_y='1',voxel_size_z='1',cellLabels=json.dumps(label),objectCategory='') for f,label in zip((1,3),labels)]
  path=self.root/'graph.csv'
  with path.open('w') as stream:w=csv.DictWriter(stream,fieldnames=fields);w.writeheader();w.writerows(rows)
  r=self.report();r.update(ground_truth=dict(path=str(path),sha256=p.sha(path)),frames=[1,3])
  r['gt_identity_issues']=[dict(kind='identity_gap',**{'from':dict(frame=1,cell_id='X')},to=dict(frame=3,cell_id='X'))]
  return r
 def test_explicit_abnormal_gap_is_reported_but_does_not_block_normal_gate(self):
  r=self.gt_for_graph([['Abnormal Spheroid'],['Abnormal Spheroid']]);g=validation_gate(r)
  self.assertEqual(g['status'],'passed');self.assertEqual(g['gt_graph_issues']['excluded_abnormal_warnings'],r['gt_identity_issues'])
  self.assertEqual(g['gt_graph_issues']['all_strict'],r['gt_identity_issues']);self.assertEqual(g['gt_graph_issues']['blocking'],[])
 def test_one_abnormal_row_does_not_exclude_other_rows_of_same_identity(self):
  r=self.gt_for_graph([['Abnormal Spheroid'],[]]);r['spatial_frames'][0]['missing_gt']=[dict(frame=3,cell_id='X')]
  g=validation_gate(r);self.assertEqual(g['status'],'failed');self.assertEqual(g['gt_graph_issues']['blocking'],r['gt_identity_issues'])
 def test_unknown_or_unverified_gap_is_blocking(self):
  r=self.gt_for_graph([['Unknown'],['Unknown']]);self.assertEqual(validation_gate(r)['status'],'failed')
  r=self.gt_for_graph([['Abnormal Spheroid'],['Abnormal Spheroid']]);r.pop('ground_truth');self.assertEqual(validation_gate(r)['status'],'failed')
 def test_changed_gt_cannot_certify_abnormal_exclusion(self):
  r=self.gt_for_graph([['Abnormal Spheroid'],['Abnormal Spheroid']]);Path(r['ground_truth']['path']).write_text('changed')
  with self.assertRaises(ValueError):validation_gate(r)
 def test_passed_status_cannot_override_failed_evaluation(self):
  folder=self.root/'A/evaluation';folder.mkdir(parents=True);prediction=self.root/'pred.json';prediction.write_text('{}');gt=self.root/'gt.csv';gt.write_text('gt')
  r=self.report();r['normal']['gt_ellipsoid']['centers']['missing']=1;r.update(prediction=dict(sha256=p.sha(prediction)),ground_truth=dict(path=str(gt),sha256=p.sha(gt)))
  path=folder/'evaluation.json';path.write_text(json.dumps(r));gate=validation_gate(r);gate.update(status='passed',prediction=str(prediction),prediction_sha256=p.sha(prediction),evaluation_sha256=p.sha(path),gt_sha256=p.sha(gt));(folder/'gate.json').write_text(json.dumps(gate))
  self.assertEqual(dependency_gate(self.root,dict(requires_validation=['A']),p.sha),['A'])
 def test_explicit_gt_hash_must_match_before_snapshot(self):
  source=self.root/'gt.csv';source.write_text('file,name\nSPIMA_t001.tif,A\n');run=self.root/'run';run.mkdir()
  job=dict(name='A',evaluation=dict(gt_csv=str(source),gt_sha256='0'*64))
  with self.assertRaisesRegex(ValueError,'configured SHA256'):prepare_job_inputs(job,run,p.sha,p.write)
  self.assertFalse((run/'evaluation_inputs/A.csv').exists())
  job['evaluation']['gt_sha256']=p.sha(source)
  worker,evaluation,_=prepare_job_inputs(job,run,p.sha,p.write)
  self.assertEqual(evaluation['gt_sha256'],job['evaluation']['gt_sha256'])
  self.assertNotIn('gt_csv',str(worker));self.assertNotIn('gt_sha256',str(worker))
  source.write_text('user saved a newer version')
  self.assertEqual(p.sha(evaluation['gt_csv']),evaluation['gt_sha256'])
 def test_invalid_optional_gt_hash_is_rejected(self):
  job=dict(name='A',start=1,evaluation=dict(gt_csv='/tmp/a.csv',gt_sha256='bad'))
  with self.assertRaisesRegex(ValueError,'lowercase SHA256'):validate_jobs(dict(jobs=[job]))
 def test_modified_evaluation_snapshot_is_rejected_before_evaluator(self):
  source=self.root/'gt.csv';source.write_text('file,name\nSPIMA_t001.tif,A\n')
  job=dict(name='A',evaluation=dict(gt_csv=str(source),gt_sha256=p.sha(source)))
  worker,evaluation,_=prepare_job_inputs(job,self.root,p.sha,p.write)
  p.write(self.root/'evaluation_plan.json',{'A':evaluation})
  prediction=self.root/'prediction.json';prediction.write_text('{}')
  p.write(self.root/'A/run_state.json',dict(status='complete',final_prediction=str(prediction),final_prediction_sha256=p.sha(prediction)))
  Path(evaluation['gt_csv']).write_text('tampered copied GT')
  with patch('evaluate_joint_lineage.evaluate') as evaluator:
   with self.assertRaisesRegex(ValueError,'changed GT'):evaluate_job(self.root,worker,p.sha,p.write)
   evaluator.assert_not_called()
 def test_reviewed_boundary_hash_is_checked_before_seed_preparation(self):
  source=self.root/'gt.csv';source.write_text('file,name\nSPIMA_t001.tif,A\n')
  job=dict(name='A',start=1,initialization='reviewed_boundary',reviewed_boundary=dict(frame=1,csv=str(source),csv_sha256='0'*64))
  with patch('prepare_reviewed_boundary.prepare') as prepare:
   with self.assertRaisesRegex(ValueError,'configured SHA256'):prepare_job_inputs(job,self.root,p.sha,p.write)
   prepare.assert_not_called()
  self.assertFalse((self.root/'reviewed_inputs/A.csv').exists())
 def test_invalid_optional_boundary_hash_is_rejected(self):
  job=dict(name='A',start=1,initialization='reviewed_boundary',reviewed_boundary=dict(frame=1,csv='/tmp/a.csv',csv_sha256='bad'))
  with self.assertRaisesRegex(ValueError,'lowercase SHA256'):validate_jobs(dict(jobs=[job]))
 def test_ignored_abnormal_links_cannot_hide_an_edge_touching_known_gt(self):
  r=self.report();edge=dict(**{'from':dict(frame=1,cell_id='normal')},to=dict(frame=2,cell_id='ignored_glow'),kind='division')
  r['spatial_lineage']['ignored_edges']=[edge]
  self.assertEqual(validation_gate(r)['status'],'failed')
  self.assertEqual(validation_gate(r)['ignored_links_touching_known_gt'],[edge])
  edge['from'],edge['to']=edge['to'],edge['from']
  self.assertEqual(validation_gate(r)['status'],'failed')
  edge['to']['cell_id']='another_ignored_glow'
  self.assertEqual(validation_gate(r)['status'],'passed')
 def test_extra_incoming_edge_to_known_gt_is_not_accepted(self):
  r=self.report();r['spatial_lineage']['false_edges']=[dict(**{'from':dict(frame=0,cell_id='unmatched')},to=dict(frame=1,cell_id='normal'),kind='continuation')]
  gate=validation_gate(r);self.assertEqual(gate['status'],'failed');self.assertEqual(gate['wrong_outgoing_normal_parent_edges'],[])
  self.assertEqual(len(gate['wrong_links_touching_known_gt']),1)
 def test_volume_review_without_gt_error_is_not_an_accuracy_failure(self):
  r=self.report();r['volume_flags']=[dict(status='needs_review',frame=1,cell_id='normal')]
  self.assertEqual(validation_gate(r)['status'],'passed')
if __name__=='__main__':unittest.main()
