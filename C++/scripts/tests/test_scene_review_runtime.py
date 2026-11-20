import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import os
import tempfile

import hayes_scene_review_runtime as runner


class SceneRunnerTests(unittest.TestCase):
    def test_manifest_and_stamp_share_actual_proposal_scope(self):
        args = SimpleNamespace(config=Path('/test.yaml'), cpp_root=None,
            seed=None, input_dir=Path('/raw'), start=1, end=2,
            solver_seconds=1., trace_level='summary', reuse_detections=None)
        section = dict(optimization=dict(nearest_supplement_pair_scope='physical_support'))
        with patch.object(runner.rt, 'load_config', return_value=({}, section, {})), patch.object(
                runner, 'timed_sha', return_value='0' * 64):
            stamp, _ = runner.input_stamp(args)
        document = {}
        runner.initialize_provenance(document, args)
        self.assertEqual(document['proposal_coverage'], stamp['proposal_coverage'])
        self.assertEqual(document['proposal_coverage']['nearest_supplement_pair_scope'],
                         'physical_support')
        self.assertIn('full 3D bodies', document['proposal_coverage']['compound_sources'])
        self.assertIn('preserved', document['proposal_coverage']['single_source_internal_split'])
        document['proposal_coverage']['compound_sources'] = 'changed'
        self.assertNotEqual(document['proposal_coverage'], stamp['proposal_coverage'])


    def test_entry_point_records_failure_without_changing_exception(self):
        from hayes_tracking.run_timing import current
        with tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT')) as directory:
            args = SimpleNamespace(output=Path(directory))
            with patch.object(runner, '_run', side_effect=RuntimeError('broken input')):
                with self.assertRaisesRegex(RuntimeError, 'broken input'):
                    runner.run(args)
            report = json.loads((args.output/'timing'/'timing_summary.json').read_text())
            self.assertEqual(report['status'], 'failed')
            self.assertEqual(report['active_spans'], [])
            self.assertEqual(next(r for r in report['stages'] if r['stage'] == 'baseline_total')['failures'], 1)
            self.assertIsNone(current())

    def test_algorithm_checkpoint_is_not_reported_as_gt(self):
        record = dict(gt_reads=1, manual_initialization=True)
        args = SimpleNamespace(seed=Path('checkpoint.json'), seed_kind='algorithm',
                               seed_provenance='Algorithm f60; original run had manual boundary f46')
        runner.initialize_provenance(record, args)
        self.assertEqual(record['gt_reads'], 0)
        self.assertFalse(record['manual_initialization'])
        self.assertEqual(record['future_gt_reads'], 0)
        self.assertIn('manual boundary f46', record['initialization_description'])

    def test_reviewed_seed_is_explicit(self):
        record = {}
        args = SimpleNamespace(seed=Path('seed.json'), seed_kind='reviewed', seed_provenance='Human f46')
        runner.initialize_provenance(record, args)
        self.assertEqual(record['gt_reads'], 1)
        self.assertTrue(record['manual_initialization'])

    def test_changed_source_or_interval_cannot_resume(self):
        existing = dict(sources={'module': 'old'}, start=1, end=80)
        for update in ({'sources': {'module': 'new'}}, {'end': 81}):
            with patch.object(Path, 'exists', return_value=True), patch.object(
                    Path, 'read_text', return_value=json.dumps(existing)):
                with self.assertRaises(ValueError):
                    runner.check_stamp(Path('stamp.json'), dict(existing, **update))

    def test_identical_stamp_can_resume(self):
        stamp = dict(sources={'module': 'same'}, start=1, end=80)
        with patch.object(Path, 'exists', return_value=True), patch.object(
                Path, 'read_text', return_value=json.dumps(stamp)):
            runner.check_stamp(Path('stamp.json'), stamp)

    def test_algorithm_seed_trace_never_claims_human_boundary(self):
        args = SimpleNamespace(seed=Path('seed.json'), seed_kind='algorithm',
                               seed_provenance='Algorithm f60, historically initialized at reviewed f46')
        event = runner.seed_event(dict(kind='initialization', reason='User supplied reviewed boundary'), args)
        self.assertEqual(event['hypothesis_id'], 'algorithm_checkpoint')
        self.assertNotIn('User supplied', event['reason'])
        self.assertIn('historically initialized', event['reason'])

    def test_underlying_completion_remains_provisional(self):
        args = SimpleNamespace(seed=None, output=Path('/scene_test'))
        writes = []
        guard = runner.OutputGuard(args, lambda p, v: writes.append((Path(p).name, v)))
        original = dict(status='complete')
        guard.write(args.output/'manifest.json', original)
        guard.write(args.output/'prediction_seal.json', original)
        self.assertEqual(original['status'], 'complete')
        self.assertEqual(writes[0][1]['status'], 'finalizing_scene_review')
        self.assertEqual(writes[1][0], 'pending_prediction_seal.json')
        self.assertEqual(writes[1][1]['status'], 'pending_scene_review')
        self.assertNotIn('prediction_seal.json', [name for name, _ in writes])

    def test_timed_seeded_writer_keeps_guard_and_provenance(self):
        args = SimpleNamespace(output=Path('/scene_test'), seed=Path('/seed.json'),
            seed_kind='algorithm', seed_provenance='Previous algorithm result')
        writes = []
        guard = runner.OutputGuard(args, lambda p, v: writes.append((Path(p).name, v)))
        with patch.object(Path, 'mkdir'), patch.object(runner.rt, 'write_json', guard.write):
            runner.seeded.write(args.output/'manifest.json', dict(status='complete', gt_reads=1))
            runner.seeded.write(args.output/'prediction_seal.json', dict(status='complete'))
        self.assertEqual(writes[0][1]['status'], 'finalizing_scene_review')
        self.assertEqual(writes[0][1]['gt_reads'], 0)
        self.assertEqual(writes[1][0], 'pending_prediction_seal.json')

    def test_final_check_failure_invalidates_any_old_complete_seal(self):
        args = SimpleNamespace(seed=None, output=Path('/scene_test'))
        writes = []
        guard = runner.OutputGuard(args, lambda p, v: writes.append((Path(p).name, v)))
        with patch.object(Path, 'exists', return_value=True), patch.object(
                Path, 'read_text', return_value=json.dumps(dict(status='complete'))), patch.object(
                Path, 'unlink') as unlink:
            guard.fail(ValueError('Source changed'))
        self.assertEqual(writes[0][0], 'invalid_prediction_seal.json')
        self.assertEqual(writes[0][1]['status'], 'invalid')
        self.assertEqual(writes[1][0], 'manifest.json')
        self.assertEqual(writes[1][1]['status'], 'failed')
        unlink.assert_called_once()

    def test_partial_algorithm_checkpoint_metadata_is_correct(self):
        args = SimpleNamespace(seed=Path('seed.json'), seed_kind='algorithm',
                               seed_provenance='Algorithm f60; reviewed f46 historically', output=Path('/scene_test'))
        writes = []
        guard = runner.OutputGuard(args, lambda p, v: writes.append(v))
        guard.write(args.output/'manifest.json', dict(status='running', gt_reads=1,
                    method='Reviewed boundary', limitations=['Only the first frame is supplied by the user; later frames are predictions.']))
        self.assertEqual(writes[0]['gt_reads'], 0)
        self.assertFalse(writes[0]['manual_initialization'])
        self.assertTrue(writes[0]['method'].startswith('Algorithm checkpoint'))
        self.assertIn('reviewed f46 historically', writes[0]['limitations'][0])



