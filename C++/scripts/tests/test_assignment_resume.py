"""Timeouts cannot certify a result or discard learned spatial exclusions."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking import assignment


def body(x):
    return dict(center_xyz=[x, 0., 0.], shape_matrix=np.eye(3).tolist())


def options():
    return [dict(hypothesis_id=name, parent_index=parent, source_indices=[source],
                 cells=[body(x)], terms=dict(total=cost), kind='continuation')
            for name, parent, source, x, cost in [
                ('a', 0, 0, 0., 1.), ('bad', 1, 1, .5, .1), ('safe', 1, 1, 3., 2.)]]


class AssignmentResumeTests(unittest.TestCase):
    def solve(self, **kw):
        return assignment.solve_options([{}, {}], [{}, {}], options(), **kw)

    def test_timeout_incumbent_is_not_accepted_and_cuts_survive(self):
        real = assignment.milp
        calls = []
        def limited(*args, **kw):
            calls.append(kw)
            if len(calls) == 2:
                # This feasible incumbent is deliberately not an optimality
                # certificate. A second solve is required before acceptance.
                return SimpleNamespace(success=False, status=1, x=np.array([1., 0., 1.]),
                    message='Time limit reached. (HiGHS Status 13)', fun=3., mip_gap=.1)
            return real(*args, **kw)
        with patch.object(assignment, 'milp', side_effect=limited):
            chosen, report = self.solve(seconds=10.)
        self.assertEqual([o['hypothesis_id'] for o in chosen], ['a', 'safe'])
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[1]['options']['time_limit'], 10.)
        self.assertEqual(calls[2]['options']['time_limit'], 20.)
        np.testing.assert_array_equal(calls[1]['constraints'].A.toarray(), calls[2]['constraints'].A.toarray())
        self.assertEqual(len(report['timeouts']), 1)
        self.assertFalse(report['timeouts'][0]['incumbent_accepted'])
        self.assertEqual(report['mip_gap'], 0.)

    def test_many_rounds_do_not_share_a_total_deadline(self):
        tick = iter(range(0, 100000, 100))
        with patch.object(assignment.time, 'monotonic', side_effect=lambda: next(tick)):
            chosen, report = self.solve(seconds=10.)
        self.assertGreater(report['seconds'], 10.)
        self.assertEqual(report['objective'], 3.)
        self.assertEqual(len(report['iterations']), 2)

    def test_resume_after_cancel_retains_verified_cuts(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory)/'cuts.json'
            def cancel(event):
                if event['status'] == 'cuts_added':
                    raise InterruptedError('User paused at saved solver boundary')
            with self.assertRaises(InterruptedError):
                self.solve(checkpoint_path=checkpoint, on_progress=cancel)
            saved = json.loads(checkpoint.read_text())
            self.assertEqual(saved['pairs'], [[0, 1]])
            calls = []
            real = assignment.milp
            def observe(*a, **kw):
                calls.append(kw); return real(*a, **kw)
            with patch.object(assignment, 'milp', side_effect=observe):
                chosen, report = self.solve(checkpoint_path=checkpoint)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]['constraints'].A.shape[0], 5)
            self.assertTrue(report['resumed_from_checkpoint'])
            self.assertEqual(report['objective'], 3.)
            self.assertEqual(json.loads(checkpoint.read_text())['status'], 'complete')

    def test_checkpoint_rejects_changed_inputs_and_false_cuts(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory)/'cuts.json'
            self.solve(checkpoint_path=checkpoint)
            changed = options(); changed[0]['terms']['total'] = 9.
            with self.assertRaisesRegex(ValueError, 'ordered inputs'):
                assignment.solve_options([{}, {}], [{}, {}], changed, checkpoint_path=checkpoint)
            saved = json.loads(checkpoint.read_text()); saved['pairs'] = [[0, 2]]
            checkpoint.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError, 'invalid spatial pair'):
                self.solve(checkpoint_path=checkpoint)

    def test_non_timeout_failure_is_not_retried(self):
        failure = SimpleNamespace(success=False, status=2, x=None, message='Infeasible')
        with patch.object(assignment, 'milp', return_value=failure) as solve:
            with self.assertRaisesRegex(RuntimeError, 'Infeasible'):
                self.solve()
        self.assertEqual(solve.call_count, 1)

    def test_success_with_nonzero_gap_is_rejected(self):
        result = SimpleNamespace(success=True, status=0, x=np.array([1., 0., 1.]),
                                 fun=3., message='mock incomplete', mip_gap=.2)
        with patch.object(assignment, 'milp', return_value=result):
            with self.assertRaisesRegex(RuntimeError, 'zero-gap'):
                self.solve()

    def test_completed_checkpoint_does_not_bypass_solver(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory)/'cuts.json'
            self.solve(checkpoint_path=checkpoint)
            real = assignment.milp
            with patch.object(assignment, 'milp', side_effect=real) as solve:
                self.solve(checkpoint_path=checkpoint)
            self.assertEqual(solve.call_count, 1)

if __name__ == '__main__':
    unittest.main()
