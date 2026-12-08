"""Check the full Pos4 development profile through its frozen source installation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from run_cell_universe_pipeline import read_config, snapshot_files


class OvercontainmentProfileBindingTests(unittest.TestCase):
    def test_renamed_dispatch_loads_from_new_snapshot_without_original_installation(self):
        cpp = Path(__file__).resolve().parents[2]
        workflows = cpp / 'config/Algorithm_Yaml/Cell_Universe_Full_Pipline'
        version = 'PersistentBasinEndpointReview_20261201.1421'
        release = workflows / 'Development' / version
        dispatch = release / f'Cell_illuminate_{version}.yaml'
        old = workflows / 'Current_Best/Cell_illuminate_ReviewedBoundaryRuns_20261119.2117.yaml'
        before = set(snapshot_files(cpp, read_config(old, cpp)))
        after = set(snapshot_files(cpp, read_config(dispatch, cpp)))
        self.assertEqual(after - before, set((release / 'Profiles').glob('*.yaml')))
        self.assertTrue(before <= after)

        with tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT')) as tmp:
            frozen = Path(tmp).resolve() / 'installation'
            for source in after:
                target = frozen / source.relative_to(cpp)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            renamed = Path(tmp) / 'arbitrary_name.yaml'
            shutil.copyfile(dispatch, renamed)
            check = """
from pathlib import Path
import sys
import yaml
from refresh_development_profiles import validate_runtime_profiles
from run_cell_universe_pipeline import freeze_profile_chain, read_config, resolve, sha
from hayes_tracking import scene_source_basins, scene_source_review, shared_endpoint
dispatch, cpp = map(Path, sys.argv[1:])
config = read_config(dispatch, cpp)
assert validate_runtime_profiles(dispatch, cpp)['same_baseline']
assert freeze_profile_chain(config['final_profile'], cpp, 'incremental', resolve, sha) == (config['final_profile'], {})
baseline = yaml.safe_load(resolve(config['baseline_profile'], cpp).read_bytes())
final = yaml.safe_load(resolve(config['final_profile'], cpp).read_bytes())
assert baseline['hayes_demo']['optimization']['merge_source_review'] == 'persistent_image_basins'
assert final['shared_endpoint_recenter'] == 'bounded_unique_peak'
modules = (scene_source_basins, scene_source_review, shared_endpoint)
assert all(Path(module.__file__).resolve().is_relative_to(cpp) for module in modules)
"""
            result = subprocess.run(
                [sys.executable, '-B', '-c', check, str(renamed), str(frozen)],
                cwd=frozen / 'scripts', env=dict(os.environ, PYTHONPATH=str(frozen / 'scripts')),
                text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
