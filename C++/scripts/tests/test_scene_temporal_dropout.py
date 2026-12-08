"""Exercise registered continuity, abstention, native ownership and profile binding."""
from copy import deepcopy
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
import yaml

from hayes_tracking.scene_dropout import GeometryOutsideImage, displaced_observations, review_temporal_dropouts
from hayes_tracking.scene_evidence import compare_scenes


def body(name, center, radii=(3, 3, 3)):
    return dict(cell_id=name, center_xyz=list(center), shape_matrix=np.diag(np.square(radii)).tolist())


class TemporalDropoutTests(unittest.TestCase):
    def setUp(self):
        self.parents = [body('A', [22, 16, 14]), body('B', [14, 16, 14])]
        self.native = [body('observed', [22, 16, 14])]
        self.chosen = [
            dict(hypothesis_id='A_dropped', parent_index=0, kind='disappearance', source_indices=[], cells=[]),
            dict(hypothesis_id='B_observed', parent_index=1, kind='continuation', source_indices=[0],
                 cells=self.native),
        ]
        self.settings = dict(temporal_dropout_review='registered_independent_tracks',
                             search_radius_multiplier=2.0, roi_extent_multiplier=2.0,
                             screen_voxels=3000, unobserved_penalty=.15)
        self.spacing = np.ones(3)
        self.history = Mock(return_value=dict(complete=True, separated=True, frames=[dict(saddle=.1)]))
        self.score = Mock(side_effect=lambda *_: (dict(total=1.), {}))
        z, y, x = np.mgrid[:32,:36,:40]
        def gaussian(cx):
            return np.exp(-((x-cx)**2 + (y-16)**2 + (z-14)**2)/5.)
        self.previous = gaussian(22) + .85*gaussian(14)
        self.current = gaussian(22) + .85*gaussian(13)

    def run_review(self, compare=compare_scenes):
        return review_temporal_dropouts(self.current, self.parents, self.native, self.chosen,
            self.settings, self.spacing, compare, self.history, self.score, lambda:self.previous)

    def test_real_images_restore_one_source_and_two_prior_ids(self):
        original = deepcopy(self.chosen)
        selected, generated, audit = self.run_review()
        self.assertTrue(audit['changed'])
        self.assertEqual(self.chosen, original)
        self.assertEqual([o['kind'] for o in selected], ['continuation', 'unobserved_continuation'])
        self.assertEqual([o['source_indices'] for o in selected], [[0], []])
        self.assertEqual([o['parent_index'] for o in selected], [0, 1])
        self.assertEqual(len(generated), 2)
        fitted = selected[1]['cells'][0]
        self.assertLess(np.linalg.norm(np.subtract(fitted['center_xyz'], [13,16,14])), 1)
        self.assertEqual(fitted['shape_matrix'], self.parents[1]['shape_matrix'])
        self.assertAlmostEqual(selected[1]['terms']['total'], 1.15)

    def test_dark_disappeared_body_is_not_carried_by_history_alone(self):
        self.current = np.zeros_like(self.current)
        selected, generated, _ = self.run_review()
        self.assertFalse(generated)
        self.assertEqual(self.chosen, selected)

    def test_competing_parent_or_protected_selection_bypasses_registration(self):
        self.assertFalse(list(displaced_observations(self.parents,self.native,self.chosen,{'A_dropped'})))
        self.parents.append(body('other', [23,16,14]))
        self.assertFalse(list(displaced_observations(self.parents,self.native,self.chosen,set())))

    def test_reviewed_seed_alone_cannot_create_missing_current_geometry(self):
        self.history.return_value = dict(complete=True, separated=False, reviewed_independent_boundary=True,
                                         frames=[dict(saddle=0)])
        with patch('hayes_tracking.scene_dropout._register_previous') as register:
            selected, generated, _ = self.run_review()
        register.assert_not_called()
        self.assertEqual(selected,self.chosen)
        self.assertFalse(generated)

    def test_partial_infeasible_reassignment_preserves_both_old_choices(self):
        self.score.side_effect = [(dict(total=1.),{}), GeometryOutsideImage()]
        selected, generated, audit = self.run_review()
        self.assertEqual(selected,self.chosen)
        self.assertFalse(generated)
        self.assertFalse(audit['changed'])

    def test_old_owner_center_cannot_move_onto_another_selected_body(self):
        self.chosen.append(dict(hypothesis_id='nearby_birth', kind='birth', parent_index=None,
                                source_indices=[1], cells=[body('nearby', [13,16,14])]))
        self.native.append(self.chosen[-1]['cells'][0])
        self.chosen[1]['cells'] = [self.native[0]]
        compare=Mock()
        selected, generated, _ = self.run_review(compare)
        compare.assert_not_called()
        self.assertFalse(generated)
        self.assertEqual(selected,self.chosen)


