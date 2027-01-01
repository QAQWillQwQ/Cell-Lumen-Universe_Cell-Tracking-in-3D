"""Focused protocol tests; these fixtures do not assert GT segmentation accuracy."""
import csv
from copy import deepcopy
import json
import os
import subprocess
import threading
import time
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assisted_pipeline as ap
from assisted_pipeline_scene import with_accepted_history

ROOT = Path('/Volumes/T9/🦠Cell Universe/🟣Output/1️⃣🧪Experiment🔬/goal_20261120/assisted_monitor/tests')
ROOT.mkdir(parents=True, exist_ok=True)
FIELDS = ['file','name','nodeId','parentId','x','y','z','displayZ','aRadius','bRadius','cRadius',
          'displayCRadius','theta_x','theta_y','theta_z','voxel_size_x','voxel_size_y','voxel_size_z',
          'cellLabels','objectCategory','isTrash']


def cell(frame=1, cid='A', x=12, parent='', abnormal=False, radius=3):
    return dict(zip(FIELDS, [f'SPIMA_t{frame:03d}.tif',cid,cid,parent,str(x),'12','12','12',
                           str(radius),str(radius),str(radius),str(radius),'0','0','0','1','1','1',
                           '["Abnormal Spheroid"]' if abnormal else '[]','', '0']))


