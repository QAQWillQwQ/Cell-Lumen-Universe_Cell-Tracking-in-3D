import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_tracking.temporal_survival import fit_path_survival


class SurvivalEvidenceTests(unittest.TestCase):
    def paths(self):
        return {
            **{f'long_{i}': list(range(1, 9)) for i in range(26)},
            **{f'short_{i}': [2] for i in range(7)},
            'later_a': list(range(3, 9)),
            'later_b': list(range(4, 9)),
            'later_c': list(range(5, 9)),
        }

    def test_persistence_is_evidence_not_output_count(self):
        result = fit_path_survival(self.paths(), 8)
        rows = {r['path']: r for r in result['paths']}
        self.assertGreater(rows['long_0']['persistent_probability'], .99)
        self.assertLess(rows['short_0']['persistent_probability'], .05)
        self.assertEqual(len(rows), 36)
        self.assertNotIn('selected', result)

    def test_terminal_observation_is_censored(self):
        paths = self.paths()
        paths['terminal'] = [8]
        rows = {r['path']: r for r in fit_path_survival(paths, 8)['paths']}
        self.assertTrue(rows['terminal']['right_censored'])
        self.assertFalse(rows['short_0']['right_censored'])
        self.assertGreater(rows['terminal']['persistent_probability'],
                           rows['short_0']['persistent_probability'])

    def test_frame_origin_and_input_order_do_not_change_probabilities(self):
        paths = self.paths()
        left = fit_path_survival(paths, 8)
        right = fit_path_survival({k: [f + 100 for f in v]
                                   for k, v in reversed(list(paths.items()))}, 108)
        np.testing.assert_allclose(
            [r['persistent_probability'] for r in left['paths']],
            [r['persistent_probability'] for r in right['paths']], atol=1e-12)

    def test_uninformative_window_remains_ambiguous(self):
        result = fit_path_survival({'a': [1], 'b': [1]}, 1)
        np.testing.assert_allclose([r['persistent_probability'] for r in result['paths']], .5)

    def test_invalid_observations_rejected(self):
        for paths in ({}, {'a': []}, {'a': [1, 1]}, {'a': [1, 3]},
                      {'a': [3]}, {'a': [1.0]}):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                fit_path_survival(paths, 2)

    def test_nonconvergence_is_not_silently_accepted(self):
        with self.assertRaises(RuntimeError):
            fit_path_survival(self.paths(), 8, max_iterations=1)


if __name__ == '__main__':
    unittest.main()
