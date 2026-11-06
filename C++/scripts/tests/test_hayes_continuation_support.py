import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hayes_joint.continuation import continuation_support


class ObservedContinuationTests(unittest.TestCase):
    def test_uses_an_actual_continuation_and_attenuates_pose_disagreement(self):
        def make_frame(f, positions):
            return dict(frame=f, cells=[dict(cell_id=name, center_xyz=[x,0,0],
                        shape_matrix=np.eye(3).tolist()) for name,x in positions])
        parents = make_frame(1, [("a",0), ("b",10)])
        children = make_frame(2, [("a",1), ("d",12), ("e",8)])
        edges = [dict(from_frame=1, to_frame=2, from_cell_id=pid, to_cell_id=cid, kind=kind)
                 for pid,cid,kind in [("a","a","continuation"),("b","d","division"),("b","e","division")]]
        reference = dict(frames=[parents,children], edges=edges)
        support = continuation_support([parents,children], reference)
        self.assertEqual(support[2], {"a": 1.0})
        changed = make_frame(2, [("track",3), ("d",12), ("e",8)])
        attenuated = continuation_support([parents,changed], reference)
        self.assertGreater(attenuated[2]["a"], 0.)
        self.assertLess(attenuated[2]["a"], 1.)
