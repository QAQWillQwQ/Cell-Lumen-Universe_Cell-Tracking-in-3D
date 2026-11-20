import unittest
from contextlib import contextmanager
from hayes_tracking.run_timing import activate
import numpy as np
import test_scene_shared_identity as fixtures
from hayes_tracking.scene_assignment import review_assignment


class IntegrationTests(unittest.TestCase):
    def test_single_source_case_is_registered_in_original_solver_ledger(self):
        fixture=fixtures.SharedFixedTests();fixture.setUp();f=fixture.f
        hypotheses=[f.div]
        original=[f.div,f.death]
        solver=dict(status='optimal',objective=1.78,mip_gap=0.,alternatives=[dict(
            hypothesis_id=o['hypothesis_id'],parent_index=o['parent_index'],
            source_indices=o['source_indices'],kind=o['kind'],cost=o['terms']['total'],selected=True)
            for o in original])
        class Timed:
            stages=[]
            @contextmanager
            def span(self,name,**metadata):
                self.stages.append(name)
                yield
        recorder=Timed()
        with activate(recorder):
            chosen,report=review_assignment(f.image,f.parents,f.candidates,hypotheses,
                original,solver,f.settings,np.ones(3),lambda *a,**k:fixture.proof()['image_evidence'],
                score_option=fixture.score,historical_separation=lambda _:dict(complete=True,separated=True))
        self.assertIn('shared_fixed_identity_review',recorder.stages)
        self.assertTrue(report['scene_review']['shared_fixed_identity_review']['changed'])
        selected={o['hypothesis_id'] for o in chosen}
        registered={o['hypothesis_id']:o for o in report['alternatives']}
        self.assertEqual(selected,{h for h,o in registered.items() if o['selected']})
        for hid in selected:
            record=registered[hid]
            self.assertTrue(record['introduced_by_scene_review'])
            self.assertIn('shared_observation',record['recorded_proposal'])
            self.assertEqual(record['recorded_proposal']['hypothesis_id'],hid)
        self.assertTrue(selected <= {o['hypothesis_id'] for o in hypotheses})
        self.assertEqual([i for o in chosen for i in o['source_indices']],[0])
        self.assertEqual({o['parent_index'] for o in chosen},{0,1})
        self.assertEqual(solver['status'],'optimal')


if __name__=='__main__':unittest.main()