class SceneEvidenceSealTests(unittest.TestCase):
    def fixture(self, seeded=False):
        import hashlib
        start = 60 if seeded else 1
        output = Path('/scene_seal_test')
        args = SimpleNamespace(output=output, seed=output/'seed.json' if seeded else None,
            start=None if seeded else start, end=start+1, solver_seconds=1.,
            seed_kind='algorithm' if seeded else None, seed_provenance='Synthetic checkpoint',
            reuse_detections=None)
        stamp = dict(sources={}, seed='synthetic' if seeded else None)
        review = dict(frame=start+1, source_stamp=stamp, selected=['accepted'],
                      reviews=[dict(status='needs_review', image_evidence=dict(status='needs_review'))])
        name = f'f{start+1:04}.json'; evidence_path = output/'scene_reviews'/name
        review_text = json.dumps(review)
        compact = dict(selected=['accepted'], evidence_path='scene_reviews/'+name,
                       evidence_sha256=hashlib.sha256(review_text.encode()).hexdigest())
        decision = dict(frame=start+1, chosen_hypotheses=['accepted'],
            solver=dict(scene_review=compact, selected_after_scene_review=['accepted'],
                        alternatives=[dict(hypothesis_id='accepted', selected=True)]))
        lineage = dict(frames=[dict(frame=f, cells=[]) for f in (start, start+1)], decisions=[decision])
        manifest = dict(status='running', frames=[dict(frame=f) for f in (start, start+1)],
                        events_file='events.jsonl')
        files = {str(output/'manifest.json'): json.dumps(manifest),
                 str(output/'lineage.json'): json.dumps(lineage), str(evidence_path): review_text,
                 str(output/'scene_review_inputs.json'): json.dumps(stamp)}
        if seeded: files[str(args.seed)] = json.dumps(dict(frame=start, cells=[], next_id=1))
        return args, stamp, files, evidence_path

    def view(self, files):
        from contextlib import ExitStack
        import hashlib
        stack = ExitStack()
        stack.enter_context(patch.object(Path, 'exists', autospec=True,
            side_effect=lambda p: str(p) in files))
        stack.enter_context(patch.object(Path, 'read_text', autospec=True,
            side_effect=lambda p, *a, **kw: files[str(p)]))
        stack.enter_context(patch.object(Path, 'glob', autospec=True,
            side_effect=lambda p, pattern: [Path(n) for n in files
                                           if Path(n).parent == p and Path(n).match(pattern)]))
        stack.enter_context(patch.object(runner.rt, 'sha', side_effect=lambda p:
            hashlib.sha256(files[str(p)].encode()).hexdigest()))
        return stack

    def test_old_resource_failure_cannot_be_sealed(self):
        import hashlib
        args, stamp, files, path = self.fixture()
        review = json.loads(files[str(path)])
        review['component_review'] = dict(components=[dict(image_evidence=dict(
            status='needs_review', model_reports=[dict(status='resource_limit')]))])
        files[str(path)] = json.dumps(review)
        lineage_path = str(args.output/'lineage.json')
        lineage = json.loads(files[lineage_path])
        lineage['decisions'][0]['solver']['scene_review']['evidence_sha256'] = hashlib.sha256(files[str(path)].encode()).hexdigest()
        files[lineage_path] = json.dumps(lineage)
        with self.view(files), self.assertRaisesRegex(RuntimeError, 'Incomplete'):
            runner.verify_scene_review_evidence(args, stamp)

    def test_automatic_initial_frame_needs_no_scene_review(self):
        args, stamp, files, path = self.fixture()
        with self.view(files):
            hashes = runner.verify_scene_review_evidence(args, stamp)
        self.assertEqual(set(hashes), {'f0002.json'})

    def test_seed_boundary_needs_no_review_but_transition_does(self):
        args, stamp, files, path = self.fixture(seeded=True)
        with self.view(files):
            self.assertEqual(set(runner.verify_scene_review_evidence(args, stamp)), {'f0061.json'})

    def test_missing_frame_review_cannot_be_sealed(self):
        args, stamp, files, path = self.fixture(); del files[str(path)]
        with self.view(files), self.assertRaisesRegex(ValueError, 'coverage mismatch'):
            runner.verify_scene_review_evidence(args, stamp)

    def test_changed_evidence_bytes_are_detected(self):
        args, stamp, files, path = self.fixture(); files[str(path)] += ' '
        with self.view(files), self.assertRaisesRegex(ValueError, 'hash or path mismatch'):
            runner.verify_scene_review_evidence(args, stamp)

    def test_source_stamp_must_match_even_with_updated_evidence_hash(self):
        import hashlib
        args, stamp, files, path = self.fixture()
        review = json.loads(files[str(path)]); review['source_stamp'] = {'sources': {'wrong': 'hash'}}
        files[str(path)] = json.dumps(review)
        lineage = json.loads(files[str(args.output/'lineage.json')])
        lineage['decisions'][0]['solver']['scene_review']['evidence_sha256'] = hashlib.sha256(files[str(path)].encode()).hexdigest()
        files[str(args.output/'lineage.json')] = json.dumps(lineage)
        with self.view(files), self.assertRaisesRegex(ValueError, 'source stamp mismatch'):
            runner.verify_scene_review_evidence(args, stamp)

    def test_current_selection_must_match_every_receipt(self):
        for field in ('chosen_hypotheses', 'selected_after_scene_review', 'compact_selected', 'alternative'):
            args, stamp, files, path = self.fixture()
            lineage = json.loads(files[str(args.output/'lineage.json')]); d = lineage['decisions'][0]
            if field == 'chosen_hypotheses': d[field] = ['wrong']
            elif field == 'compact_selected': d['solver']['scene_review']['selected'] = ['wrong']
            elif field == 'alternative': d['solver']['alternatives'][0]['selected'] = False
            else: d['solver'][field] = ['wrong']
            files[str(args.output/'lineage.json')] = json.dumps(lineage)
            with self.subTest(field=field), self.view(files), self.assertRaisesRegex(ValueError, 'disagree'):
                runner.verify_scene_review_evidence(args, stamp)

    def test_unbound_historical_checkpoints_are_rejected_before_writing(self):
        args, stamp, files, _ = self.fixture(seeded=True)
        path = args.output/'scene_review_inputs.json'; del files[str(path)]
        before = dict(files)
        with self.view(files), self.assertRaisesRegex(ValueError, 'lack a matching'):
            runner.validate_output_start(args, path, stamp)
        self.assertEqual(files, before)

    def test_matching_seeded_resume_passes_preflight(self):
        args, stamp, files, _ = self.fixture(seeded=True)
        with self.view(files):
            runner.validate_output_start(args, args.output/'scene_review_inputs.json', stamp)

    def test_existing_automatic_manifest_is_rejected_without_invalidating_it(self):
        args, stamp, files, _ = self.fixture(); before = dict(files)
        with self.view(files), self.assertRaisesRegex(ValueError, 'does not resume'):
            runner.validate_output_start(args, args.output/'scene_review_inputs.json', stamp)
        self.assertEqual(files, before)

    def test_snapshot_bytes_are_verified_against_original_source_stamp(self):
        source = Path(runner.__file__).resolve().parent/'synthetic_source.py'
        args, stamp, files, _ = self.fixture()
        snapshot = args.output/'scene_review_sources/synthetic_source.py'
        files[str(snapshot)] = 'changed'
        stamp['sources'][str(source)] = 'expected_hash'
        with self.view(files), self.assertRaisesRegex(ValueError, 'snapshot changed'):
            runner.verify_source_snapshot(args.output, [source], stamp)

    def test_resume_with_missing_audit_never_publishes_complete_seal(self):
        args, stamp, files, review_path = self.fixture(seeded=True)
        del files[str(review_path)]
        original_lineage = json.loads(files[str(args.output/'lineage.json')])
        original_manifest = json.loads(files[str(args.output/'manifest.json')])
        def write(path, value): files[str(path)] = json.dumps(value)
        def replay(_):
            runner.rt.write_json(args.output/'lineage.json', original_lineage)
            files[str(args.output/'events.jsonl')] = '{}\n'
            manifest = dict(original_manifest, status='complete',
                lineage_sha256=runner.rt.sha(args.output/'lineage.json'),
                events_sha256=runner.rt.sha(args.output/'events.jsonl'))
            runner.rt.write_json(args.output/'manifest.json', manifest)
            runner.rt.write_json(args.output/'prediction_seal.json', dict(status='complete',
                lineage_sha256=manifest['lineage_sha256'], events_sha256=manifest['events_sha256']))
        with self.view(files), patch.object(Path, 'mkdir'), patch.object(runner.rt, 'write_json', side_effect=write), patch.object(
                runner, 'input_stamp', return_value=(stamp, [])), patch.object(runner.seeded, 'run', side_effect=replay):
            original_pull = runner.rt.pull
            with self.assertRaisesRegex(ValueError, 'coverage mismatch'):
                runner._run(args)
            self.assertIs(runner.rt.pull, original_pull)
        self.assertNotIn(str(args.output/'prediction_seal.json'), files)
        self.assertEqual(json.loads(files[str(args.output/'manifest.json')])['status'], 'failed')
        self.assertEqual(json.loads(files[str(args.output/'pending_prediction_seal.json')])['status'], 'pending_scene_review')

if __name__ == '__main__':
    unittest.main()
