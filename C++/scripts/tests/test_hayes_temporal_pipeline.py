"""Numerical, ownership and interrupted-storage checks for temporal integration."""
import errno
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hayes_temporal_runtime as runtime
from hayes_tracking.temporal_registration import Patch
from hayes_tracking.temporal_timing import evidence, propose_pairs, retime, score


class TemporalPipelineTests(unittest.TestCase):
    def test_block_scores_match_direct_means_on_unequal_blocks(self):
        xyz = np.column_stack((np.arange(13), np.zeros((13, 2))))
        X = xyz[:, :1]
        y = np.sqrt(1 + X[:, 0])
        groups = np.floor(xyz / 2).astype(int)
        result = score(X, y, xyz, np.ones(3))
        for parity, fold in enumerate(result['folds']):
            held_out = groups.sum(axis=1) % 2 != parity
            residual = X[held_out] @ fold['weights'] + fold['offset'] - y[held_out]
            variance = fold['training_variance']
            loss = .5 * (np.log(2 * np.pi * variance) + residual**2 / variance)
            keys = np.unique(groups[held_out], axis=0)
            self.assertEqual([b['id'] for b in fold['blocks']], keys.tolist())
            for block, key in zip(fold['blocks'], keys):
                members = np.all(groups[held_out] == key, axis=1)
                self.assertAlmostEqual(block['weight'], .5 * np.mean(members))
                self.assertAlmostEqual(block['nll'], np.mean(loss[members]))

    def test_integer_registration_and_full_region_cost(self):
        rng = np.random.default_rng(912)
        source = rng.normal(size=(21, 23, 25))
        target = 3 * np.roll(source, (1, -2, 2), axis=(0, 1, 2)) + 7
        cell = dict(center_xyz=[12., 11., 10.], shape_matrix=np.diag([4., 4., 4.]))
        ctx = Patch(source, target, cell, [], np.ones(3),
                    dict(roi_extent_multiplier=1.5, screen_voxels=100, search_radius_multiplier=2.5))
        q, report = ctx.coarse()
        np.testing.assert_array_equal(report['integer_shift_xyz'], [2, -2, 1])
        actual = ctx.residual(q, np.arange(len(ctx.xyz)), True)
        self.assertLess(actual['normalized_mse'], 1e-24)
        self.assertAlmostEqual(actual['gain'], 3)
        self.assertGreater(len(ctx.xyz), len(ctx.ids))
        ctx.target[:] = 17
        self.assertAlmostEqual(ctx.residual(q, np.arange(len(ctx.xyz)), True)['normalized_mse'], 1)

    def test_block_complexity_requires_evidence_beyond_fit_gain(self):
        def result(nll):
            return dict(cv_nll=nll, folds=[dict(blocks=[dict(id=[i, 0, 0], weight=.25, nll=nll)
                                                       for i in range(4)])])
        weak = evidence(dict(pair=result(.99), mother=result(1.)))
        strong = evidence(dict(pair=result(.5), mother=result(1.)))
        self.assertFalse(weak['block_mdl_prefers_pair'])
        self.assertTrue(strong['block_mdl_prefers_pair'])
        self.assertAlmostEqual(weak['block_complexity_penalty'], .5 * np.log(4) / 4)

    def test_overlap_rejects_pair_that_steals_existing_neighbor(self):
        def cell(cid, x):
            return dict(cell_id=cid, center_xyz=[x, 0., 0.], shape_matrix=np.eye(3).tolist())
        lineage = dict(frames=[dict(frame=4, cells=[cell('parent', 0), cell('neighbor', 5)])],
                       edges=[dict(from_frame=4, to_frame=5, from_cell_id='parent',
                                   to_cell_id=cid, kind='division') for cid in ['a', 'b']])
        rows = [dict(future_id=cid, success=True, cell=cell(cid, x),
                     after=dict(normalized_mse=.1, gain=1.)) for cid, x in [('a', 0), ('b', 5.1)]]
        result = propose_pairs(4, lineage, dict(full_local=rows))
        self.assertIsNone(result[0]['proposal'])
        self.assertTrue(result[0]['trials'][0]['conflicts'])

    def test_retiming_does_not_guess_missing_predecessor(self):
        lineage = dict(frames=[dict(frame=1, cells=[])], edges=[], decisions=['old'])
        output, decisions = retime(lineage, [dict(frame=1, parent='x', unsupported='No preceding frame')])
        self.assertEqual(output['temporal_timing']['accepted'], [])
        self.assertNotIn('decisions', output)
        self.assertEqual(lineage['decisions'], ['old'])
        self.assertIn('unsupported', decisions[0])

    def test_transient_io_retries_but_disk_full_does_not(self):
        with patch.object(runtime.time, 'sleep') as sleep, patch.object(runtime, 'progress'):
            values = iter([OSError(errno.EIO, 'temporary'), OSError(errno.ENODEV, 'gone'), 9])
            def operation():
                value = next(values)
                if isinstance(value, Exception):
                    raise value
                return value
            self.assertEqual(runtime.retry_io(operation, delays=(1, 2)), 9)
            self.assertEqual(sleep.call_count, 2)
            sleep.reset_mock()
            with self.assertRaises(OSError):
                runtime.retry_io(lambda: (_ for _ in ()).throw(OSError(errno.ENOSPC, 'full')))
            sleep.assert_not_called()

    def test_new_stage_is_not_mistaken_for_unmounted_disk(self):
        with patch.object(runtime.time, 'sleep') as sleep, patch.object(runtime, 'progress'):
            with self.assertRaises(FileNotFoundError):
                runtime.retry_io(lambda: (_ for _ in ()).throw(FileNotFoundError(errno.ENOENT, 'new')),
                                 retry_missing=False)
            sleep.assert_not_called()

    def test_cached_stage_rejects_corrupt_payload_and_changed_source(self):
        store = runtime.StageStore('/unused', dict(source='v1'))
        result = dict(cells=3)
        saved = dict(stamp=dict(source='v1'), result=result, result_sha256='wrong')
        with patch.object(runtime, 'read_json', return_value=saved):
            with self.assertRaisesRegex(ValueError, 'content failed'):
                store.get('test.json', lambda: self.fail('must not recompute a corrupt stage'))
        saved.update(result_sha256=runtime.digest_bytes(runtime.canonical(result)), stamp=dict(source='v0'))
        with patch.object(runtime, 'read_json', return_value=saved):
            with self.assertRaisesRegex(ValueError, 'Source or input changed'):
                store.get('test.json', lambda: self.fail('must not mix versions'))


if __name__ == '__main__':
    unittest.main()