class TemporalProfileBindingTests(unittest.TestCase):
    def test_relocated_dispatch_uses_same_bundled_profile_at_both_ends(self):
        from run_cell_universe_pipeline import read_config, snapshot_files
        cpp = Path(__file__).resolve().parents[2]
        dispatch = cpp/'config/experimental/Cell_illuminate_TemporalOwnershipReview_20261207.1939.yaml'
        template = yaml.safe_load(dispatch.read_text())
        self.assertTrue(template['session_inputs_required'])
        self.assertNotIn('/Volumes/', dispatch.read_text())
        self.assertNotIn('/Users/', dispatch.read_text())
        with self.assertRaisesRegex(ValueError, 'provide the batch settings'):
            read_config(dispatch, cpp)
        sources = snapshot_files(cpp, template) + [
            cpp/'config/native_pipeline/StudioSchema.csv',
            cpp/'scripts/validation/volume_review_20261118/calibration_policy.json',
        ]
        with tempfile.TemporaryDirectory(dir=os.environ.get('CELLUNIVERSE_TEST_ROOT')) as tmp:
            install = Path(tmp).resolve()/'engine'
            for path in sources:
                target = install/path.relative_to(cpp)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
            renamed = Path(tmp)/'renamed.yaml'
            shutil.copyfile(dispatch, renamed)
            script = """
from pathlib import Path
import sys, yaml
from refresh_development_profiles import validate_runtime_profiles
from run_cell_universe_pipeline import resolve
from hayes_tracking import scene_dropout
import json, numpy as np, tifffile, assisted_pipeline as assisted
dispatch, root = map(Path, sys.argv[1:])
assert validate_runtime_profiles(dispatch, root)['same_baseline']
cfg=yaml.safe_load(dispatch.read_text())
settings=yaml.safe_load(resolve(cfg['baseline_profile'],root).read_text())['hayes_demo']['optimization']
assert settings['temporal_dropout_review']=='registered_independent_tracks'
assert settings['split_peak_review']=='persistent_unimodal_flank'
assert Path(scene_dropout.__file__).is_relative_to(root)
folder=dispatch.parent/'microscope'
folder.mkdir()
tifffile.imwrite(folder/'SPIMA_t001.tif', np.ones((6,12,12),dtype=np.uint16), photometric='minisblack')
project=dispatch.parent/'session'
config_path=dispatch.parent/'run.json'
config_path.write_text(json.dumps(dict(schema=assisted.SCHEMA, dataset='test', start=1,end=1,
    output_root=str(project),input_dir=str(folder),engine_yaml=str(dispatch),
    studio_source=str(dispatch.parent/'studio-reader'))))
result=assisted.prepare(config_path,root)
assert result['state']=='ready',result
plan=assisted.read(assisted.run_path(project,'engine')/'plan.json')
assert plan['jobs'][0]['raw_images'][0]['path']==str(folder/'SPIMA_t001.tif')
assert Path(plan['cpp_root']).is_relative_to(project)
assert plan['python']==sys.executable
assert plan['export']['studio_source']==str(dispatch.parent/'studio-reader')
detached_worker = dispatch.with_name('external_worker.yaml')
detached_worker.write_text(yaml.safe_dump(dict(cfg, python='/outside/worker')))
assert 'python' not in assisted.load_engine_profile(str(detached_worker),root)[0]
for name, values in (('external_resource', dict(baseline_profile='/outside/model.yaml')),
                     ('historical_batch', dict(session_inputs_required=False))):
    other = dispatch.with_name(name + '.yaml')
    other.write_text(yaml.safe_dump(dict(cfg, **values)))
    try:
        assisted.load_engine_profile(str(other), root)
    except ValueError:
        pass
    else:
        raise AssertionError('untrusted profile was accepted')
"""
            result = subprocess.run([sys.executable,'-B','-c',script,str(renamed),str(install)],
                                    cwd=install/'scripts', env=dict(os.environ,PYTHONPATH=str(install/'scripts'),
                                        CELLUNIVERSE_STUDIO_SESSION_DIR=str(Path(tmp).resolve()/'session')),
                                    capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)


if __name__ == '__main__':
    unittest.main()
