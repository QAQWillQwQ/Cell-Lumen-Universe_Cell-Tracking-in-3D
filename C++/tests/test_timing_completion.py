"""Fail-closed tests for completed conditional infeasibility evidence."""
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest


MODULE = Path(__file__).resolve().parents[1] / 'scripts/hayes_tracking/timing_completion.py'
SPEC = importlib.util.spec_from_file_location('timing_completion', MODULE)
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)
REASON = ('Spatial assignment failed after 2 iterations: The problem is infeasible. '
          '(HiGHS Status 8: model_status is Infeasible; primal_status is At lower/fixed bound)')


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Fixture:
    def __init__(self, base, count=2):
        self.base = base
        self.session = 'test_session'
        self.events = []
        self.tick = 0
        self.add(event='run_start')
        for sid, stage, parent in [(0, 'baseline_total', None), (1, 'frame_total', 0),
                                    (2, 'tracking_frame', 1), (3, 'scene_review', 2)]:
            self.add(event='stage_start', span_id=sid, parent_span_id=parent, stage=stage,
                     **({} if sid == 0 else {'frame': 7}))
        for i in range(count):
            self.add(event='stage_start', span_id=i + 4, parent_span_id=3,
                     stage='component_assignment', frame=7)
            self.add(event='stage_end', span_id=i + 4, parent_span_id=3,
                     stage='component_assignment', frame=7, status='failed',
                     error='RuntimeError: ' + REASON, inclusive_seconds=1., exclusive_seconds=1.)
        for sid, stage, parent in [(3, 'scene_review', 2), (2, 'tracking_frame', 1),
                                    (1, 'frame_total', 0), (0, 'baseline_total', None)]:
            self.add(event='stage_end', span_id=sid, parent_span_id=parent, stage=stage,
                     status='complete', error=None, inclusive_seconds=1., exclusive_seconds=1.,
                     **({} if sid == 0 else {'frame': 7}))
        self.add(event='run_end', status='complete', elapsed_seconds=float(self.tick))
        counts, failures = Counter(), Counter()
        for e in self.events:
            if e['event'] == 'stage_end':
                key = (e['stage'], e.get('frame'))
                counts[key] += 1
                failures[key] += e['status'] == 'failed'
        self.summary = dict(schema='hayes_wall_timing_summary_v1', session_id=self.session,
            status='complete', active_spans=[], elapsed_seconds=self.events[-1]['elapsed_seconds'],
            stages=[dict(stage=k[0], calls=n, failures=failures[k]) for k, n in counts.items()],
            frame_stages=[dict(stage=k[0], frame=k[1], calls=n, failures=failures[k]) for k, n in counts.items()])
        self.review = dict(frame=7, component_review=dict(proposals=[
            dict(status='infeasible', reason=REASON) for _ in range(count)]))
        self.write()

    def add(self, **event):
        self.events.append(dict(schema='hayes_wall_timing_v1', session_id=self.session,
                                monotonic=float(self.tick), **event))
        self.tick += 1

    def write(self):
        dump(self.base / 'manifest.json', dict(status='complete'))
        dump(self.base / 'lineage.json', dict(frames=[]))
        (self.base / 'events.jsonl').write_text('{}\n')
        dump(self.base / 'scene_reviews/f0007.json', self.review)
        dump(self.base / 'timing/timing_summary.json', self.summary)
        dump(self.base / 'timing' / ('timing_summary_' + self.session + '.json'), self.summary)
        (self.base / 'timing/timing_events.jsonl').write_text(
            ''.join(json.dumps(e) + '\n' for e in self.events))
        seal = dict(status='complete', scene_review_hashes={
            'f0007.json': digest(self.base / 'scene_reviews/f0007.json')})
        for name, suffix in [('manifest', '.json'), ('lineage', '.json'), ('events', '.jsonl')]:
            seal[name + '_sha256'] = digest(self.base / (name + suffix))
        dump(self.base / 'prediction_seal.json', seal)


class TimingCompletionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='timing_completion_')
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def blocked(self, fixture):
        fixture.write()
        result = AUDIT.audit_timing_completion(self.base)
        self.assertTrue(result['execution_failures'], result)
        self.assertEqual([], result['handled_rejections'])

    def test_duplicate_reasons_consume_distinct_receipts(self):
        Fixture(self.base)
        result = AUDIT.audit_timing_completion(self.base)
        self.assertEqual([], result['execution_failures'])
        self.assertEqual(2, len(result['handled_rejections']))
        self.assertEqual(2, len({r['receipt']['field'] for r in result['handled_rejections']}))
        self.assertEqual(2, result['original_timing_failures'])
        self.assertEqual(2, json.loads((self.base / 'timing/timing_summary.json').read_text())['stages'][0]['failures'])

    def test_complete_without_failures(self):
        Fixture(self.base, count=0)
        result = AUDIT.audit_timing_completion(self.base)
        self.assertEqual([], result['execution_failures'])
        self.assertEqual([], result['handled_rejections'])

    def test_missing_receipt_blocks(self):
        f = Fixture(self.base); f.review['component_review']['proposals'].pop(); self.blocked(f)

    def test_extra_duplicate_receipt_blocks(self):
        f = Fixture(self.base); f.review['component_review']['proposals'].append(dict(status='infeasible', reason=REASON)); self.blocked(f)

    def test_unknown_solver_failure_blocks(self):
        f = Fixture(self.base)
        next(e for e in f.events if e.get('status') == 'failed')['error'] = 'MemoryError: allocation failed'
        self.blocked(f)

    def test_unproved_infeasible_message_blocks(self):
        f = Fixture(self.base)
        next(e for e in f.events if e.get('status') == 'failed')['error'] = 'RuntimeError: infeasible perhaps'
        self.blocked(f)

    def test_event_failure_count_mismatch_blocks(self):
        f = Fixture(self.base)
        for rows in (f.summary['stages'], f.summary['frame_stages']):
            next(r for r in rows if r['stage'] == 'component_assignment')['failures'] = 1
        self.blocked(f)

    def test_stage_aggregate_count_mismatch_blocks(self):
        f = Fixture(self.base); f.summary['stages'][0]['calls'] += 1; self.blocked(f)

    def test_wrong_event_session_blocks(self):
        f = Fixture(self.base)
        next(e for e in f.events if e.get('status') == 'failed')['session_id'] = 'other_session'
        self.blocked(f)

    def test_missing_parent_completion_blocks(self):
        f = Fixture(self.base)
        f.events = [e for e in f.events if not (e.get('event') == 'stage_end' and e.get('span_id') == 3)]
        self.blocked(f)

    def test_active_summary_blocks(self):
        f = Fixture(self.base); f.summary['active_spans'] = ['scene_review']; self.blocked(f)

    def test_tampered_sealed_review_blocks(self):
        Fixture(self.base)
        (self.base / 'scene_reviews/f0007.json').write_text('{}\n')
        self.assertTrue(AUDIT.audit_timing_completion(self.base)['execution_failures'])

    @unittest.skipUnless(os.environ.get('HAYES_TIMING_REAL_BASE'), 'Set real baseline path for sealed historical audit')
    def test_real_four_handled_rejections(self):
        result = AUDIT.audit_timing_completion(Path(os.environ['HAYES_TIMING_REAL_BASE']))
        self.assertEqual([], result['execution_failures'], result)
        self.assertEqual(4, len(result['handled_rejections']))
        self.assertEqual(4, len({(r['frame'], r['span_id']) for r in result['handled_rejections']}))
        self.assertEqual(4, result['original_timing_failures'])


if __name__ == '__main__':
    unittest.main()
