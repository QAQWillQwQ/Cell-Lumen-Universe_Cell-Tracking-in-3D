import itertools
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_texture_runtime import frame_poses, path_marginals


class TextureCenterTests(unittest.TestCase):
    def test_path_masses_match_enumerating_all_paths(self):
        rows = [
            dict(transition=[[0, 0]], emission=[.7, -.2]),
            dict(transition=[[1, -2], [3, 0]], emission=[-.1, .4]),
            dict(transition=[[2], [-1]], emission=[0]),
        ]
        expected = [np.zeros(len(row["emission"])) for row in rows]
        for path in itertools.product(range(2), range(2), range(1)):
            previous, score = 0, 0.
            for choice, row in zip(path, rows):
                score += row["transition"][previous][choice] + row["emission"][choice]
                previous = choice
            for frame, choice in enumerate(path):
                expected[frame][choice] += np.exp(score)
        for measured, brute_force in zip(path_marginals(rows), expected):
            np.testing.assert_allclose(measured, brute_force / brute_force.sum())

    def test_two_tracks_share_one_source_mass(self):
        cells = [dict(cell_id=str(i), center_xyz=[x, 0., 0.], shape_matrix=np.eye(3).tolist())
                 for i, x in enumerate([0., 20.])]
        evidence = {cell["cell_id"]: (dict(ids=[None, "peak"], centers=[cell["center_xyz"], [10.,0.,0.]]),
                                      np.array([.2, .8])) for cell in cells}
        result = frame_poses(cells, evidence)
        self.assertEqual([x["center_xyz"][0] for x in result], [5., 15.])
        self.assertEqual([x["center_xyz"][0] for x in cells], [0., 20.])
