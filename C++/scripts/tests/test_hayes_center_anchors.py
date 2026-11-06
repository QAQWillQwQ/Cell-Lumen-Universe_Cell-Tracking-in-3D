import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_joint.center_anchors import refine_centers


class NativeCenterTests(unittest.TestCase):
    def test_bracketed_merge_preserves_identity_and_requires_intact_native_data(self):
        def body(name, x):
            return dict(cell_id=name, center_xyz=[x, 0., 0.], shape_matrix=np.eye(3).tolist())
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            records, history, final = [], [], []
            for f, positions in enumerate(([0.], [0., 10.], [0.], [0.]), 1):
                sources = [body(str(i), x) for i, x in enumerate(positions)]
                pose = body("tracked", 5. if f == 2 else 0.)
                final.append(dict(frame=f, cells=[pose]))
                history.append(dict(frame=f, cells=[dict(pose, source_candidate_ids=[s["cell_id"] for s in sources])]))
                content = json.dumps(dict(cells=sources)).encode()
                filename = f"f{f}.json"
                (folder / filename).write_bytes(content)
                records.append(dict(frame=f, detections_path=filename, detection_sha256=hashlib.sha256(content).hexdigest()))
            lineage = dict(frames=final, edges=["preserved"])
            args = (dict(frames=history), dict(frames=records), folder)
            corrected, evidence = refine_centers(lineage, *args)
            self.assertEqual([r["frame"] for r in evidence], [2])
            self.assertLess(corrected["frames"][1]["cells"][0]["center_xyz"][0], 1.)
            self.assertEqual(lineage["frames"][1]["cells"][0]["center_xyz"][0], 5.)
            self.assertEqual(corrected["edges"], lineage["edges"])
            self.assertEqual(corrected["frames"][1]["cells"][0]["cell_id"], "tracked")
            history[2]["cells"][0]["source_candidate_ids"] = []
            history[3]["cells"][0]["source_candidate_ids"] = []
            self.assertEqual(refine_centers(lineage, *args)[1], [])
            (folder / "f2.json").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                refine_centers(lineage, *args)
