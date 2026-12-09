import csv
from pathlib import Path
import tempfile
import unittest
import shutil

import numpy as np
from scipy.spatial.transform import Rotation
import yaml

from evaluate_hayes_demo import read_gt
from full_pipeline_review import freeze_profile_chain
from pipeline_voxel_calibration import acquisition_metric, calibrated_prefix, csv_geometry_metric, freeze_acquisition_profile
from run_cell_universe_pipeline import resolve, sha
from acquisition_native_detector import resample_lateral_grid, restore_acquisition_csv, verify_native_basis
from hayes_hierarchy_runtime import read_native_csv


class VoxelCalibrationTests(unittest.TestCase):
    def test_native_and_downstream_profiles_use_the_same_frozen_metric(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'scripts').mkdir()
            adapter = Path(__file__).resolve().parents[1] / 'acquisition_native_detector.py'
            shutil.copy2(adapter, root / 'scripts' / adapter.name)
            delegate = dict(path='celluniverse://scripts/native.py', sha256='a' * 64)
            native = root / 'original.yaml'
            native.write_text(yaml.safe_dump({'simulation': {'z_scaling': 7},
                'cell_lumen': {'minOutputCenterZScaled': 42., 'maxOutputCenterZScaled': -1., 'zCenterOffsetScaled': 3.5},
                'profiles': [{'physicalZScale': 4, 'finalImageShapeOutputVoxelZScale': 4}]}))
            baseline = root / 'baseline.yaml'
            baseline_uri = 'celluniverse://baseline.yaml'
            baseline.write_text(yaml.safe_dump({'hayes_demo': {'spacing_xyz': [1, 1, 4], 'binary': delegate,
                'source_config': {'path': 'celluniverse://original.yaml', 'sha256': sha(native)}}}))
            original = (sha(native), sha(baseline))
            upstream = root / 'joint.yaml'
            upstream.write_text(yaml.safe_dump(dict(schema='cell_lumen_joint_body_v1',
                base_profile=baseline_uri, base_profile_sha256=sha(baseline))))
            derived, pins = freeze_acquisition_profile(baseline, native, root, [.2, .2, 1.25], sha)
            final, downstream = freeze_profile_chain('celluniverse://joint.yaml', root, 'incremental', resolve,
                sha, baseline_binding=(baseline_uri,derived))
            for relative, entry in {**pins, **downstream}.items():
                self.assertEqual(sha(root / relative), entry['sha256'])
            section = yaml.safe_load(resolve(derived,root).read_text())['hayes_demo']
            self.assertEqual(section['spacing_xyz'], [1, 1, 6.25])
            detector = yaml.safe_load(resolve(section['source_config']['path'],root).read_text())
            self.assertEqual(detector['profiles'][0]['finalImageShapeOutputVoxelZScale'], 6.25)
            self.assertEqual(detector['simulation']['z_scaling'], 6.25)
            self.assertEqual(detector['cell_lumen'], dict(minOutputCenterZScaled=37.5,
                                                         maxOutputCenterZScaled=-1., zCenterOffsetScaled=3.125))
            self.assertEqual(detector['acquisition_detector']['delegate'], delegate)
            self.assertEqual(section['binary']['sha256'], sha(adapter))
            joint = yaml.safe_load(resolve(final,root).read_text())
            self.assertEqual((joint['base_profile'],joint['base_profile_sha256']), (derived,sha(resolve(derived,root))))
            self.assertEqual((sha(native),sha(baseline)), original)

    def test_rotated_start_cell_keeps_its_saved_display_basis(self):
        row = dict(file='t007.tif', name='A', x='4', y='3', z='10', displayZ='5',
                   aRadius='5', bRadius='3', cRadius='1.5', theta_x='.3', theta_y='.5',
                   theta_z='.9', annotationZScale='2')
        config = dict(voxel_spacing_xyz=[.2,.2,1.25], voxel_calibration_source='metadata')
        fields, rows = calibrated_prefix(list(row), [row], config)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'seed.csv'
            with path.open('w',newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            geometry, _ = read_gt(path,[7])
        cell = geometry[(7,'A')]
        self.assertEqual(row['voxelCalibrationSource'],'metadata')
        self.assertEqual(float(row['voxel_size_z']),1.25)
        self.assertEqual(list(cell['center']),[4,3,5])
        basis = np.diag([1.,1.,.5]) @ Rotation.from_euler('xyz',[.3,.5,.9]).as_matrix()
        np.testing.assert_allclose(cell['tensor'], basis @ np.diag([25,9,2.25]) @ basis.T)

    def test_rounded_legacy_spacing_preserves_saved_geometry_basis(self):
        row = dict(file='t000.tif', voxel_size_x='.163', voxel_size_y='.163', voxel_size_z='.65')
        cfg = dict(voxel_spacing_xyz=[.1625,.1625,.65], voxel_calibration_source='metadata')
        fields, _ = calibrated_prefix(list(row), [row], cfg)
        self.assertIn('annotationZScale', fields)
        self.assertAlmostEqual(float(row['annotationZScale']), .65 / .163)
        self.assertEqual(csv_geometry_metric(row), cfg['voxel_spacing_xyz'])
        self.assertEqual(row['voxelCalibrationSource'], 'metadata')
        with self.assertRaisesRegex(ValueError, 'differs from acquisition'):
            calibrated_prefix(fields, [dict(row, voxel_size_z='1')], cfg)

    def test_missing_measurement_uses_preset_and_xyz_measurements_are_preserved(self):
        self.assertIsNone(acquisition_metric({'voxel_calibration_source':'preset'}))
        self.assertEqual(acquisition_metric({'voxel_spacing_xyz':[.1625,.1625,.65]}),(.1625,.1625,.65))
        self.assertEqual(acquisition_metric(dict(voxel_calibration_source='relative',voxel_ratio_xyz=[2,2,9])),(2,2,9))
        self.assertEqual(csv_geometry_metric(dict(voxelCalibrationSource='relative',voxelDisplayRatioXYZ='2:2:9')),[2,2,9])
        self.assertEqual(acquisition_metric({'voxel_spacing_xyz':[.25,.3,.125]}),(.25,.3,.125))

    def test_fitted_and_fallback_rows_require_one_reported_native_basis(self):
        for scale in (4., 7., 1/.09):
            log = (f'[CellLumen Dataset] profile=example effective_z_scaling={scale:g}\n'
                   f'[CellLumen FinalImageShapeRefine] enabled=1 fitted=2 fallback=1 output_z_scale={scale:g}\n')
            verify_native_basis(log, scale)
            verify_native_basis(log.splitlines()[0], scale)
            with self.assertRaisesRegex(ValueError, 'Expected native Z'):
                verify_native_basis(log.replace(f'output_z_scale={scale:g}', 'output_z_scale=3'), scale)

    def test_lateral_resampling_preserves_centers_and_rotated_axes_in_original_voxels(self):
        import tifffile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'original.tif'
            grid = root / 'native.tif'
            volume = np.indices((4,9,7))[2].astype(np.float32)
            tifffile.imwrite(source, volume, photometric='minisblack')
            factors = [1.6,2.7]
            dims = resample_lateral_grid(source, grid, factors)
            transformed = tifffile.imread(grid)
            self.assertEqual(tuple(dims), transformed.shape)
            self.assertEqual(dims[0], 4)
            self.assertAlmostEqual(transformed[1,4,6], 6/factors[0], places=5)
            native = root / 'cells.csv'
            with native.open('w',newline='') as out:
                writer = csv.writer(out)
                writer.writerow(['name','x','y','z','majorRadius','bRadius','minorRadius','theta_x','theta_y','theta_z'])
                writer.writerow(['a',6,4,1,8,4,2,.1,.25,-.6])
                writer.writerow(['b',4,6,2,3,9,2,0,0,0])
            output = root / 'restored.csv'
            restore_acquisition_csv(native, output, factors)
            log = '[CellLumen Dataset] profile=sample effective_z_scaling=1'
            bodies, _ = read_native_csv(output, log, 1)
            original, _ = read_native_csv(native, log, 1)
            metric = np.diag([1/factors[0],1/factors[1],1.])
            for actual, expected in zip(bodies,original):
                np.testing.assert_allclose(actual['center_xyz'],metric@expected['center_xyz'])
                np.testing.assert_allclose(actual['shape_matrix'],metric@expected['shape_matrix']@metric)
