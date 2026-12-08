import csv
import math
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_studio_overcontainment import audit


class StudioGeometryAuditTests(unittest.TestCase):
    def test_rotated_ellipsoid_across_z_and_missing_prediction_frame(self):
        def record(frame, identity, z, *, major=1., label='[]', category=''):
            return dict(file=f't{frame:03d}.tif', nodeId=identity, x=0, y=0, z=z * 4.,
                        displayZ=z, aRadius=major, bRadius=1, cRadius=1,
                        theta_x=0., theta_y=math.pi / 2, theta_z=0.,
                        voxel_size_x=1, voxel_size_y=1, voxel_size_z=4,
                        cellLabels=label, objectCategory=category)

        with tempfile.TemporaryDirectory() as directory:
            prediction = Path(directory) / 'prediction.csv'
            gt = Path(directory) / 'review.csv'
            predictions = [record(1, 'reviewed', 0), record(2, 'large', 0, major=5.)]
            annotations = [record(1, 'reviewed', 0), record(2, 'cell', 0),
                           record(2, 'body', 1, label='["Abnormal Spheroid"]'),
                           record(2, 'uncertain', .5, category='Unknown'), record(3, 'cell', 0)]
            for path, rows in ((prediction, predictions), (gt, annotations)):
                with path.open('w', newline='') as stream:
                    writer = csv.DictWriter(stream, fieldnames=rows[0])
                    writer.writeheader()
                    writer.writerows(rows)
            result = audit(prediction, gt, 1, 2, 3)
            self.assertEqual(result['gt_categories'], {'unlabeled_other': 2, 'explicit_abnormal': 1, 'unknown': 1})
            counts = result['center_matches']['gt_ellipsoid']
            self.assertEqual((counts['predictions'], counts['matched'], counts['missing']), (1, 1, 2))
            self.assertEqual(result['reference_multi_center'], [])
            self.assertEqual(result['prediction_multi_center'][0]['contained'], [
                dict(gt_id='cell', category='unlabeled_other', normalized_radius=0.),
                dict(gt_id='body', category='explicit_abnormal', normalized_radius=.8)])
            self.assertAlmostEqual(result['shape']['median_iou'], .2)
            with self.assertRaisesRegex(ValueError, 'reviewed prefix'):
                audit(prediction, gt, 1, 1, 3)
