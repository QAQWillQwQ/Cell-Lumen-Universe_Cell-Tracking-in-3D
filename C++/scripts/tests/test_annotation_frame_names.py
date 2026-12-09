import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from full_pipeline_review import annotation_frame, prepare_job_inputs
from evaluate_hayes_demo import read_gt
from tiff_sequence_inputs import select_frames
from export_reviewed_extension import frame_of, reviewed_family_color
from export_hayes_studio_review import EXPERIMENTS


class AnnotationFrameTests(unittest.TestCase):
    def test_supported_complete_names(self):
        for name, expected in [('t000.tif', 0), ('t001.tif', 1), ('frame023.tiff', 23),
                               ('SPIMA_t091.tif', 91), ('sample_frame040.TIF', 40),
                               ('image0001.tif', 1), ('001.tif', 1),
                               ('sample_timepoint010_z4.tiff', 10),
                               ('t002c1.tif', 2), ('t003z02.tif', 3), ('acq_t004ch1z09.tif', 4),
                               ('/raw/path/t030.tif', 30)]:
            with self.subTest(name=name):
                self.assertEqual(annotation_frame(name), expected)
                self.assertEqual(frame_of({'file': name}), expected)

    def test_partial_invalid_and_metadata_names_are_rejected(self):
        for name in ['t-1.tif', 't001junk.tif', 't001junk003.tif', 't001c1junk.tif', 't001.txt',
                     'unindexed.tif', '._SPIMA_t001.tif', '-001.tif', 't.tif']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                annotation_frame(name)

    def test_discovery_matches_review_and_evaluation_on_original_names(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('image0001.tif', '0002.tiff', 'image_timepoint003_ch1.tif'):
                (root / name).touch()
            frames, _ = select_frames(root)
            self.assertEqual(list(frames), [1, 2, 3])
            with (root / 'review.csv').open('w', newline='') as stream:
                geometry = dict(x=1, y=2, z=3, aRadius=1, bRadius=1, cRadius=1,
                                voxel_size_x=1, voxel_size_y=1, voxel_size_z=1)
                writer = csv.DictWriter(stream, fieldnames=['file', 'name', *geometry])
                writer.writeheader()
                for frame, path in frames.items():
                    self.assertEqual(annotation_frame(path.name), frame)
                    writer.writerow(dict(file=path.name, name='cell', **geometry))
            records, _ = read_gt(root / 'review.csv', list(frames))
            self.assertEqual(sorted(records), [(1, 'cell'), (2, 'cell'), (3, 'cell')])

    def test_empty_seed_color_keeps_generated_family_color(self):
        self.assertEqual(reviewed_family_color({'lineageColor': ''}, '#12ab34'), '#12ab34')
        self.assertEqual(reviewed_family_color({}, '#12ab34'), '#12ab34')
        self.assertEqual(reviewed_family_color({'lineageColor': '#ABCDEF'}, '#12ab34'), '#ABCDEF')

    def test_malformed_seed_color_is_not_silently_replaced(self):
        for color in ['red', '#xyzxyz', '#123', '#123456junk']:
            with self.subTest(color=color), self.assertRaises(ValueError):
                reviewed_family_color({'lineageColor': color}, '#12ab34')

    def test_snapshot_keeps_prefix_values_and_never_passes_future_rows(self):
        with tempfile.TemporaryDirectory(dir=EXPERIMENTS) as directory:
            root = Path(directory)
            source = root/'source.csv'
            rows = [dict(file=f't{f:03d}.tif', name=f'object{f}', notes='kept exactly')
                    for f in range(1, 4)]
            with source.open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0])
                writer.writeheader(); writer.writerows(rows)
            digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
            before = source.read_bytes()
            output = root/'snapshot'; output.mkdir()
            def prepare(path, anchor, location):
                with Path(path).open(newline='', encoding='utf-8-sig') as stream:
                    self.assertEqual(list(csv.DictReader(stream)), rows[:2])
                self.assertEqual(anchor, 2)
                location.mkdir(parents=True)
                for name in ['seed.json', 'export_identity_mapping.json']:
                    (location/name).write_text('{}')
            with patch('prepare_reviewed_boundary.prepare', side_effect=prepare):
                job, _, _ = prepare_job_inputs(dict(name='Pos4', initialization='reviewed_boundary',
                    reviewed_boundary=dict(frame=2, csv=str(source))), output, digest, None)
            self.assertEqual(source.read_bytes(), before)
            self.assertNotEqual(job['reviewed_boundary']['csv_sha256'], digest(source))


if __name__ == '__main__':
    unittest.main()
