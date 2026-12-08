import unittest

import numpy as np

from hayes_tracking.scene_source_basins import source_basin_proposal


class SourceBasinTests(unittest.TestCase):
    def setUp(self):
        z, y, x = np.indices((30, 50, 80))
        self.xyz = np.stack((x, y, z), axis=-1)
        self.left = self.source((22, 24, 12))
        self.right = self.source((45, 23, 13))
        self.duplicate = self.source((23, 24, 12))
        self.image = self.signal(self.left) + self.signal(self.right)
        self.spacing = [1, 1, 2]

    @staticmethod
    def source(center):
        return dict(center_xyz=list(center), shape_matrix=np.diag([49., 49., 16.]))

    def signal(self, body):
        delta = (self.xyz - body["center_xyz"]) / [3.1, 3.3, 2.1]
        return 200 * np.exp(-np.sum(delta**2, axis=-1) / 2)

    def test_duplicate_sources_have_one_body_and_stable_moments(self):
        sources = [self.left, self.duplicate, self.right]
        proposal = source_basin_proposal(self.image, sources, self.spacing)
        reordered = source_basin_proposal(self.image, sources[::-1], self.spacing)
        self.assertEqual(proposal["source_groups"], [[0, 1], [2]])
        self.assertEqual(reordered["source_groups"], [[1, 2], [0]])
        self.assertEqual(proposal["bodies"], reordered["bodies"])
        self.assertEqual(proposal["peaks_xyz"], [[22, 24, 12], [45, 23, 13]])
        for body, known in zip(proposal["bodies"], (self.left, self.right)):
            np.testing.assert_allclose(body["center_xyz"], known["center_xyz"], atol=0.15)
            self.assertTrue(np.all(np.linalg.eigvalsh(body["shape_matrix"]) > 0))

    def test_single_peak_and_flat_signal_abstain(self):
        self.assertIsNone(source_basin_proposal(
            self.image, [self.left, self.duplicate], self.spacing))
        self.assertIsNone(source_basin_proposal(
            np.zeros_like(self.image), [self.left, self.right], self.spacing))

    def test_truncated_surface_abstains(self):
        truncated = self.source((1, 24, 12))
        self.assertIsNone(source_basin_proposal(
            self.signal(truncated) + self.signal(self.right), [truncated, self.right], self.spacing))

    def test_equal_disconnected_core_peaks_are_ambiguous(self):
        image = np.zeros_like(self.image)
        for x in (19, 29, 45):
            image[12, 24, x] = 200
        self.assertIsNone(source_basin_proposal(
            image, [self.source((24, 24, 12)), self.source((45, 24, 12))], self.spacing))

    def test_invalid_spacing_fails(self):
        for spacing in ([1, 2], [0, 1, 2], [1, 1, np.nan]):
            with self.subTest(spacing=spacing), self.assertRaises(ValueError):
                source_basin_proposal(self.image, [self.left, self.right], spacing)
