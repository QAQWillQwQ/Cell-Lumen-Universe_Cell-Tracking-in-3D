"""Pinned hierarchy entry contracts, separate from biological accuracy tests."""
import copy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import yaml
SCRIPTS=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SCRIPTS))
import hayes_hierarchy_runtime as runtime
import hayes_tracking.hierarchy as hierarchy

class HierarchyRuntimeTests(unittest.TestCase):
    def fixture(self,directory):
        root=Path(directory)/'installation'
        (root/'scripts').mkdir(parents=True)
        (root/'config').mkdir()
        shutil.copy2(SCRIPTS/'hayes_hierarchy_runtime.py',root/'scripts')
        shutil.copytree(SCRIPTS/'hayes_tracking',root/'scripts/hayes_tracking',
                        ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        (root/'binary').write_bytes(b'not executed')
        (root/'config/source.yaml').write_text('cell_lumen: {}\n')
        def binding(path):
            return dict(path='celluniverse://'+path,sha256=runtime.sha(root/path))
        config=dict(hayes_demo=dict(schema=runtime.SCHEMA,
            runtime=binding('scripts/hayes_hierarchy_runtime.py'),binary=binding('binary'),
            source_config=binding('config/source.yaml'),spacing_xyz=[1.,1.,4.],
            tracking_helpers={n:binding('scripts/hayes_tracking/'+n) for n in
                ['__init__.py','regions.py','proposals.py','assignment.py','hierarchy.py']}))
        return root,config

    def test_renamed_config_keeps_exact_hierarchy_binding(self):
        with tempfile.TemporaryDirectory() as d:
            root,config=self.fixture(d)
            preset=Path(d)/'unrelated renamed.yaml'
            preset.write_text(yaml.safe_dump(config))
            _,_,resources=runtime.load_config(preset,root)
            self.assertEqual(resources['helper:hierarchy.py'],(root/'scripts/hayes_tracking/hierarchy.py').resolve())

    def test_changed_hierarchy_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root,config=self.fixture(d)
            preset=Path(d)/'preset.yaml';preset.write_text(yaml.safe_dump(config))
            with (root/'scripts/hayes_tracking/hierarchy.py').open('a') as f:f.write('\n# changed\n')
            with self.assertRaisesRegex(ValueError,'Tracking helper hash mismatch'):
                runtime.load_config(preset,root)

    def test_missing_hierarchy_binding_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root,config=self.fixture(d)
            del config['hayes_demo']['tracking_helpers']['hierarchy.py']
            preset=Path(d)/'preset.yaml';preset.write_text(yaml.safe_dump(config))
            with self.assertRaises(ValueError):runtime.load_config(preset,root)

    def test_tracking_calls_hierarchy_and_records_its_choice(self):
        class Trace:
            def __init__(self):self.events=[]
            def emit(self,**event):self.events.append(event)
        class Domain:
            def __init__(self,*args):self.description={}
        parent=runtime.geometry('parent',[4,4,4],np.eye(3),parent_id=None)
        candidate=runtime.geometry('native',[4,4,4],np.eye(3),source_candidate_ids=['native'])
        settings=dict(search_radius_multiplier=2.5,birth_cost=.6,disappearance_cost=1.05,unobserved_penalty=.15)
        calls=[]
        def extra(*args):
            calls.append(args)
            return [('merge_correction',[0],[candidate])]
        def pull(domain,seed,trace,frame,parent,hid,settings):
            cost=.1 if hid.endswith('merge_correction') else .5
            return copy.deepcopy(seed),dict(total=cost,residual=cost)
        trace=Trace()
        with patch.object(runtime,'Domain',Domain),patch.object(runtime,'pull',pull),\
             patch.object(runtime,'progress'),patch.object(hierarchy,'extra_seeds',extra):
            cells,edges,_,decision=runtime.track_frame(np.zeros((8,8,8)),[parent],[candidate],2,
                trace,settings,np.ones(3),1)
        self.assertEqual(len(calls),1)
        self.assertEqual(cells[0]['event'],'merge_correction')
        self.assertEqual(cells[0]['cell_id'],'parent')
        self.assertEqual(edges[0]['kind'],'continuation')
        self.assertTrue(any(e['kind']=='decision' and e['decision']=='accepted' for e in trace.events))

if __name__=='__main__':unittest.main()
