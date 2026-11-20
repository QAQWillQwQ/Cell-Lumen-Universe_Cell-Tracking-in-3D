"""Mac external disks may expose resource forks as files matching *.py/json."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import hayes_scene_review_runtime as scene
import hayes_joint_runtime as joint
import hayes_temporal_runtime as temporal
import run_cell_universe_pipeline as pipeline
import full_pipeline_quality as quality


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT'))
        self.root = Path(self.temp.name)
        self.scripts = self.root/'scripts'
        for name in ('hayes_tracking/__init__.py', 'hayes_tracking/real.py',
                     'hayes_tracking/.___init__.py', 'hayes_tracking/._real.py',
                     'hayes_joint/real.py', 'hayes_joint/._real.py'):
            path = self.scripts/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'\x00macOS metadata' if path.name.startswith('._') else b'# real source\n')

    def tearDown(self):
        self.temp.cleanup()

    def test_scene_stamp_excludes_sidecars_but_keeps_init(self):
        args = SimpleNamespace(config=Path('/test.yaml'), cpp_root=None, seed=None,
            input_dir=Path('/raw'), start=1, end=2, solver_seconds=1.,
            trace_level='decisions', reuse_detections=None)
        with patch.object(scene, '__file__', str(self.scripts/'runner.py')), patch.object(
                scene.rt, 'load_config', return_value=({}, {'optimization': {}}, {})), patch.object(
                scene, 'timed_sha', return_value='0'*64):
            stamp, paths = scene.input_stamp(args)
        self.assertIn(self.scripts/'hayes_tracking/__init__.py', paths)
        self.assertFalse(any(p.name.startswith('._') for p in paths))
        self.assertFalse(any('/._' in p for p in stamp['sources']))

    def test_joint_source_hashes_exclude_sidecars(self):
        with patch.object(joint, 'SCRIPTS', self.scripts), patch.object(
                joint, '__file__', str(self.scripts/'joint.py')), patch.object(joint, 'sha', return_value='hash'):
            hashes = joint.sources()
        self.assertIn('hayes_tracking/__init__.py', hashes)
        self.assertIn('hayes_joint/real.py', hashes)
        self.assertFalse(any('/._' in p for p in hashes))

    def test_temporal_source_hashes_exclude_sidecars(self):
        with patch.object(temporal, '__file__', str(self.scripts/'temporal.py')), patch.object(
                temporal, 'sha', return_value='hash'):
            hashes = temporal.source_hashes()
        self.assertIn('hayes_tracking/__init__.py', hashes)
        self.assertFalse(any('/._' in p for p in hashes))

    def test_dispatch_snapshot_excludes_resource_sidecars(self):
        for name in ('config/experimental/test.yaml', 'config/experimental/._test.yaml',
                     'runtime/cell_lumen_g2_expanded108_s300r300/native/backend',
                     'runtime/cell_lumen_g2_expanded108_s300r300/native/._backend',
                     'scripts/._directory/wrong.py', 'scripts/__pycache__/wrong.py'):
            path = self.root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'data')
        files = pipeline.snapshot_files(self.root)
        names = {str(p.relative_to(self.root)) for p in files}
        self.assertIn('scripts/hayes_tracking/__init__.py', names)
        self.assertIn('config/experimental/test.yaml', names)
        self.assertIn('runtime/cell_lumen_g2_expanded108_s300r300/native/backend', names)
        self.assertFalse(any('/._' in p or '__pycache__' in p for p in names))

    def test_quality_scan_ignores_non_json_metadata_but_scans_real_json(self):
        base = self.root/'baseline'
        (base/'scene_reviews').mkdir(parents=True)
        (base/'timing').mkdir()
        (base/'scene_reviews/._f0002.json').write_bytes(b'\x00not JSON')
        (base/'scene_reviews/f0002.json').write_text(json.dumps({'model_reports': [{'status': 'scored'}]}))
        (base/'timing/timing_summary.json').write_text(json.dumps({'status': 'complete', 'stages': [], 'active_spans': []}))
        result = pipeline.quality_gate(base)
        self.assertTrue(result['algorithm_execution_complete'])
        self.assertEqual(result['completed_model_results'], 1)
        (base/'scene_reviews/f0002.json').write_text(json.dumps({'model_reports': [{'status': 'fit_failed'}]}))
        with self.assertRaises(RuntimeError):
            pipeline.quality_gate(base)

    def test_downstream_metadata_not_in_ledger_but_extra_real_stage_rejected(self):
        folder = self.root/'joint'
        (folder/'stages').mkdir(parents=True)
        (folder/'lineage.json').write_text('{}')
        stage = folder/'stages/a.json'
        stage.write_text('{}')
        (folder/'stages/._a.json').write_bytes(b'\x00not JSON')
        (folder/'._lineage.json').write_bytes(b'\x00not JSON')
        (folder/'prediction_seal.json').write_text(json.dumps({'status': 'complete',
            'lineage_sha256': pipeline.sha(folder/'lineage.json'),
            'stage_hashes': {'a.json': pipeline.sha(stage)}}))
        self.assertTrue(quality.stage_quality_gate(folder, pipeline.sha, pipeline.write)['algorithm_execution_complete'])
        (folder/'stages/unrecorded.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'complete record set'):
            quality.stage_quality_gate(folder, pipeline.sha, pipeline.write)

    def test_metadata_only_does_not_look_like_unbound_checkpoint(self):
        output = self.root/'baseline'
        (output/'checkpoints').mkdir(parents=True)
        (output/'checkpoints/._f0001.json').write_bytes(b'\x00not JSON')
        args = SimpleNamespace(output=output, seed=None)
        scene.validate_output_start(args, output/'stamp.json', {})
        (output/'checkpoints/f0001.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'lack a matching'):
            scene.validate_output_start(args, output/'stamp.json', {})


if __name__ == '__main__':
    unittest.main()
