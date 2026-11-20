import gzip,hashlib,io,json,tempfile,unittest
from pathlib import Path
from full_pipeline_quality import json_events,scan_statuses,stage_quality_gate,pipeline_quality_report
import run_cell_universe_pipeline as pipeline

class QualityTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def sealed(self,result):
        folder=self.root/'joint';(folder/'stages').mkdir(parents=True)
        (folder/'lineage.json').write_text('{"frames":[],"edges":[]}')
        (folder/'stages/timing.json').write_text(json.dumps(dict(result=result,result_sha256='producer handled',stamp={})))
        (folder/'prediction_seal.json').write_text(json.dumps(dict(status='complete',lineage_sha256=pipeline.sha(folder/'lineage.json'),stage_hashes={'timing.json':pipeline.sha(folder/'stages/timing.json')})))
        return folder
    def test_cached_complete_seal_cannot_hide_failed_model(self):
        folder=self.sealed(dict(common_scene_evidence=dict(status='needs_review',model_reports=[dict(status='resource_limit')])))
        with self.assertRaises(RuntimeError):stage_quality_gate(folder,pipeline.sha,pipeline.write)
        report=json.loads((folder/'quality_gate.json').read_text());self.assertFalse(report['algorithm_execution_complete']);self.assertEqual(report['execution_failures'][0]['status'],'resource_limit')
    def test_changed_hashed_stage_is_rejected(self):
        folder=self.sealed(dict(status='scored'));(folder/'stages/timing.json').write_text('{}')
        with self.assertRaises(ValueError):stage_quality_gate(folder,pipeline.sha,pipeline.write)
    def test_legitimate_complete_stage_and_explicit_warning(self):
        folder=self.sealed(dict(status='needs_review',model_reports=[dict(status='scored'),dict(status='insufficient_blocks')]))
        result=stage_quality_gate(folder,pipeline.sha,pipeline.write)
        self.assertTrue(result['algorithm_execution_complete']);self.assertFalse(result['all_requested_comparisons_scored']);self.assertEqual(result['attempted_model_results'],2)
        total=pipeline_quality_report(self.root,dict(algorithm_execution_complete=True,all_requested_comparisons_scored=True,evidence_warnings=[]),['joint'],pipeline.sha,pipeline.write)
        self.assertTrue(total['algorithm_execution_complete']);self.assertEqual(total['evidence_warnings'][0]['stage'],'joint')
    def test_unlisted_stage_record_is_rejected(self):
        folder=self.sealed(dict(status='scored'));(folder/'stages/unlisted.json').write_text('{}')
        with self.assertRaises(ValueError):stage_quality_gate(folder,pipeline.sha,pipeline.write)
    def test_temporal_stage_store_lives_at_stage_root(self):
        folder=self.sealed(dict(status='scored'))
        (folder/'stages/timing.json').rename(folder/'timing.json');(folder/'stages').rmdir()
        path=folder/'prediction_seal.json';seal=json.loads(path.read_text());seal['stamp']={'schema':'hayes_temporal_runtime_v1'};path.write_text(json.dumps(seal))
        self.assertTrue(stage_quality_gate(folder,pipeline.sha,pipeline.write)['algorithm_execution_complete'])
        self.assertTrue(stage_quality_gate(folder,pipeline.sha,pipeline.write)['algorithm_execution_complete'])
    def test_missing_model_status_is_rejected(self):
        folder=self.sealed(dict(model_reports=[dict(background='constant')]))
        with self.assertRaises(RuntimeError):stage_quality_gate(folder,pipeline.sha,pipeline.write)
    def test_status_inside_quoted_text_is_not_a_failure(self):
        folder=self.sealed(dict(note='This text says "status":"fit_failed" but it is only text',status='scored'))
        self.assertTrue(stage_quality_gate(folder,pipeline.sha,pipeline.write)['all_requested_comparisons_scored'])
    def test_tokenizer_handles_chunk_boundaries_and_unicode_escaped_key(self):
        text='{"statu\\u0073":"scored","a":[-1.2e+3,true,false,null,{"note":"x\\\"y"}]}'
        events=list(json_events(io.StringIO(text),chunk_size=1))
        self.assertIn((('status',),'string','scored'),events)
        self.assertIn((('a',0),'number','-1.2e+3'),events)
        for invalid in ('{"x":1','[1,]','{"x":nan}','{}{}','{"x" 1}'):
            with self.assertRaises(ValueError):list(json_events(io.StringIO(invalid),chunk_size=1))
    def test_large_numeric_evidence_uses_bounded_reads(self):
        class Stream(io.StringIO):
            def read(self,size=-1):
                if size<0 or size>65536:raise AssertionError('Unbounded evidence read')
                return super().read(size)
        text='{"values":['+','.join('12345.678' for _ in range(10000))+'],"status":"scored"}'
        last=None
        for event in json_events(Stream(text),chunk_size=128):last=event
        self.assertEqual(last,((),'end_map',None))
    def test_compressed_ownership_schema_verifies_both_hashes(self):
        folder=self.root/'ownership';folder.mkdir();(folder/'lineage.json').write_text('{}')
        raw=b'{"evidence":[{"status":"scored"}]}'
        gz=folder/'ownership_evidence.json.gz';gz.write_bytes(gzip.compress(raw))
        seal=dict(status='complete',lineage_sha256=pipeline.sha(folder/'lineage.json'),evidence_sha256=pipeline.sha(gz),evidence_decompressed_sha256=hashlib.sha256(raw).hexdigest())
        (folder/'prediction_seal.json').write_text(json.dumps(seal));self.assertTrue(stage_quality_gate(folder,pipeline.sha,pipeline.write)['algorithm_execution_complete'])
        seal['evidence_decompressed_sha256']='wrong';(folder/'prediction_seal.json').write_text(json.dumps(seal))
        with self.assertRaises(ValueError):stage_quality_gate(folder,pipeline.sha,pipeline.write)
    def test_logically_unneeded_models_are_not_counted_as_scored(self):
        # Proof correctness is checked by scene_completion before sealing.
        # This scanner reports actual fit work separately from logged omissions.
        folder=self.sealed(dict(status='ruled_out',model_reports=[dict(status='scored')],
            omitted_models=[dict(background='affine',template='mask'),dict(background='affine',template='smooth')]))
        result=stage_quality_gate(folder,pipeline.sha,pipeline.write)
        self.assertEqual(result['attempted_model_results'],1)
        self.assertEqual(result['completed_model_results'],1)
        self.assertEqual(result['logically_rejected_comparisons'],1)
        self.assertEqual(result['logically_unneeded_model_results'],2)
        total=pipeline_quality_report(self.root,dict(algorithm_execution_complete=True,all_requested_comparisons_scored=True,evidence_warnings=[]),['joint'],pipeline.sha,pipeline.write)
        self.assertEqual(total['logically_unneeded_model_results'],2)
    def test_post_scan_mutation_blocks_export(self):
        folder=self.sealed(dict(status='scored'));stage_quality_gate(folder,pipeline.sha,pipeline.write)
        (folder/'stages/timing.json').write_text('{}')
        with self.assertRaises(ValueError):pipeline_quality_report(self.root,dict(algorithm_execution_complete=True,all_requested_comparisons_scored=True,evidence_warnings=[]),['joint'],pipeline.sha,pipeline.write)

if __name__=='__main__':unittest.main()
