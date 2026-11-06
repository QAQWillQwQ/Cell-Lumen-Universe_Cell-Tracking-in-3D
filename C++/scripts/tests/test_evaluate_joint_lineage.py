import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_joint_lineage import evaluate


class SparseClassScoringTests(unittest.TestCase):
    def test_presence_and_sparse_abnormal_status_are_independent(self):
        with tempfile.TemporaryDirectory() as folder:
            prediction = Path(folder) / 'lineage.json'
            reference = Path(folder) / 'reference.csv'
            frames, gt_rows = [], []
            for number in (1, 2):
                cells = []
                for k, x in [('A', 7.), ('B', 16.)]:
                    gt_rows.append(dict(file=f't{number:03}.tif', nodeId=k, x=x, y=4, z=8,
                                        aRadius=1., bRadius=1., cRadius=4., voxel_size_x=1., voxel_size_y=1.,
                                        voxel_size_z=4., cellLabels='["Abnormal Spheroid"]' if k == 'A' and number == 1 else '[]'))
                    cells.append(dict(cell_id=k, center_xyz=[x, 4., 2.], shape_matrix=[[1,0,0],[0,1,0],[0,0,1]],
                                      cellLabels=['Abnormal Spheroid'] if k == 'A' else []))
                frames.append(dict(frame=number, cells=cells))
            edges = [dict(from_frame=1, to_frame=2, from_cell_id=k, to_cell_id=k, kind='continuation') for k in 'AB']
            prediction.write_text(json.dumps(dict(frames=frames, edges=edges, coordinate_system=dict(
                units='raw_voxel', order='xyz', spacing_xyz=[1,1,4]))))
            with reference.open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=gt_rows[0]); writer.writeheader(); writer.writerows(gt_rows)
            report = evaluate(prediction, reference)
            center_counts = lambda mode: report[mode]['gt_ellipsoid']['centers']
            self.assertEqual(center_counts('all_rows')['matched'], 4)
            self.assertEqual(center_counts('geometry')['matched'], 3)
            self.assertEqual(center_counts('normal')['missing'], 1)
            self.assertEqual(center_counts('sensitivity')['missing'], 0)
            self.assertEqual(report['category_coverage']['explicit_abnormal_tag_hits'], 1)
            self.assertEqual(report['category_coverage']['proposed_tags_on_never_tagged_identity'], [])
            self.assertEqual(report['matched_shape_iou']['median'], 1.)
            self.assertEqual(report['predicted_contacts']['intersection_count'], 0)
