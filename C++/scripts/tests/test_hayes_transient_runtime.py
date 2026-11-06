from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_transient_runtime import (
    classify_independent_lights,
    replace_transient_splits,
    review_single_successors,
)


def cell(key, x):
    return dict(
        cell_id=key, center_xyz=[x, 10.0, 10.0], shape_matrix=np.eye(3).tolist()
    )


def fixture():
    frames = [
        [cell("m", 10.0)],
        [cell("a", 8.0), cell("b", 12.0)],
        [cell("b", 11.0)],
        [cell("l", 9.0), cell("r", 13.0)],
    ]
    edges = [
        (1, "m", "a", "division"),
        (1, "m", "b", "division"),
        (2, "b", "b", "continuation"),
        (3, "b", "l", "division"),
        (3, "b", "r", "division"),
    ]
    return dict(
        frames=[dict(frame=i + 1, cells=cs) for i, cs in enumerate(frames)],
        edges=[
            dict(from_frame=i, to_frame=i + 1, from_cell_id=a, to_cell_id=b, kind=k)
            for i, a, b, k in edges
        ],
    )


class SingleSuccessorTests(unittest.TestCase):
    def test_correction_keeps_future_division_and_mother_identity(self):
        seq = fixture()
        edit = dict(
            frame=2,
            parent="m",
            lost="a",
            surviving="b",
            accepted=True,
            center_xyz=[10.0, 10.0, 10.0],
            shape_matrix=np.eye(3).tolist(),
        )
        result = replace_transient_splits(seq, [edit])
        ids = [[c["cell_id"] for c in fr["cells"]] for fr in result["frames"]]
        self.assertEqual(ids, [["m"], ["m"], ["m"], ["l", "r"]])
        self.assertEqual(
            [c["parent_id"] for c in result["frames"][-1]["cells"]], ["m", "m"]
        )
        self.assertEqual(
            [e["kind"] for e in result["edges"]],
            ["continuation", "continuation", "division", "division"],
        )
        self.assertEqual(len(seq["frames"][1]["cells"]), 2)

    def test_missing_sister_at_image_edge_is_retained(self):
        seq = fixture()
        seq["frames"][1]["cells"][0]["center_xyz"][0] = 0.0
        meta = dict(
            frames=[dict(frame=i, shape_zyx=[25] * 3) for i in range(1, 5)],
            coordinate_system={"spacing_xyz": [1.0, 1.0, 1.0]},
        )
        result = review_single_successors(seq, meta, None, None)
        self.assertEqual(len(result), 1)
        self.assertFalse(result[0]["accepted"])
        self.assertIn("boundary", result[0]["reason"])
        self.assertEqual(replace_transient_splits(seq, result), seq)

    def test_failed_registration_cannot_trigger_merge(self):
        seq = fixture()
        meta = dict(
            frames=[dict(frame=i, shape_zyx=[25] * 3) for i in range(1, 5)],
            coordinate_system={"spacing_xyz": [1.0, 1.0, 1.0]},
        )
        row = dict(
            cell=cell("b", 11.0),
            shift_xyz=[0.0] * 3,
            success=False,
            after={"gain": 0.0, "normalized_mse": 1.0},
        )
        result = review_single_successors(
            seq, meta, None, lambda f: {"full_local": [row], "full_coarse": [row]}
        )
        self.assertEqual(len(result), 1)
        self.assertFalse(result[0]["accepted"])

    def test_lower_cost_unrelated_registration_does_not_veto_family(self):
        seq = fixture()
        meta = dict(
            frames=[dict(frame=i, shape_zyx=[25] * 3) for i in range(1, 5)],
            coordinate_system={"spacing_xyz": [1.0, 1.0, 1.0]},
        )

        def fit(shift, error):
            return dict(
                cell=cell("b", 11.0 + shift),
                shift_xyz=[shift, 0.0, 0.0],
                success=True,
                after=dict(gain=1.0, normalized_mse=error),
            )

        z, y, x = np.indices((25, 25, 25))
        image = np.exp(-((x - 10.0) ** 2 + (y - 10.0) ** 2 + (z - 10.0) ** 2) / 8.0)
        review = review_single_successors(
            seq,
            meta,
            lambda f: image,
            lambda f: {"full_local": [fit(-3.0, 0.6)], "full_coarse": [fit(10.0, 0.4)]},
        )
        trial = review[0]
        self.assertTrue(trial["accepted"])
        self.assertEqual(
            [r["touches_family"] for r in trial["registrations"]], [True, False]
        )
        self.assertAlmostEqual(trial["registration_uncertainty"] ** 2, 0.6)

    def test_moving_light_annotation_preserves_daughters_and_first_frame(self):
        seq = fixture()
        seq["frames"][1]["cells"].append(cell("independent", 21.0))
        daughter = seq["frames"][1]["cells"][0]
        daughter.update(
            cellLabels=["Abnormal Spheroid", "keep"],
            abnormal_review={"status": "needs_review"},
        )
        # The same strong motion evidence means different things for an independent
        # appearance and a cell whose earlier history is outside the acquisition.
        features = {
            k: dict(robust_z=[0.0, 0.0, v, 0.0, 0.0], frames=list(range(8)))
            for k, v in [
                ("m", 60.0),
                ("independent", 60.0),
                ("a", -1.0),
                ("b", 0.0),
                ("l", 1.0),
                ("r", 2.0),
            ]
        }
        changed = classify_independent_lights(seq, features)
        self.assertEqual(changed["edges"], seq["edges"])
        self.assertNotIn("cellLabels", changed["frames"][0]["cells"][0])
        self.assertEqual(changed["frames"][1]["cells"][0]["cellLabels"], ["keep"])
        self.assertEqual(
            changed["frames"][1]["cells"][0]["abnormal_review"]["status"],
            "conflict_with_division_requires_review",
        )
        self.assertEqual(
            changed["frames"][1]["cells"][-1]["cellLabels"], ["Abnormal Spheroid"]
        )
        self.assertEqual(daughter["cellLabels"], ["Abnormal Spheroid", "keep"])

    def test_distinct_observed_daughters_are_protected(self):
        seq = fixture()
        seq["frames"][2]["cells"].append(cell("a", 7.0))
        seq["edges"].append(
            dict(
                from_frame=2,
                from_cell_id="a",
                to_frame=3,
                to_cell_id="a",
                kind="continuation",
            )
        )
        meta = dict(
            frames=[dict(frame=i, shape_zyx=[25] * 3) for i in range(1, 5)],
            coordinate_system={"spacing_xyz": [1.0, 1.0, 1.0]},
        )
        self.assertEqual(review_single_successors(seq, meta, None, None), [])
