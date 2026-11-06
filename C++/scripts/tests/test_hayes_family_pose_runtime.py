from itertools import product
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_family_pose_runtime import forest_marginals


class FamilyPoseTests(unittest.TestCase):
    def test_split_and_descendant_match_exact_enumeration(self):
        mom, left, right, tip, root = (1, "a"), (2, "l"), (2, "r"), (3, "l"), (2, "new")
        scores = {
            mom: [-0.4, 0.3],
            left: [0.5, -0.8],
            right: [1.0],
            tip: [-0.2, 0.3],
            root: [0.2, -0.9],
        }
        split = np.array([[[1.0], [-1.0]], [[0.0], [2.0]]])
        chain = np.array([[0.4, -0.5], [-0.7, 0.1]])
        measured = forest_marginals(
            scores, {mom: ([left, right], split), left: ([tip], chain)}
        )
        expected = {key: np.zeros(len(value)) for key, value in scores.items()}
        for indices in product(*(range(len(s)) for s in scores.values())):
            i, j, k, m, _ = indices
            log_score = sum(s[index] for s, index in zip(scores.values(), indices))
            weight = np.exp(log_score + split[i, j, k] + chain[j, m])
            for key, index in zip(scores, indices):
                expected[key][index] += weight
        for key in scores:
            np.testing.assert_allclose(
                measured[key], expected[key] / expected[key].sum()
            )

    def test_uncertain_mother_can_receive_evidence_from_only_one_daughter(self):
        mom, left, right = (1, "mom"), (2, "left"), (2, "right")
        # One daughter pose, strong transport evidence for maternal pose 1.
        psi = np.log(0.5 + 0.25 * np.exp(np.array([0.0, 4.0])) + 0.25)[:, None, None]
        p = forest_marginals(
            {mom: [1.0, 0.0], left: [0.0], right: [0.0]}, {mom: ([left, right], psi)}
        )
        self.assertGreater(p[mom][1], p[mom][0])
        np.testing.assert_allclose(p[left], [1.0])

    def test_rejects_shared_children_and_cross_frame_gaps(self):
        a, b, c = (1, "a"), (1, "b"), (2, "c")
        scores = {a: [0.0], b: [0.0], c: [0.0]}
        with self.assertRaisesRegex(ValueError, "unique parents"):
            forest_marginals(
                scores, {a: ([c], np.zeros((1, 1))), b: ([c], np.zeros((1, 1)))}
            )
        with self.assertRaisesRegex(ValueError, "adjacent"):
            forest_marginals(scores, {c: ([a], np.zeros((1, 1)))})