class AssistedProtocol(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.root = Path(self.temp.name)
        self.enterContext(patch.object(ap, "EXPERIMENTS", self.root))

    def tearDown(self):
        self.temp.cleanup()

    def csv(self, name, rows):
        path = self.root/name
        ap.save_csv(path,FIELDS,rows)
        return path

    def test_prepare_is_interrupted_when_its_studio_owner_exits(self):
        with patch.dict(os.environ, {'CELLUNIVERSE_STUDIO_OWNER_PID': str(os.getppid())}):
            with self.assertRaisesRegex(InterruptedError, 'Studio closed'):
                with ap.watch_studio_command():
                    with patch.object(ap.os, 'getppid', return_value=1):
                        time.sleep(1)

    def test_missing_dataset_has_actionable_error_before_creating_run(self):
        for value in (None, '', '   '):
            output = self.root/'run'
            cfg = dict(schema=ap.SCHEMA, output_root=str(output), input_dir=str(self.root), start=30, end=36)
            if value is not None:
                cfg['dataset'] = value
            path = self.root/'input.json'; path.write_text(json.dumps(cfg))
            with self.assertRaisesRegex(ValueError, 'Dataset name is required'):
                ap.prepare(path, self.root)
            self.assertFalse(output.exists())

    def test_direct_full_engine_profile(self):
        profile=self.root/'engine.yaml';profile.write_text('schema: cell_universe_full_pipeline_v1\n')
        engine,defaults=ap.load_engine_profile(str(profile),self.root)
        self.assertEqual(engine['schema'],'cell_universe_full_pipeline_v1')
        self.assertEqual(defaults,{})

    def test_explicit_studio_destination_outside_experiment_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            chosen = Path(tmp) / 'my output'
            with patch.dict(os.environ, {'CELLUNIVERSE_STUDIO_SESSION_DIR': str(chosen)}):
                ap.check_storage(chosen)
                with self.assertRaisesRegex(ValueError, 'differs from the selected'):
                    ap.check_storage(self.root / 'other')

    def test_macos_metadata_is_not_a_previous_run(self):
        output = self.root/'run'; output.mkdir()
        cfg = dict(schema=ap.SCHEMA, dataset='Pos0', output_root=str(output),
                   input_dir=str(self.root), start=30, end=31)
        path = output/'studio_session_input.json'; path.write_text(json.dumps(cfg))
        (output/'._studio_session_input.json').write_bytes(b'AppleDouble')
        (output/'.DS_Store').write_bytes(b'Finder')
        # Reach profile loading, without launching the expensive pipeline.
        with patch.object(ap, 'check_storage'), patch.object(ap, 'load_engine_profile', side_effect=RuntimeError('profile reached')):
            with self.assertRaisesRegex(RuntimeError, 'profile reached'):
                ap.prepare(path, self.root)
            (output/'accepted.csv').write_text('unique evidence')
            with self.assertRaisesRegex(FileExistsError, 'empty session'):
                ap.prepare(path, self.root)
        self.assertEqual((output/'accepted.csv').read_text(), 'unique evidence')

    def test_changed_start_csv_is_rejected_before_reading_geometry(self):
        source = self.csv('seed.csv', [cell()])
        digest = ap.sha(source)
        source.write_text(source.read_text(encoding='utf-8-sig') + '\n', encoding='utf-8-sig')
        cfg = dict(schema=ap.SCHEMA, dataset='Pos0', output_root=str(self.root/'run'),
                   input_dir=str(self.root), start=1, end=2,
                   reviewed_csv=str(source), reviewed_csv_sha256=digest)
        path = self.root/'input.json'; path.write_text(json.dumps(cfg))
        with patch.object(ap, 'check_storage'), patch.object(ap, 'load_engine_profile', return_value=({'export':{}, 'execution':{}}, {})):
            with self.assertRaisesRegex(ValueError, 'Start CSV changed'):
                ap.prepare(path, self.root)
        self.assertFalse((self.root/'run/accepted').exists())

    def test_supervisor_upgrade_preserves_machine_seed_provenance(self):
        import run_cell_universe_pipeline as full
        source = self.csv('accepted.csv', [cell(1, 'A', abnormal=True)])
        old = self.root/'old'
        ledger = dict(accepted_csv=str(source), accepted_sha256=ap.sha(source), accepted_frame=1,
                      revisions=[dict(frame=1, method='automatic')], confirmed_categories={}, initial_source='human')
        ap.write(old/'ledger.json', ledger)
        run = self.root/'new'
        cfg = dict(schema=ap.SCHEMA, dataset='Test', start=1, end=2, output_root=str(run),
                   input_dir=str(self.root), reviewed_csv=str(source), reviewed_csv_sha256=ap.sha(source),
                   resume_from_session=str(old))
        ap.write(self.root/'input.json', cfg)
        with patch.object(ap, 'check_storage'), patch.object(ap, 'load_engine_profile', return_value=(
                {'export':{},'execution':{}}, {})), patch.object(full, 'prepare', side_effect=lambda *_:
                ap.write(run/'engine/source_receipt.json', {})):
            ap.prepare(self.root/'input.json', self.root)
        current = ap.read(run/'ledger.json')
        self.assertEqual((current['initial_source'], current['confirmed_categories']), ('automatic', {}))
        self.assertTrue(ap.read(run/'session.json')['studio_supervised_frames'])

    def test_readable_job_paths_preserve_unicode_dataset_in_csv(self):
        import run_cell_universe_pipeline as full
        dataset = "细胞样本 / A"
        source = self.csv("seed.csv", [cell()])
        run = self.root / "run"
        run.mkdir()
        cfg = dict(schema=ap.SCHEMA, dataset=dataset, start=1, end=2, output_root=str(run),
                   input_dir=str(self.root), reviewed_csv=str(source), reviewed_csv_sha256=ap.sha(source))
        launch = run / "Run setup.json"
        ap.write(launch, cfg)
        def freeze(dispatch, _cpp):
            job = ap.yaml.safe_load(dispatch.read_text())["jobs"][0]
            self.assertEqual(job["dataset"], dataset)
            self.assertRegex(job["name"], "^[A-Za-z0-9_]+$")
            ap.write(ap.run_path(run, "engine") / "source_receipt.json", {})
        with patch.object(ap, "check_storage"), patch.object(ap, "load_engine_profile",
                return_value=({"export": {}, "execution": {}}, {})), patch.object(full, "prepare", side_effect=freeze):
            ap.prepare(launch, self.root)
        prefix = Path(ap.read(ap.run_path(run, "ledger.json"))["accepted_csv"])
        self.assertEqual(prefix.parent, ap.run_path(run, "accepted"))
        self.assertEqual(ap.csv_rows(prefix)[1][0]["datasetName"], dataset)
        self.assertEqual(ap.csv_rows(prefix)[1][0]["datasetTiffFolder"], str(self.root))

    def test_assisted_profile_unwraps_engine_and_review_defaults(self):
        profile=self.root/'engine.yaml';profile.write_text('schema: cell_universe_full_pipeline_v1\n')
        preset=self.root/'assisted.yaml'
        preset.write_text('schema: cell_universe_assisted_v1\nengine_yaml: celluniverse://engine.yaml\nambiguity:\n  peer_large: 4\nreview_every_frame: true\n')
        engine,defaults=ap.load_engine_profile(str(preset),self.root)
        self.assertEqual(engine['schema'],'cell_universe_full_pipeline_v1')
        self.assertEqual(defaults,dict(ambiguity=dict(peer_large=4),review_every_frame=True))
        # The UI's explicit choices have precedence over the preset defaults.
        config=dict(review_every_frame=False)
        for key,value in defaults.items():config.setdefault(key,value)
        self.assertFalse(config['review_every_frame'])

    def test_standalone_reads_moved_parameters_with_bundled_engine(self):
        bundle = self.root / 'bundle'; bundle.mkdir()
        profile = bundle / 'full.yaml'
        profile.write_text('schema: cell_universe_full_pipeline_v1\n')
        moved = self.root / 'my parameters.yml'
        moved.write_text('schema: cell_universe_assisted_v1\nengine_yaml: celluniverse://full.yaml\nreview_every_frame: true\n')
        with patch.object(ap.sys, 'frozen', True, create=True):
            result, defaults = ap.load_engine_profile(str(moved), bundle)
            self.assertEqual(result['schema'], 'cell_universe_full_pipeline_v1')
            self.assertEqual(defaults, {'review_every_frame': True})
            other = self.root / 'other.yaml'
            other.write_text(profile.read_text())
            moved.write_text('schema: cell_universe_assisted_v1\nengine_yaml: ' + str(other) + '\n')
            with self.assertRaisesRegex(ValueError, 'Referenced engine YAML'):
                ap.load_engine_profile(str(moved), bundle)

    def test_assisted_profile_cycle_rejected(self):
        profile=self.root/'cycle.yaml'
        profile.write_text('schema: cell_universe_assisted_v1\nengine_yaml: celluniverse://cycle.yaml\n')
        with self.assertRaisesRegex(ValueError,'Cyclic'):
            ap.load_engine_profile(str(profile),self.root)

    def test_native_development_profile_not_mistaken_for_full_engine(self):
        profile=self.root/'native.yaml';profile.write_text('schema: native_pipeline_development_v1\n')
        with self.assertRaisesRegex(ValueError,'unsupported schema'):
            ap.load_engine_profile(str(profile),self.root)

    def test_earlier_geometry_cannot_change(self):
        draft = self.csv('draft.csv',[cell(),cell(2)])
        edit = self.csv('edit.csv',[cell(x=13),cell(2)])
        with self.assertRaisesRegex(ValueError,'earlier geometry'):
            ap.validate_edit(draft,edit,2)

    def test_cosmetic_prefix_rewrite_and_current_geometry(self):
        draft = self.csv('draft.csv',[cell(),cell(2)])
        first=cell();first['x']='12.000000000'
        edit = self.csv('edit.csv',[first,cell(2,x=14)])
        ap.validate_edit(draft,edit,2)
        target=self.root/'accepted.csv'
        ap.stitch(draft,edit,target,2)
        _,rows=ap.csv_rows(target)
        self.assertEqual(rows[0]['x'],'12')
        self.assertEqual(rows[1]['x'],'14')

    def test_cross_class_continuation_forbidden(self):
        draft = self.csv('draft.csv',[cell(),cell(2)])
        edit = self.csv('edit.csv',[cell(),cell(2,abnormal=True)])
        with self.assertRaisesRegex(ValueError,'cannot be linked'):
            ap.validate_edit(draft,edit,2)

    def test_continuation_cannot_change_birth_parent(self):
        draft=self.csv('draft.csv',[cell(),cell(2)])
        edit=self.csv('edit.csv',[cell(),cell(2,parent='wrong')])
        with self.assertRaisesRegex(ValueError,'birth parent'):
            ap.validate_edit(draft,edit,2)

    def test_division_requires_both_daughters(self):
        draft = self.csv('draft.csv',[cell(),cell(2)])
        edit = self.csv('edit.csv',[cell(),cell(2,'B',parent='A')])
        with self.assertRaisesRegex(ValueError,'incomplete division'):
            ap.validate_edit(draft,edit,2)

    def test_real_two_daughters_allowed(self):
        draft = self.csv('draft.csv',[cell(),cell(2)])
        edit = self.csv('edit.csv',[cell(),cell(2,'B',parent='A'),cell(2,'C',x=18,parent='A')])
        ap.validate_edit(draft,edit,2)

    def test_future_rows_rejected(self):
        draft = self.csv('draft.csv',[cell(),cell(2)])
        edit = self.csv('edit.csv',[cell(),cell(2),cell(3)])
        with self.assertRaisesRegex(ValueError,'requested frame'):
            ap.validate_edit(draft,edit,2)

    def test_duplicate_identity_rejected(self):
        draft = self.csv('draft.csv',[cell()])
        edit = self.csv('edit.csv',[cell(),cell()])
        with self.assertRaisesRegex(ValueError,'repeated'):
            ap.validate_edit(draft,edit,1)

    def test_giant_and_missing_identity_flagged(self):
        prefix=self.csv('prefix.csv',[cell(1,cid,x=12+i*10) for i,cid in enumerate('ABCD')])
        draft=self.csv('draft.csv',[cell(1,cid,x=12+i*10) for i,cid in enumerate('ABCD')]
                       +[cell(2,'A',radius=10),cell(2,'C',x=32),cell(2,'D',x=42)])
        issues=ap.collect_issues(draft,2,prefix)
        kinds={v['reason'] for v in issues}
        self.assertTrue({'peer_volume','volume_change','identity_disappeared'}<=kinds)

    def test_algorithm_abnormal_guess_does_not_suppress_alarm(self):
        draft=self.csv('draft.csv',[cell(1,'A',radius=10,abnormal=True),cell(1,'B'),cell(1,'C')])
        self.assertTrue(any(i['reason']=='peer_volume' for i in ap.collect_issues(draft,1)))
        self.assertFalse(any(i['reason']=='peer_volume' for i in
                            ap.collect_issues(draft,1,confirmed_categories={'A':True})))

    def test_confirmed_abnormal_bodies_do_not_skew_peer_median(self):
        rows=[cell(1,'A'),cell(1,'B'),cell(1,'C')]
        rows += [cell(1,'noise'+str(i),radius=.1,abnormal=True) for i in range(10)]
        draft=self.csv('draft.csv',rows)
        known={'noise'+str(i):True for i in range(10)}
        self.assertFalse(any(i['reason']=='peer_volume' for i in ap.collect_issues(draft,1,confirmed_categories=known)))

    def test_algorithm_guess_can_be_corrected_to_normal(self):
        draft=self.csv('draft.csv',[cell(1,abnormal=True),cell(2,abnormal=True)])
        edit=self.csv('edit.csv',[cell(1,abnormal=True),cell(2)])
        ap.validate_edit(draft,edit,2,confirmed_categories={})

    def test_two_confirmed_opposite_classes_block_auto_link(self):
        prefix=self.csv('prefix.csv',[cell(1,'A'),cell(1,'B',abnormal=True)])
        draft=self.csv('draft.csv',[cell(1,'A'),cell(1,'B',abnormal=True),cell(2,'C',parent='A',abnormal=True)])
        # C has an earlier manual classification, even though it is not in the immediately preceding frame.
        issues=ap.collect_issues(draft,2,prefix,confirmed_categories={'A':False,'C':True})
        self.assertTrue(any(i.get('blocking') for i in issues))
        with patch.object(ap, 'geometry_rows', side_effect=AssertionError('Automatic mode scanned geometry')):
            issues = ap.collect_issues(draft, 2, prefix, confirmed_categories={'A':False,'C':True},
                                       review_uncertainty=False)
        self.assertEqual([i['reason'] for i in issues], ['confirmed_category_conflict'])

    def test_actual_near_cost_log_triggers_review(self):
        draft=self.csv('draft.csv',[cell()])
        log=self.root/'scene.json'
        ap.write(log,dict(status='unchanged',close_legacy_costs=True,legacy_cost_gap=.001))
        self.assertEqual(ap.collect_issues(draft,1,evidence_paths=[log])[0]['reason'],'near_tied_topology')

    def test_appledouble_is_ignored_and_corrupt_real_evidence_names_its_file(self):
        draft = self.csv('draft.csv', [cell()])
        evidence = self.root / 'f0061.json'
        metadata = self.root / '._f0061.json'
        metadata.write_bytes(b'\x00\x05\x16\x07' + bytes(33) + b'\xb0')
        ap.write(evidence, dict(close_legacy_costs=True))
        self.assertEqual([issue['reason'] for issue in
                          ap.collect_issues(draft, 1, evidence_paths=[metadata, evidence])], ['near_tied_topology'])
        evidence.write_bytes(b'\xb0')
        with self.assertRaisesRegex(ValueError, 'Cannot read review evidence .*f0061.json'):
            ap.collect_issues(draft, 1, evidence_paths=[evidence])

    def test_volume_evidence_targets_only_containing_body(self):
        draft=self.csv('draft.csv',[cell(1,'A'),cell(1,'B',x=40)])
        log=self.root/'scene.json'
        ap.write(log,dict(status='completed_unresolved',body_center=[12,12,12]))
        self.assertEqual(ap.collect_issues(draft,1,evidence_paths=[log])[0]['cell_ids'],['A'])

    def test_unknown_review_does_not_mark_every_cell(self):
        draft=self.csv('draft.csv',[cell(1,'A'),cell(1,'B',x=40)])
        log=self.root/'scene.json'
        ap.write(log,dict(status='needs_review'))
        issue=ap.collect_issues(draft,1,evidence_paths=[log])[0]
        self.assertEqual(issue['cell_ids'],[])
        self.assertEqual(issue['scope'],'frame')

    def test_ruled_out_alternatives_are_not_uncertainty(self):
        draft=self.csv('draft.csv',[cell()]);log=self.root/'scene.json'
        ap.write(log,dict(status='needs_review',alternatives=[dict(image_evidence=dict(status='ruled_out'))]))
        self.assertEqual(ap.collect_issues(draft,1,evidence_paths=[log]),[])

    def test_different_uncertain_objects_are_not_deduplicated(self):
        draft=self.csv('draft.csv',[cell(1,'A'),cell(1,'B',x=40)]);log=self.root/'scene.json'
        ap.write(log,[dict(status='needs_review',parent_id='A'),dict(status='needs_review',parent_id='B')])
        self.assertEqual([i['cell_ids'] for i in ap.collect_issues(draft,1,evidence_paths=[log])],[['A'],['B']])

    def test_cli_forwards_to_bound_session_version(self):
        engine=self.root/'engine';frozen=engine/'source_snapshot/C++/scripts/assisted_pipeline.py'
        frozen.parent.mkdir(parents=True);frozen.write_text('# test fixture only\n')
        ap.write(engine/'source_receipt.json',dict(files={'scripts/assisted_pipeline.py':dict(sha256=ap.sha(frozen))}))
        ap.write(self.root/'session.json',dict(engine_root=str(engine),engine_source_sha256=ap.sha(engine/'source_receipt.json')))
        with patch.object(sys,'argv',['runner','run','--session',str(self.root)]),patch.object(ap.os,'execv',side_effect=RuntimeError('forwarded')) as execute:
            with self.assertRaisesRegex(RuntimeError,'forwarded'):
                ap.main()
            self.assertEqual(execute.call_args.args[1][2],str(frozen))

    def test_cli_rejects_tampered_frozen_runner(self):
        engine=self.root/'engine';frozen=engine/'source_snapshot/C++/scripts/assisted_pipeline.py'
        frozen.parent.mkdir(parents=True);frozen.write_text('# test fixture only\n')
        ap.write(engine/'source_receipt.json',dict(files={'scripts/assisted_pipeline.py':dict(sha256='wrong')}))
        ap.write(self.root/'session.json',dict(engine_root=str(engine),engine_source_sha256=ap.sha(engine/'source_receipt.json')))
        with patch.object(sys,'argv',['runner','run','--session',str(self.root)]):
            with self.assertRaisesRegex(ValueError,'runner changed'):
                ap.main()

    def setup_session(self):
        session=dict(run_id='r1',config=dict(start=1,end=2,dataset='Test',input_dir=str(self.root),
                     mode='assisted',review_every_frame=True,delivery_csv=str(self.root/'final.csv')),
                     algorithm_variant='incremental_full_mixed')
        ap.write(self.root/'session.json',session)
        ap.write(self.root/'ledger.json',dict(accepted_csv=None,accepted_sha256=None,accepted_frame=0,
                                             revisions=[],initial_source='automatic'))
        ap.write(self.root/'status.json',dict(state='ready'))
        frames=[]
        def transition(root,sess,frame,guard_fds):
            frames.append(frame)
            loc=root/f'transition{frame}'
            loc.mkdir(exist_ok=True)
            csvpath=loc/'draft.csv'
            ap.save_csv(csvpath,FIELDS,[cell(f) for f in range(1,frame+1)])
            ap.write(loc/'Test/run_state.json',dict(status='complete',full_algorithm_stages_completed=True,
                       delivered_csv=str(csvpath),csv_sha256=ap.sha(csvpath)))
            return loc
        return session,frames,transition

    def prepare_slow_frame(self):
        session, frames, finish_frame = self.setup_session()
        seed = self.csv('seed.csv', [cell(1)])
        ledger = dict(accepted_frame=1, accepted_csv=str(seed), accepted_sha256=ap.sha(seed),
                      initial_source='human', revisions=[])
        ap.write(self.root/'ledger.json', ledger)
        engine = self.root/'engine'
        loc = self.root/'transitions/f0002'
        scripts = engine/'source_snapshot/C++/scripts'
        scripts.mkdir(parents=True)
        child = ("import os,signal,time; from pathlib import Path; "
                 "signal.signal(signal.SIGTERM,signal.SIG_IGN); "
                 f"Path({str(self.root/'native_pid')!r}).write_text(str(os.getpid()) + ' ' + str(os.getpgrp())); "
                 "time.sleep(60)")
        baseline = ("import subprocess,sys; "
                    f"subprocess.run([sys.executable,'-c',{child!r}],check=True)")
        worker = scripts/'run_cell_universe_pipeline.py'
        worker.write_text("import sys\n"
                          f"sys.path.insert(0,{str(Path(ap.__file__).parent)!r})\n"
                          "from run_cell_universe_pipeline import run_baseline_process\n"
                          f"run_baseline_process([sys.executable,'-c',{baseline!r}],lambda **values:None)\n")
        ap.write(engine/'plan.json', dict(cpp_root=str(scripts.parent)))
        (engine/'inputs').mkdir()
        (engine/'inputs/export_calibration.csv').write_text('fixture')
        (engine/'dispatch.yaml').write_text('fixture')
        ap.write(engine/'source_receipt.json', dict(files={}, resources={},
                 config_sha256=ap.sha(engine/'dispatch.yaml'), plan_sha256=ap.sha(engine/'plan.json'),
                 export_calibration_sha256=ap.sha(engine/'inputs/export_calibration.csv')))
        session.update(engine_root=str(engine), engine_source_sha256=ap.sha(engine/'source_receipt.json'))
        session['config'].update(mode='automatic', review_every_frame=False)
        ap.write(self.root/'session.json', session)
        ap.write(loc/'source_receipt.json', {})
        ap.write(loc/'transition_binding.json', dict(frame=2, accepted_sha256=ledger['accepted_sha256']))
        ap.write(loc/'plan.json', dict(cpp_root=str(scripts.parent)))
        return seed, ledger, loc, frames, finish_frame

    def test_pause_kills_live_frame_descendants_and_recomputes_from_seed(self):
        seed, ledger, loc, frames, finish_frame = self.prepare_slow_frame()
        request_times = []

        def click_pause():
            deadline = time.monotonic() + 8
            while not (self.root/'native_pid').exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            request_times.append(time.monotonic())
            ap.write(self.root/'pause_requested.json', dict(requested_unix=time.time()))

        click = threading.Thread(target=click_pause)
        click.start()
        try:
            with patch.object(ap, 'check_storage'):
                self.assertEqual(ap.run(self.root), 0)
        finally:
            click.join()
        self.assertLess(time.monotonic() - request_times[0], 2)
        native, group = map(int,(self.root/'native_pid').read_text().split())
        self.assertNotEqual(native, group)
        # No grace period after receiving "paused": descendants must be gone.
        with self.assertRaises(ProcessLookupError):
            os.killpg(group, 0)
        self.assertEqual(ap.read(self.root/'ledger.json'), ledger)
        status = ap.read(self.root/'status.json')
        self.assertEqual((status['state'], status['frame'], status['accepted_csv']), ('paused', 1, str(seed)))
        self.assertFalse(loc.exists())
        self.assertFalse((self.root/'request.json').exists())
        with patch.object(ap, 'check_storage'), patch.object(ap, 'run_frame', side_effect=finish_frame):
            self.assertEqual(ap.run(self.root), 0)
        self.assertEqual(frames, [2])
        self.assertEqual(ap.read(self.root/'ledger.json')['accepted_frame'], 2)

    def test_group_still_alive_cannot_publish_paused(self):
        from unittest.mock import Mock
        process = Mock(pid=4242)
        with patch.object(ap.os, 'killpg') as signal_group, \
                patch.object(ap.time, 'monotonic', side_effect=[0., 6.]):
            with self.assertRaisesRegex(RuntimeError, 'Cannot verify'):
                ap.finish_frame_group(process)
        process.wait.assert_called_once()
        self.assertEqual(signal_group.call_args.args, (4242, 0))

    def test_studio_exit_stops_worker_tree_without_a_heartbeat(self):
        seed, ledger, loc, _, _ = self.prepare_slow_frame()
        supervisor = ("import sys; from pathlib import Path; "
                      f"sys.path.insert(0,{str(Path(ap.__file__).parent)!r}); import assisted_pipeline as ap; "
                      f"root=Path({str(self.root)!r}); ap.EXPERIMENTS=root.parent; "
                      "sys.exit(ap.run(root))")
        owner_code = ("import sys,os,time,subprocess; "
                      "env=dict(os.environ,CELLUNIVERSE_STUDIO_OWNER_PID=str(os.getpid())); "
                      f"subprocess.Popen([sys.executable,'-B','-c',{supervisor!r}],env=env,start_new_session=True); "
                      "time.sleep(60)")
        with (self.root/'owner.log').open('w') as stream:
            owner = subprocess.Popen([sys.executable,'-B','-c',owner_code], stdout=stream,
                                     stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 8
            while not (self.root/'native_pid').exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue((self.root/'native_pid').exists(), (self.root/'owner.log').read_text())
            native, group = map(int, (self.root/'native_pid').read_text().split())
            # A stalled event loop is still a live owner.
            owner.send_signal(ap.signal.SIGSTOP)
            time.sleep(.3)
            os.kill(native, 0)
            self.assertEqual(ap.read(self.root/'status.json')['state'], 'running')
        finally:
            owner.kill()
            owner.wait(timeout=2)
        deadline = time.monotonic() + 3
        while ap.read(self.root/'status.json')['state'] != 'paused' and time.monotonic() < deadline:
            time.sleep(.02)
        status = ap.read(self.root/'status.json')
        self.assertEqual((status['state'], status['stage']), ('paused', 'studio_exited_at_checkpoint'))
        self.assertEqual((status['frame'], status['accepted_csv']), (1, str(seed)))
        self.assertEqual(ap.read(self.root/'ledger.json'), ledger)
        self.assertFalse(loc.exists())
        with self.assertRaises(ProcessLookupError):
            os.killpg(group, 0)

    def test_pause_approve_resume_never_computes_future_early(self):
        _,frames,transition=self.setup_session()
        with patch.object(ap,'check_storage'),patch.object(ap,'run_frame',side_effect=transition):
            self.assertEqual(ap.run(self.root),42)
            self.assertEqual(frames,[1])
            # Invoking run again while waiting is idempotent.
            self.assertEqual(ap.run(self.root),42)
            self.assertEqual(frames,[1])
            req=ap.read(self.root/'request.json')
            ap.approve(self.root,req['request_id'],req['source_sha256'],req['draft_csv'])
            revision = ap.read(self.root/'ledger.json')['revisions'][-1]
            self.assertEqual(revision['edited_csv'], str(Path(req['draft_csv']).resolve()))
            self.assertEqual(ap.run(self.root),42)
            self.assertEqual(frames,[1,2])
            req=ap.read(self.root/'request.json')
            ap.approve(self.root,req['request_id'],req['source_sha256'],req['draft_csv'])
            self.assertEqual(ap.run(self.root),0)
            self.assertEqual(ap.read(self.root/'status.json')['state'],'completed')
            self.assertEqual(len(ap.csv_rows(self.root/'final.csv')[1]),2)

    def test_automatic_acceptance_never_publishes_editable_ready_between_frames(self):
        session,frames,transition=self.setup_session()
        session['config'].update(mode='automatic',review_every_frame=False)
        ap.write(self.root/'session.json',session)
        observed=[];real_status=ap.status
        def record(root,state,**values):
            observed.append((state,values.get('stage')))
            return real_status(root,state,**values)
        with patch.object(ap,'check_storage'),patch.object(ap,'run_frame',side_effect=transition), \
             patch.object(ap,'status',side_effect=record):
            self.assertEqual(ap.run(self.root),0)
        self.assertEqual(frames,[1,2])
        self.assertTrue(any(stage=='accepted' for _,stage in observed))
        self.assertTrue(all(state=='running' for state,stage in observed if stage=='accepted'))

    def test_initialization_only_receipt_does_not_claim_temporal_stages(self):
        session,_,transition=self.setup_session();session['config']['end']=1
        ap.write(self.root/'session.json',session)
        with patch.object(ap,'check_storage'),patch.object(ap,'run_frame',side_effect=transition):
            ap.run(self.root);req=ap.read(self.root/'request.json')
            ap.approve(self.root,req['request_id'],req['source_sha256'],req['draft_csv'])
            ap.run(self.root)
        receipt=ap.read(self.root/'final.assisted.json')
        self.assertFalse(receipt['full_algorithm_stages_completed'])
        self.assertTrue(receipt['all_applicable_stages_completed'])
        self.assertEqual(receipt['completed_transitions'],0)

    def test_stale_approval_rejected(self):
        _,_,transition=self.setup_session()
        with patch.object(ap,'check_storage'),patch.object(ap,'run_frame',side_effect=transition):
            ap.run(self.root)
            req=ap.read(self.root/'request.json')
            with self.assertRaisesRegex(ValueError,'Stale review'):
                ap.approve(self.root,'wrong',req['source_sha256'],req['draft_csv'])
            self.assertEqual(ap.read(self.root/'ledger.json')['accepted_frame'],0)

    def test_modified_accepted_prefix_rejected(self):
        _,_,transition=self.setup_session()
        with patch.object(ap,'check_storage'),patch.object(ap,'run_frame',side_effect=transition):
            ap.run(self.root);req=ap.read(self.root/'request.json')
            ap.approve(self.root,req['request_id'],req['source_sha256'],req['draft_csv'])
            ap.run(self.root);req=ap.read(self.root/'request.json')
            accepted=Path(ap.read(self.root/'ledger.json')['accepted_csv'])
            accepted.write_text(accepted.read_text()+'\n')
            with self.assertRaisesRegex(ValueError,'modified outside'):
                ap.approve(self.root,req['request_id'],req['source_sha256'],req['draft_csv'])

    def test_recovers_crash_after_ledger_commit(self):
        _,_,transition=self.setup_session()
        with patch.object(ap,'check_storage'),patch.object(ap,'run_frame',side_effect=transition):
            ap.run(self.root);req=ap.read(self.root/'request.json')
            real_status=ap.status
            def interrupted_status(root,state,**values):
                if state=='ready':raise RuntimeError('injected crash after ledger')
                return real_status(root,state,**values)
            with patch.object(ap,'status',side_effect=interrupted_status):
                with self.assertRaisesRegex(RuntimeError,'injected crash'):
                    ap.approve(self.root,req['request_id'],req['source_sha256'],req['draft_csv'])
            self.assertEqual(ap.read(self.root/'ledger.json')['accepted_frame'],1)
            self.assertEqual(ap.read(self.root/'status.json')['state'],'needs_review')
            ap.approve(self.root,req['request_id'],req['source_sha256'],req['draft_csv'])
            self.assertEqual(ap.read(self.root/'status.json')['state'],'ready')
            self.assertEqual(len(ap.read(self.root/'ledger.json')['revisions']),1)

    def test_duplicate_worker_does_not_overwrite_status(self):
        self.setup_session()
        old=ap.read(self.root/'status.json')
        with patch.object(ap,'check_storage'),ap.session_lock(self.root):
            with self.assertRaisesRegex(RuntimeError,'active worker'):
                ap.run(self.root)
        self.assertEqual(ap.read(self.root/'status.json'),old)

    def test_incomplete_pipeline_never_becomes_draft(self):
        _,frames,transition=self.setup_session()
        def incomplete(*args):
            loc=transition(*args)
            state=ap.read(loc/'Test/run_state.json');state['full_algorithm_stages_completed']=False
            ap.write(loc/'Test/run_state.json',state)
            return loc
        with patch.object(ap,'check_storage'),patch.object(ap,'run_frame',side_effect=incomplete):
            with self.assertRaisesRegex(RuntimeError,'Incomplete transition'):
                ap.run(self.root)
        self.assertFalse((self.root/'request.json').exists())
        self.assertEqual(ap.read(self.root/'ledger.json')['accepted_frame'],0)

    def test_history_keeps_birth_objects_and_lineage(self):
        path=self.root/'history.json'
        historical=dict(frames=[dict(frame=1,cells=[dict(cell_id='P')]),
                                dict(frame=2,cells=[dict(cell_id='A'),dict(cell_id='B')])],
                        edges=[dict(from_frame=1,from_cell_id='P',to_frame=2,to_cell_id='A',kind='division'),
                               dict(from_frame=1,from_cell_id='P',to_frame=2,to_cell_id='B',kind='division')],raw_images=[])
        ap.write(path,historical)
        found={}
        def original(lineage,*args,**kwargs):
            found.update(lineage);return 'ok'
        callback=with_accepted_history(original,dict(path=str(path),sha256=ap.sha(path)))
        current=dict(frames=[dict(frame=3,cells=[dict(cell_id='A'),dict(cell_id='B')])],edges=[])
        self.assertEqual(callback(current,4,[],[],[1,1,1],lambda f:None,{}),'ok')
        self.assertEqual([f['frame'] for f in found['frames']],[1,2,3])
        self.assertEqual(found['frames'][1]['cells'],[dict(cell_id='A'),dict(cell_id='B')])
        self.assertEqual(len(found['edges']),2)


if __name__ == '__main__':
    unittest.main()
