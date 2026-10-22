"""Entry point contracts for region tracking and immutable runtime bindings.

Small synthetic cases isolate proposal routing from image fitting. They are not
an accuracy claim for real cells; complete sequence regression remains separate.
"""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import yaml
import tifffile

SCRIPTS = Path(__file__).resolve().parents[1]
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import hayes_region_runtime as runtime
import hayes_tracking


SETTINGS = dict(search_radius_multiplier=2.5, birth_cost=.6,
                disappearance_cost=1.05, unobserved_penalty=.15)


class MemoryTrace:
    def __init__(self):
        self.events = []

    def emit(self, **event):
        self.events.append(event)
        return len(self.events) - 1


class RegionRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.old_cancelled = runtime._CANCELLED
        runtime._CANCELLED = False

    def tearDown(self):
        runtime._CANCELLED = self.old_cancelled

    def fixture_installation(self, directory):
        """Only temporary copies are changed, never repository resources."""
        root = (Path(directory) / 'installation').resolve()
        scripts = root / 'scripts'
        scripts.mkdir(parents=True)
        (root / 'config').mkdir()
        shutil.copy2(SCRIPTS / 'hayes_region_runtime.py', scripts)
        shutil.copytree(SCRIPTS / 'hayes_tracking', scripts / 'hayes_tracking',
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        (root / 'binary').write_bytes(b'test binary binding; never executed')
        (root / 'config' / 'source.yaml').write_text('cell_lumen: {}\n')

        def binding(relative):
            return {'path': 'celluniverse://' + relative,
                    'sha256': runtime.sha(root / relative)}

        section = dict(schema=runtime.SCHEMA,
                       runtime=binding('scripts/hayes_region_runtime.py'),
                       binary=binding('binary'),
                       source_config=binding('config/source.yaml'),
                       spacing_xyz=[1., 1., 4.], optimization=SETTINGS.copy(),
                       tracking_helpers={name: binding('scripts/hayes_tracking/' + name)
                                         for name in ('__init__.py', 'regions.py',
                                                      'proposals.py', 'assignment.py')})
        return root, {'hayes_demo': section}

    def test_renamed_preset_uses_explicit_installation_not_its_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            root, config = self.fixture_installation(directory)
            unrelated = Path(directory) / 'unrelated'
            unrelated.mkdir()
            preset = unrelated / 'my renamed preset.yaml'
            preset.write_text(yaml.safe_dump(config))
            parsed, section, resources = runtime.load_config(preset, root=root)
            self.assertEqual(parsed, config)
            self.assertEqual(section['optimization'], SETTINGS)
            self.assertEqual(resources['binary'], root / 'binary')
            self.assertEqual(resources['helper:proposals.py'],
                             root / 'scripts/hayes_tracking/proposals.py')
            self.assertTrue(all(p.is_relative_to(root) for p in resources.values()))

    def test_each_helper_pin_rejects_changed_contents(self):
        for helper in ('__init__.py', 'regions.py', 'proposals.py', 'assignment.py'):
            with self.subTest(helper=helper), tempfile.TemporaryDirectory() as directory:
                root, config = self.fixture_installation(directory)
                preset = Path(directory) / 'preset.yaml'
                preset.write_text(yaml.safe_dump(config))
                target = root / 'scripts/hayes_tracking' / helper
                target.write_bytes(target.read_bytes() + b'\n# altered helper\n')
                with self.assertRaisesRegex(ValueError, 'Tracking helper hash mismatch'):
                    runtime.load_config(preset, root=root)

    def test_resource_path_cannot_escape_installation(self):
        with tempfile.TemporaryDirectory() as directory:
            root, config = self.fixture_installation(directory)
            config['hayes_demo']['tracking_helpers']['regions.py']['path'] = 'celluniverse://../regions.py'
            preset = Path(directory) / 'preset.yaml'
            preset.write_text(yaml.safe_dump(config))
            with self.assertRaisesRegex(ValueError, 'must remain within'):
                runtime.load_config(preset, root=root)

    def test_distant_candidates_and_ties_are_proposed_without_forcing_ancestry(self):
        parents = [runtime.geometry('parent_' + str(i), [x, 5, 5], np.eye(3),
                                    parent_id=None)
                   for i, x in enumerate((0., 10.))]
        candidates = [runtime.geometry('candidate_' + str(i), [x, 5, 5], np.eye(3)*.04,
                                       source_candidate_ids=['candidate_' + str(i)])
                      for i, x in enumerate((5., 9., 20.))]
        trace = MemoryTrace()

        class Domain:
            def __init__(self, volume, parent, nearby, settings, spacing):
                self.description = {'synthetic_route_test': True}

        # Make every parent hypothesis expensive. The real assignment must be
        # free to choose births instead of treating nearest distance as ancestry.
        def expensive_pull(domain, seed, trace, frame, parent, hid, settings):
            return copy.deepcopy(seed), {'total': 10., 'residual': 10.}

        with patch.object(runtime, 'Domain', Domain), \
             patch.object(runtime, 'pull', expensive_pull), \
             patch.object(runtime, 'progress'), \
             patch.object(hayes_tracking, 'extra_seeds', return_value=[]):
            cells, edges, next_id, decision = runtime.track_frame(
                np.zeros((12, 12, 24)), parents, candidates, 2, trace,
                SETTINGS.copy(), np.ones(3), 3)
        routing = [e for e in trace.events if e['kind'] == 'nearest_parent_supplement']
        self.assertEqual(len(routing), 2)
        # Candidate 0 is equally far from both parents and outside both radii.
        self.assertEqual(routing[0]['original_indices'], [])
        self.assertEqual(routing[0]['added_indices'], [0])
        self.assertEqual(routing[0]['nearest_parent_indices'], [0])
        self.assertEqual(routing[1]['original_indices'], [1])
        self.assertEqual(routing[1]['added_indices'], [0, 2])
        self.assertEqual(routing[1]['nearest_parent_indices'], [0, 1, 2])
        self.assertEqual(len(cells), 3)
        self.assertTrue(all(c['event'] == 'birth' and c['parent_id'] is None for c in cells))
        self.assertEqual(edges, [])
        self.assertEqual(next_id, 6)
        self.assertAlmostEqual(decision['solver']['objective'], 3*.6 + 2*1.05)
        self.assertTrue(decision['solver']['every_candidate_once'])
        self.assertTrue(decision['solver']['every_parent_once'])

    def test_trace_levels_count_same_executed_trials_but_store_different_events(self):
        events = [dict(kind='hypothesis', decision='evaluated'),
                  dict(kind='perturb', decision='accepted'),
                  dict(kind='perturb', decision='rejected'),
                  dict(kind='decision', decision='accepted')]
        results = {}
        with tempfile.TemporaryDirectory() as directory:
            for level in ('full', 'decisions'):
                folder = Path(directory) / level
                folder.mkdir()
                trace = runtime.Trace(folder, level=level)
                returned = [trace.emit(**event) for event in events]
                trace.close()
                stored = [json.loads(line) for line in trace.path.read_text().splitlines()]
                results[level] = (trace, returned, stored)
            full, full_ids, full_events = results['full']
            compact, compact_ids, compact_events = results['decisions']
            self.assertEqual(full.counts, compact.counts)
            self.assertEqual(full.counts['perturb'], 2)
            self.assertEqual(full.level, 'full')
            self.assertEqual(compact.level, 'decisions')
            self.assertEqual(full_ids, [0, 1, 2, 3])
            self.assertEqual(compact_ids, [0, -1, -1, 1])
            self.assertEqual([e['seq'] for e in compact_events], [0, 1])
            self.assertEqual([e['kind'] for e in compact_events], ['hypothesis', 'decision'])
            self.assertEqual(len(full_events), 4)
            self.assertEqual(full.seq, 4)
            self.assertEqual(compact.seq, 2)

    def test_run_manifest_declares_omitted_trials_without_changing_inference(self):
        # Exercise the actual run writer with a tiny detector double. Scientific
        # fitting is independently tested; this checks output provenance.
        with tempfile.TemporaryDirectory() as directory:
            root, config = self.fixture_installation(directory)
            preset = Path(directory) / 'renamed.yaml'
            preset.write_text(yaml.safe_dump(config))
            images = Path(directory) / 'images'
            images.mkdir()
            for frame in (1, 2):
                tifffile.imwrite(images / f't{frame:03}.tif', np.zeros((5, 5, 5), dtype=np.uint16))

            class Detector:
                returncode = 0

                def __init__(self, command, stdout, stderr):
                    Path(command[-1]).write_text(
                        'file,name,x,y,z,majorRadius,bRadius,minorRadius,theta_x,theta_y,theta_z\n'
                        'f.tif,c,2,2,2,1,1,1,0,0,0\n')
                    stdout.write('[CellLumen Dataset] effective_z_scaling=1\n')

                def poll(self):
                    return 0

            def fit(volume, previous, candidates, frame, trace, settings, spacing, next_id):
                for kind in ('hypothesis', 'perturb', 'perturb', 'decision'):
                    trace.emit(kind=kind, frame=frame, decision='accepted')
                return previous, [], next_id, {'frame': frame, 'synthetic_writer_test': True}

            manifests, predictions = {}, {}
            for level in ('full', 'decisions'):
                output = Path(directory) / level
                args = SimpleNamespace(config=preset, cpp_root=root, validate_only=False,
                                       input_dir=images, output=output, start=1, end=2,
                                       trace_level=level, reuse_detections=None)
                with patch.object(runtime.subprocess, 'Popen', Detector), \
                     patch.object(runtime, 'track_frame', fit), \
                     patch.object(runtime, 'progress'):
                    runtime.run(args)
                manifests[level] = json.loads((output / 'manifest.json').read_text())
                predictions[level] = json.loads((output / 'lineage.json').read_text())
                seal = json.loads((output / 'prediction_seal.json').read_text())
                self.assertEqual(seal['manifest_sha256'], runtime.sha(output / 'manifest.json'))
                self.assertEqual(manifests[level]['trace_scope'], level)
                self.assertEqual(manifests[level]['status'], 'complete')
                self.assertFalse(manifests[level]['ml_enabled'])
                self.assertEqual(manifests[level]['detector_mode'], 'native_brightness_only')
            self.assertEqual(predictions['full'], predictions['decisions'])
            self.assertEqual(manifests['full']['executed_event_counts'],
                             manifests['decisions']['executed_event_counts'])
            self.assertEqual(manifests['full']['event_count'], 5)
            self.assertEqual(manifests['decisions']['event_count'], 3)
            self.assertEqual(manifests['decisions']['executed_event_counts']['perturb'], 2)

    def test_brightness_mode_does_not_mutate_or_enable_g2_neural_profiles(self):
        source = dict(neuralController=dict(enabled=True),
                      nested=[dict(neuralController=dict(enabled=True), initialPriorCsvPath='manual.csv')])
        original = copy.deepcopy(source)
        config = runtime.brightness_config(source)
        self.assertEqual(source, original)
        self.assertFalse(config['neuralController']['enabled'])
        self.assertFalse(config['nested'][0]['neuralController']['enabled'])
        self.assertEqual(config['nested'][0]['initialPriorCsvPath'], '')

    def test_historical_runtime_keeps_existing_preset_binding(self):
        cpp = SCRIPTS.parent
        preset = cpp / 'config/Yaml_Cell_Illuminate/CellUniverse_Purturb_ResidualCost_20261012.2159.yaml'
        binding = yaml.safe_load(preset.read_text())['hayes_demo']['runtime']
        self.assertEqual(binding['path'], 'celluniverse://scripts/hayes_demo_runtime.py')
        self.assertEqual(runtime.sha(SCRIPTS / 'hayes_demo_runtime.py'), binding['sha256'])
        spec = importlib.util.spec_from_file_location('legacy_hayes_test', SCRIPTS / 'hayes_demo_runtime.py')
        legacy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(legacy)
        with tempfile.TemporaryDirectory() as directory:
            trace = legacy.Trace(directory)
            trace.emit(kind='perturb', decision='accepted')
            trace.close()
            self.assertEqual(trace.seq, 1)
            self.assertEqual(json.loads(trace.path.read_text())['kind'], 'perturb')


if __name__ == '__main__':
    unittest.main()
