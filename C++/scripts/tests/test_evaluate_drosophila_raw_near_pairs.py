from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np


SCRIPT_ROOT = Path(__file__).resolve().parents[1]
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from evaluate_drosophila_raw_near_pairs import (  # noqa: E402
    geometric_near_pairs,
    raw_pair_evidence,
)


def detection(name: str, x: float, y: float, z_scaled: float, major: float) -> dict:
    return {
        "name": name,
        "x": x,
        "y": y,
        "z_raw": z_scaled / 5.0,
        "z_scaled": z_scaled,
        "major_radius": major,
    }


class DrosophilaRawNearPairTests(unittest.TestCase):
    def test_geometry_matches_xy_and_z_detector_gates(self) -> None:
        cells = [
            detection("a", 10, 10, 20, 10),
            detection("xy_near", 15, 10, 20, 10),
            detection("xy_far", 16, 10, 20, 10),
            detection("z_far", 10, 10, 32, 10),
        ]

        pairs = {(left, right) for left, right, _, _ in geometric_near_pairs(cells)}

        self.assertIn((0, 1), pairs)
        self.assertNotIn((0, 2), pairs)
        self.assertNotIn((0, 3), pairs)

    def test_continuous_raw_bridge_scores_higher_than_dark_valley(self) -> None:
        left = detection("left", 4, 5, 5, 12)
        right = detection("right", 10, 5, 5, 12)
        connected = np.full((3, 12, 15), 10, dtype=np.uint16)
        connected[1, 3:8, 2:13] = 100
        disconnected = connected.copy()
        disconnected[1, 3:8, 7] = 10

        high = raw_pair_evidence(connected, left, right, 5.0, 10.0)
        low = raw_pair_evidence(disconnected, left, right, 5.0, 10.0)

        self.assertGreater(
            high["background_normalized_bridge_ratio"],
            low["background_normalized_bridge_ratio"],
        )
        self.assertGreater(high["background_normalized_bridge_ratio"], 0.8)


if __name__ == "__main__":
    unittest.main()
