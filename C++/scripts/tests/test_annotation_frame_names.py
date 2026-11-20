import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from full_pipeline_review import annotation_frame, prepare_job_inputs
from export_reviewed_extension import frame_of, reviewed_family_color
from export_hayes_studio_review import EXPERIMENTS


class AnnotationFrameTests(unittest.TestCase):
    def test_supported_complete_names(self):
        for name, expected in [('t001.tif', 1), ('frame023.tiff', 23),
                               ('SPIMA_t091.tif', 91), ('sample_frame040.TIF', 40),
                               ('/raw/path/t030.tif', 30)]:
            with self.subTest(name=name):
                self.assertEqual(annotation_frame(name), expected)
                self.assertEqual(frame_of({'file': name}), expected)

    def test_partial_invalid_and_metadata_names_are_rejected(self):
        for name in ['t000.tif', 't-1.tif', 't001junk.tif', 't001.txt',
                     'notaframe001.tif', '._SPIMA_t001.tif', '001.tif', 't.tif']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                annotation_frame(name)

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
