import tempfile
import unittest
from pathlib import Path
import yaml
from refresh_development_profiles import refresh_profiles, resolve, sha, HELPERS


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'C++'
        self.configs = self.root / 'config/experimental'
        self.configs.mkdir(parents=True)
        self.sources = []
        for name in ['hayes_hierarchy_runtime.py', 'native'] + ['hayes_tracking/' + h for h in HELPERS]:
            p = self.root / 'scripts' / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('current version ' + name)
            self.sources.append(p)
        native = self.configs / 'native.yaml'
        native.write_text('unchanged native detector')
        def binding(p, stale=False):
            return dict(path='celluniverse://' + p.relative_to(self.root).as_posix(), sha256='a' * 64 if stale else sha(p))
        self.base = self.configs / 'base.yaml'
        self.base.write_text(yaml.safe_dump(dict(hayes_demo=dict(schema='celluniverse_hayes_demo_v1',
            runtime=binding(self.sources[0], True), binary=binding(self.sources[1]), source_config=binding(native),
            tracking_helpers={h: binding(self.root/'scripts/hayes_tracking'/h, True) for h in HELPERS},
            optimization=dict(motion_weight=.01)))))
        self.joint = self.configs / 'joint.yaml'
        self.joint.write_text(yaml.safe_dump(dict(schema='cell_lumen_joint_body_v1',
            base_profile='celluniverse://config/experimental/base.yaml', base_profile_sha256=sha(self.base))))
        self.final = self.configs / 'final.yaml'
        self.final.write_text(yaml.safe_dump(dict(schema='outer', upstream=binding(self.joint))))
        self.dispatch = self.configs / 'dispatch_20260101.0000.yaml'
        self.dispatch.write_text(yaml.safe_dump(dict(schema='cell_universe_full_pipeline_v1',
            baseline_profile='celluniverse://config/experimental/base.yaml',
            final_profile='celluniverse://config/experimental/final.yaml', temporal_reference_policy='incremental',
            output_root='/external/unchanged', jobs=[dict(name='A', start=1, end=80)])))

    def test_refresh_rebinds_code_and_whole_chain_without_changing_detector_or_history(self):
        before = {p: sha(p) for p in self.root.rglob('*') if p.is_file()}
        r = refresh_profiles(self.dispatch, self.root, '20261118.2200', {'example_opt_in': 'test'})
        for p, digest in before.items():
            self.assertEqual(sha(p), digest)
        base_path = resolve(r['baseline'], self.root)
        base = yaml.safe_load(base_path.read_text())['hayes_demo']
        self.assertEqual(base['runtime']['sha256'], sha(self.sources[0]))
        self.assertEqual(base['optimization'], dict(motion_weight=.01, example_opt_in='test'))
        self.assertEqual(base['binary'], yaml.safe_load(self.base.read_text())['hayes_demo']['binary'])
        final = yaml.safe_load(resolve(r['final'], self.root).read_text())
        joint_path = resolve(final['upstream']['path'], self.root)
        self.assertEqual(final['upstream']['sha256'], sha(joint_path))
        joint = yaml.safe_load(joint_path.read_text())
        self.assertEqual(joint['base_profile_sha256'], sha(base_path))
        self.assertEqual(joint['base_profile'], r['baseline'])
        self.assertEqual(joint['temporal_reference_policy'], 'incremental')
        top = yaml.safe_load(resolve(r['dispatch'], self.root).read_text())
        self.assertEqual(top['jobs'], yaml.safe_load(self.dispatch.read_text())['jobs'])
        self.assertEqual(top['output_root'], '/external/unchanged')
        self.assertFalse(r['tracking_reused'])
        self.assertFalse(r['launched'])

    def test_changed_native_detector_is_not_silently_rebound(self):
        self.sources[1].write_text('different detector')
        before = set(self.configs.glob('*'))
        with self.assertRaisesRegex(ValueError, 'Native detector binding changed'):
            refresh_profiles(self.dispatch, self.root, '20261118.2200')
        self.assertEqual(set(self.configs.glob('*')), before)

    def test_collision_is_detected_before_any_new_file_is_written(self):
        (self.configs/'final_20261118.2200.yaml').write_text('must preserve')
        before = {p: sha(p) for p in self.configs.iterdir()}
        with self.assertRaises(FileExistsError):
            refresh_profiles(self.dispatch, self.root, '20261118.2200')
        self.assertEqual({p: sha(p) for p in self.configs.iterdir()}, before)

    def test_corrupt_final_chain_is_rejected_without_writing(self):
        self.joint.write_text(self.joint.read_text() + '\nchanged: yes\n')
        before = set(self.configs.glob('*'))
        with self.assertRaisesRegex(ValueError, 'Bound upstream profile changed'):
            refresh_profiles(self.dispatch, self.root, '20261118.2200')
        self.assertEqual(set(self.configs.glob('*')), before)


    def evaluation_fixture(self):
        gt=self.root/'reviewed.csv';gt.write_text('file,name\nSPIMA_t001.tif,confirmed\n')
        config=yaml.safe_load(self.dispatch.read_text())
        config['jobs'][0]['evaluation']={'gt_csv':'/old/gt.csv'}
        self.dispatch.write_text(yaml.safe_dump(config))
        return gt

    def test_explicit_reviewed_evaluation_binding_preserves_scope(self):
        gt=self.evaluation_fixture();before=sha(self.dispatch)
        binding={'A':dict(gt_csv=str(gt),gt_sha256=sha(gt))}
        r=refresh_profiles(self.dispatch,self.root,'20261118.2200',evaluation_bindings=binding)
        top=yaml.safe_load(resolve(r['dispatch'],self.root).read_text())
        self.assertEqual(top['jobs'][0]['evaluation'],binding['A'])
        self.assertEqual((top['jobs'][0]['start'],top['jobs'][0]['end']),(1,80))
        self.assertEqual(r['source_files'][str(gt.resolve())],sha(gt))
        self.assertEqual(sha(self.dispatch),before)

    def test_wrong_reviewed_gt_hash_writes_no_new_profiles(self):
        gt=self.evaluation_fixture();before=set(self.configs.glob('*'))
        with self.assertRaisesRegex(ValueError,'reviewed binding'):
            refresh_profiles(self.dispatch,self.root,'20261118.2200',evaluation_bindings={'A':dict(gt_csv=str(gt),gt_sha256='0'*64)})
        self.assertEqual(set(self.configs.glob('*')),before)

    def test_unknown_job_or_extra_scope_override_is_rejected(self):
        gt=self.evaluation_fixture()
        for updates in ({'unknown':dict(gt_csv=str(gt),gt_sha256=sha(gt))},
                        {'A':dict(gt_csv=str(gt),gt_sha256=sha(gt),end=25)}):
            with self.assertRaises(ValueError):
                refresh_profiles(self.dispatch,self.root,'20261118.2200',evaluation_bindings=updates)


    def test_extension_boundary_binds_same_reviewed_file_as_evaluation(self):
        gt=self.evaluation_fixture();config=yaml.safe_load(self.dispatch.read_text())
        config['jobs'].append(dict(name='extend',start=80,end=90,initialization='reviewed_boundary',reviewed_boundary=dict(frame=80,csv=str(gt))))
        self.dispatch.write_text(yaml.safe_dump(config))
        r=refresh_profiles(self.dispatch,self.root,'20261118.2200',evaluation_bindings={'A':dict(gt_csv=str(gt),gt_sha256=sha(gt))})
        top=yaml.safe_load(resolve(r['dispatch'],self.root).read_text());boundary=top['jobs'][1]['reviewed_boundary']
        self.assertEqual(boundary,dict(frame=80,csv=str(gt),csv_sha256=sha(gt)))
        self.assertEqual(r['reviewed_boundary_bindings']['extend'],boundary)
        self.assertEqual((top['jobs'][1]['start'],top['jobs'][1]['end']),(80,90))


if __name__ == '__main__':
    unittest.main()
