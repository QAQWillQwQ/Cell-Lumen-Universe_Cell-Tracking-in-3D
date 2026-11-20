import json
import tempfile
import unittest
from pathlib import Path
from full_pipeline_quality import scan_statuses, stage_quality_gate, pipeline_quality_report
import run_cell_universe_pipeline as pipeline


class CachedWorkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def scan(self, value):
        path = self.root/'test.json'
        path.write_text(json.dumps(value))
        return scan_statuses(path)

    def test_reuse_after_model_key_is_not_new_fit_work(self):
        model = {'status': 'needs_review', 'model_reports': [{'status': 'scored', 'background': b, 'template': t} for b in ('constant', 'affine', 'quadratic') for t in ('mask', 'smooth')]}
        for cached in ({'image_evidence': model, 'evidence_reused': True},
                       {'evidence_reused': True, 'image_evidence': model}):
            result = self.scan({'reviews': [{'image_evidence': model, 'evidence_reused': False}, cached]})
            self.assertEqual(result['attempted_model_results'], 6)
            self.assertEqual(result['completed_model_results'], 6)
            self.assertEqual(result['cached_model_results'], 6)

    def test_cached_failure_and_unknown_status_are_still_fatal(self):
        for status in ('resource_limit', 'fit_failed', 'unexpected'):
            result = self.scan({'image_evidence': {'model_reports': [{'status': status}]}, 'evidence_reused': True})
            self.assertEqual(result['attempted_model_results'], 0)
            self.assertEqual(result['cached_model_results'], 1)
            self.assertTrue(result['execution_failures'])

    def test_cached_proof_and_omitted_models_have_separate_counts(self):
        result = self.scan({'image_evidence': {'status': 'ruled_out', 'model_reports': [{'status': 'scored'}],
                           'omitted_models': [{'background': 'affine'}] * 5}, 'evidence_reused': True})
        self.assertEqual(result['logically_rejected_comparisons'], 0)
        self.assertEqual(result['logically_unneeded_model_results'], 0)
        self.assertEqual(result['cached_logically_rejected_comparisons'], 1)
        self.assertEqual(result['cached_logically_unneeded_model_results'], 5)

    def test_incomplete_cached_six_model_result_is_rejected(self):
        result = self.scan({'image_evidence': {'status': 'needs_review',
            'model_reports': [{'status': 'scored', 'background': 'constant', 'template': 'mask'}]},
            'evidence_reused': True})
        self.assertTrue(any(row['status'] == 'incomplete_cached_six_model_evidence'
                            for row in result['execution_failures']))

    def test_stage_and_full_pipeline_keep_cached_count(self):
        folder = self.root/'joint'
        (folder/'stages').mkdir(parents=True)
        (folder/'lineage.json').write_text('{}')
        record = folder/'stages/test.json'
        record.write_text(json.dumps({'image_evidence': {'status': 'needs_review', 'model_reports': [{'status': 'scored', 'background': b, 'template': t} for b in ('constant', 'affine', 'quadratic') for t in ('mask', 'smooth')]}, 'evidence_reused': True}))
        (folder/'prediction_seal.json').write_text(json.dumps({'status': 'complete',
            'lineage_sha256': pipeline.sha(folder/'lineage.json'), 'stage_hashes': {'test.json': pipeline.sha(record)}}))
        stage = stage_quality_gate(folder, pipeline.sha, pipeline.write)
        self.assertEqual(stage['cached_model_results'], 6)
        self.assertEqual(stage['completed_model_results'], 0)
        total = pipeline_quality_report(self.root, {'algorithm_execution_complete': True,
            'all_requested_comparisons_scored': True, 'evidence_warnings': []}, ['joint'], pipeline.sha, pipeline.write)
        self.assertEqual(total['cached_model_results'], 6)
        record.write_text('{}')
        with self.assertRaises(ValueError):
            pipeline_quality_report(self.root, {'algorithm_execution_complete': True,
                'all_requested_comparisons_scored': True, 'evidence_warnings': []}, ['joint'], pipeline.sha, pipeline.write)


if __name__ == '__main__':
    unittest.main()
