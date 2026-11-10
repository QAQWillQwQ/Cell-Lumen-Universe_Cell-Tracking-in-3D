"""The audit must preserve solver choices and expose failed decisions honestly."""
import gzip
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import hayes_decision_recording
import hayes_tracking.temporal_linkage as linkage


class DecisionRecordingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT'))
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def records(self):
        return [json.loads(gzip.decompress(p.read_bytes())) for p in self.root.glob('*.json.gz')]

    def test_audit_keeps_choice_cost_and_solver_return(self):
        options = [dict(hypothesis_id='continue', terms=dict(total=0.8)),
                   dict(hypothesis_id='divide', terms=dict(total=0.3))]
        # The lower local cost need not win a constrained global assignment.
        chosen = [options[0]]
        report = dict(objective=0.8, status='optimal')
        def choose(*args, **kwargs):
            return linkage.solve_options(['parent'], ['candidate'], options)
        with patch.object(linkage, 'choose', side_effect=choose), \
             patch.object(linkage, 'solve_options', return_value=(chosen, report)) as solve:
            context = hayes_decision_recording.install(self.root)
            context['stage'] = 'example_stage'
            result = linkage.choose(None, None, None, None, None, None, None, 18)
            self.assertIs(result[0], chosen)
            self.assertIs(result[1], report)
            solve.assert_called_once_with(['parent'], ['candidate'], options)
        record, = self.records()
        self.assertEqual(record['frame'], 18)
        self.assertEqual(record['chosen'], chosen)
        self.assertEqual(record['options'], options)
        self.assertEqual(record['solver'], report)
        self.assertIsNone(context['frame'])

    def test_solver_failure_is_not_recorded_as_accepted(self):
        def choose(*args, **kwargs):
            return linkage.solve_options([], [], [])
        with patch.object(linkage, 'choose', side_effect=choose), \
             patch.object(linkage, 'solve_options', side_effect=RuntimeError('no feasible assignment')):
            context = hayes_decision_recording.install(self.root)
            with self.assertRaisesRegex(RuntimeError, 'no feasible assignment'):
                linkage.choose(frame=19)
        record, = self.records()
        self.assertEqual(record['frame'], 19)
        self.assertEqual(record['status'], 'failed')
        self.assertNotIn('chosen', record)
        self.assertIsNone(context['frame'])


if __name__ == '__main__':
    unittest.main()
