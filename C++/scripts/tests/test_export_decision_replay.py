import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('decision_export', Path(__file__).parents[1]/'export_decision_replay.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class DecisionReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.image = self.root/'t001.tif'
        self.image.write_bytes(b'tiff fixture; no image decoding in exporter')
        self.coordinate = dict(order='xyz', units='raw_voxel', spacing_xyz=[1.,1.,4.])
        self.cell = dict(cell_id='a', center_xyz=[1,2,3], shape_matrix=[[1,0,0],[0,1,0],[0,0,1]])
        self.lineage = dict(coordinate_system=self.coordinate, frames=[dict(frame=1,cells=[self.cell])], edges=[])
        self.manifest = dict(coordinate_system=self.coordinate, frames=[dict(frame=1,image_path=str(self.image))], input_directory=str(self.root))
    def run_export(self):
        module.write(self.root/'lineage.json', self.lineage)
        module.write(self.root/'input.json', self.manifest)
        return module.export(self.root/'lineage.json',self.root/'input.json',self.root/'out')
    def test_preserves_geometry_and_does_not_invent_trials_or_costs(self):
        result=self.run_export()
        self.assertEqual(result['lineage_sha256'],module.sha(self.root/'lineage.json'))
        event=json.loads((self.root/'out/events.jsonl').read_text())
        self.assertEqual(event['accepted'],[self.cell])
        self.assertEqual(event['proposed'],[])
        self.assertIsNone(event['cost_after'])
        self.assertEqual(result['replay_scope'],'recorded_final_decisions_only')
    def test_refuses_replacement(self):
        self.run_export()
        with self.assertRaisesRegex(ValueError,'empty'): self.run_export()
    def test_rejects_frame_gap(self):
        self.lineage['frames'].append(dict(frame=3,cells=[]))
        with self.assertRaisesRegex(ValueError,'consecutive'): self.run_export()
    def test_imports_only_recorded_cost_and_actual_parent(self):
        child=dict(self.cell,cell_id='b',hypothesis_id='division')
        self.lineage['frames'].append(dict(frame=2,cells=[child]))
        self.lineage['edges']=[dict(from_frame=1,from_cell_id='a',to_frame=2,to_cell_id='b')]
        self.lineage['decisions']=[dict(frame=2,chosen=[dict(hypothesis_id='division',terms={'total':2.5})])]
        self.manifest['frames'].append(dict(frame=2,image_path=str(self.image)))
        self.run_export()
        event=json.loads((self.root/'out/events.jsonl').read_text().splitlines()[1])
        self.assertEqual(event['previous'],[self.cell])
        self.assertEqual(event['cost_after'],2.5)
        self.assertTrue(event['source_decision_recorded'])
    def test_rejects_changed_detection_evidence(self):
        detection=self.root/'detection.json';detection.write_text('{}')
        self.manifest['frames'][0].update(detections_path='detection.json',detection_sha256='wrong')
        with self.assertRaisesRegex(ValueError,'changed'): self.run_export()

if __name__ == '__main__': unittest.main()
