"""Check the eligibility rule and that an unambiguous frame needs no image read."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_supported_center_runtime import absent_review_policy, classification_policy, competing_sources, correct_frame


def cell(key, x, radius):
    return dict(cell_id=key, center_xyz=[x, 5., 2.], shape_matrix=np.diag([radius**2, 1., 1.]).tolist())


class SupportedCentersTests(unittest.TestCase):
    def test_classification_retention_is_explicit_and_rejects_typo(self):
        self.assertIsNone(classification_policy({}))
        expected = 'retain_unconfirmed_artifact_proposals'
        self.assertEqual(classification_policy({'classification_policy': expected}), expected)
        for value in (False, 'retain_uncertain', {}, []):
            with self.assertRaises(ValueError):
                classification_policy({'classification_policy': value})

    def test_optional_background_review_keeps_existing_profiles_unchanged(self):
        with patch('hayes_supported_center_runtime.sha', side_effect=AssertionError('Unexpected resource read')):
            self.assertIsNone(absent_review_policy({}))

    def test_background_review_checks_both_implementation_bindings(self):
        policy = dict(method='fixed_location_during_absence', max_reference_frames=7,
                      source_sha256='a'*64, template_source_sha256='b'*64)
        with patch('hayes_supported_center_runtime.sha', side_effect=['a'*64, 'b'*64]):
            self.assertEqual(absent_review_policy({'absent_background_review':policy}), policy)
        with patch('hayes_supported_center_runtime.sha', side_effect=['a'*64, 'c'*64]):
            with self.assertRaises(ValueError):
                absent_review_policy({'absent_background_review':policy})
        for count in (True, 2, 7.0):
            with self.assertRaises(ValueError):
                absent_review_policy({'absent_background_review':dict(policy,max_reference_frames=count)})

    def test_two_disjoint_sources_and_no_native_center_support(self):
        body = cell('track', 10., 5.)
        peaks = [cell('p', 7., 1.), cell('q', 13., 1.)]
        self.assertEqual(competing_sources(body, peaks), ['p', 'q'])
        self.assertEqual(competing_sources(body, peaks[:1]), [])
        self.assertEqual(competing_sources(body, peaks + [cell('centered', 10., .1)]), [])
        # These two overlapping sources are offset to the same side of the center.
        self.assertEqual(competing_sources(body, [cell('p', 7., 1.), cell('q', 7.5, 1.)]), [])

    def test_single_peak_skips_tiff_and_preserves_identity(self):
        body = cell('track', 10., 5.)
        result = correct_frame([body], [cell('p', 10., 1.)],
                               lambda: self.fail('Unexpected TIFF read'), np.ones(3), 1.5)
        self.assertEqual(result, dict(cells=[body], moves=[], contacts=[]))

    def test_colliding_update_reverts_without_changing_another_track(self):
        a, b = cell('a', 10., 2.), cell('b', 20., 2.)
        with patch('hayes_supported_center_runtime.competing_sources', side_effect=[['p', 'q'], []]), \
             patch('hayes_supported_center_runtime.supported_center', return_value=b['center_xyz']):
            result = correct_frame([a, b], [], lambda: np.zeros((5, 12, 30)), np.ones(3), 1.5)
        self.assertEqual(result, dict(cells=[a, b], moves=[], contacts=[]))
