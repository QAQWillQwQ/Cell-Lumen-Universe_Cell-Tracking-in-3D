import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import run_cell_universe_pipeline as runner
import final_volume_review


class WorkerGateTests(unittest.TestCase):
    def test_failed_final_review_cannot_reach_export_or_delivery(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT')) as directory:
            root = Path(directory)
            cpp = root/'C++'
            cpp.mkdir()
            loc = root/'Pos3'
            base = loc/'baseline'
            base.mkdir(parents=True)
            (base/'lineage.json').write_text(json.dumps({'frames': [{'frame': 1}, {'frame': 2}]}))
            (base/'manifest.json').write_text(json.dumps({'settings': {'volume_sanity_review': {'enabled': True}}}))
            plan = dict(cpp_root=str(cpp), baseline_runner='runner', baseline_profile='baseline',
                final_profile='final', execution={}, jobs=[dict(name='Pos3', start=1, end=2,
                input_dir='/raw', delivery_dir=str(root/'delivery'))])
            (root/'plan.json').write_text(json.dumps(plan))
            process = SimpleNamespace(pid=123, stdout=[], wait=lambda: 0)
            quality = dict(all_requested_comparisons_scored=True, evidence_warnings=[])
            with (patch.object(runner, 'verify_snapshot'), patch.object(runner, 'resolve', return_value=Path('/unused')),
                    patch.object(runner, 'seal'), patch.object(runner, 'quality_gate', return_value=quality),
                    patch.object(runner, 'run_downstream', return_value=loc/'evidence'),
                    patch.object(runner, 'pipeline_quality_report', return_value=quality),
                    patch.object(runner.subprocess, 'Popen', return_value=process),
                    patch.object(final_volume_review, 'run_final_volume_review', side_effect=RuntimeError('resource_limit')),
                    patch.object(runner, 'deliver') as delivered):
                with self.assertRaisesRegex(RuntimeError, 'resource_limit'):
                    runner.worker(root, 'Pos3')
                delivered.assert_not_called()
            self.assertEqual(json.loads((loc/'run_state.json').read_text())['status'], 'failed')
            self.assertFalse((root/'Review_CSV').exists())


if __name__ == '__main__':
    unittest.main()
