"""Regression checks for provenance: relinking renames identities independently of geometry."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_joint.birth_shape import refine_retimed_extents
from hayes_joint.pose import refine_native_poses


class JointShapeTests(unittest.TestCase):
    def test_translated_birth_uses_current_signal_after_identity_rename(self):
        center = [24.0, 24.0, 8.0]
        tensor = np.diag([100.0, 100.0, 16.0])
        native = dict(
            cell_id="d", center_xyz=center, shape_matrix=(0.49 * tensor).tolist()
        )
        body = dict(
            cell_id="new_track_ID", center_xyz=center, shape_matrix=tensor.tolist()
        )
        geometry = dict(frames=[dict(frame=1, cells=[body])])
        z, y, x = np.indices((18, 48, 48))
        inner = (x - 24) ** 2 / 49 + (y - 24) ** 2 / 49 + (z - 8) ** 2 / (0.49 * 16)
        image = 100.0 * np.exp(-np.maximum(inner - 1.0, 0.0) * 8.0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "detections.json"
            path.write_text(json.dumps(dict(cells=[native])))
            manifest = dict(
                coordinate_system=dict(spacing_xyz=[1, 1, 4]),
                settings=dict(roi_extent_multiplier=1.5),
                frames=[
                    dict(
                        frame=1,
                        detections_path=path.name,
                        detection_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    )
                ],
            )
            record = dict(
                frame=1, applied=True, children=["old_track_ID"], cells=[body.copy()]
            )
            result, evidence = refine_retimed_extents(
                geometry, [record], manifest, folder, lambda _: image
            )
            self.assertTrue(evidence[0]["accepted"])
            np.testing.assert_allclose(
                result["frames"][0]["cells"][0]["shape_matrix"], native["shape_matrix"]
            )
            self.assertEqual(
                geometry["frames"][0]["cells"][0]["shape_matrix"], tensor.tolist()
            )
            missing = dict(record, cells=[dict(body, center_xyz=[25.0, 24.0, 8.0])])
            unchanged, events = refine_retimed_extents(
                geometry, [missing], manifest, folder, lambda _: image
            )
            self.assertEqual(unchanged, geometry)
            self.assertEqual(events, [])

    def test_reused_id_with_different_center_cannot_claim_native_source(self):
        body = dict(
            cell_id="same", center_xyz=[9.0, 9.0, 9.0], shape_matrix=np.eye(3).tolist()
        )
        old = dict(body, center_xyz=[4.0, 4.0, 4.0], source_candidate_ids=["d"])
        geom = dict(frames=[dict(frame=1, cells=[body])])
        hierarchy = dict(frames=[dict(frame=1, cells=[old])])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "detections.json"
            path.write_text(json.dumps(dict(cells=[dict(old, cell_id="d")])))
            manifest = dict(
                coordinate_system=dict(spacing_xyz=[1, 1, 4]),
                settings=dict(roi_extent_multiplier=1.5),
                frames=[
                    dict(
                        frame=1,
                        detections_path=path.name,
                        detection_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    )
                ],
            )
            result, evidence = refine_native_poses(
                geom, hierarchy, manifest, folder, None
            )
            self.assertEqual(result, geom)
            self.assertEqual(evidence["eligible"], 0)
