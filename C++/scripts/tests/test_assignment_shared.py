import copy, tempfile, unittest
from pathlib import Path
import numpy as np
from hayes_tracking import assignment as new

def body(x):return dict(center_xyz=[x,0.,0.],shape_matrix=np.eye(3).tolist())
def option(name,parent,sources,cost,x=None,group=None):
    o=dict(hypothesis_id=name,parent_index=parent,source_indices=sources,terms=dict(total=cost),cells=[] if x is None else [body(x)],kind='disappearance' if x is None else 'continuation')
    if group is not None:o['shared_observation']=dict(group_id=group,parent_indices=[0,1],source_indices=[0])
    return o
class SharedAssignmentTests(unittest.TestCase):
    def setUp(self):
        self.parents=[body(0),body(5)];self.candidates=[body(2.5)]
        self.normal=[option('ordinary',0,[0],1,0),option('death',1,[],1)]
    def ids(self,options):
        chosen,receipt=new.solve_options(self.parents,self.candidates,options)
        return {o['hypothesis_id'] for o in chosen},receipt
    def test_cheap_singleton_cannot_replace_a_disappearing_identity(self):
        options=self.normal+[option('shared_a',0,[0],4,0,'g'),option('shared_b',1,[],0,5,'g')]
        ids,receipt=self.ids(options)
        self.assertEqual(ids,{'ordinary','death'});self.assertEqual(receipt['shared_group_constraints'],2)
    def test_complete_observed_pair_can_win(self):
        options=self.normal+[option('shared_a',0,[0],.1,0,'g'),option('shared_b',1,[],.1,5,'g')]
        ids,receipt=self.ids(options)
        self.assertEqual(ids,{'shared_a','shared_b'});self.assertTrue(receipt['shared_observations_complete'])
    def test_spatial_conflict_rejects_whole_shared_pair_not_one_member(self):
        options=self.normal+[option('shared_a',0,[0],.1,0,'g'),option('shared_b',1,[],.1,.5,'g')]
        ids,receipt=self.ids(options)
        self.assertEqual(ids,{'ordinary','death'})
        self.assertGreater(receipt['pair_constraints_added'],0)
    def test_empty_pair_and_unrelated_birth_cannot_steal_group_token(self):
        options=self.normal+[option('empty_a',0,[],0,0,'g'),option('empty_b',1,[],0,5,'g'),option('birth',None,[0],0,2.5)]
        ids,_=self.ids(options);self.assertEqual(ids,{'ordinary','death'})
    def test_different_group_halves_cannot_mix(self):
        options=self.normal+[option('ga',0,[0],0,0,'g'),option('gb',1,[],9,5,'g'),option('ha',0,[0],9,0,'h'),option('hb',1,[],0,5,'h')]
        ids,_=self.ids(options);self.assertEqual(ids,{'ordinary','death'})
    def test_incomplete_proposal_group_is_unavailable_not_a_fabricated_pair(self):
        ids,receipt=self.ids(self.normal+[option('only_b',1,[],0,5,'g')])
        self.assertEqual(ids,{'ordinary','death'});self.assertEqual(receipt['shared_observation_groups'][0]['available_parent_indices'],[1])
    def test_unshared_problem_preserves_old_digest_and_solution(self):
        costs=np.array([1.,1.])
        after,receipt=new.solve_options(self.parents,self.candidates,self.normal)
        self.assertEqual({o['hypothesis_id'] for o in after},{'ordinary','death'});self.assertEqual(receipt['shared_group_constraints'],0)
        # Digest of this ordinary problem from the pre-group-constraint solver.
        self.assertEqual(new._input_digest(self.parents,self.candidates,self.normal,costs),'7eae8504f808c5b8bf8b07ad5adba7477d3a9d80e6ee35abc5e6a360f0fffc26')
    def test_shared_metadata_is_bound_to_resumable_checkpoint(self):
        options=self.normal+[option('shared_a',0,[0],.1,0,'g'),option('shared_b',1,[],.1,5,'g')]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'solver.json'
            before,_=new.solve_options(self.parents,self.candidates,options,checkpoint_path=path)
            after,r=new.solve_options(self.parents,self.candidates,options,checkpoint_path=path)
            self.assertEqual(before,after);self.assertTrue(r['resumed_from_checkpoint'])
            changed=copy.deepcopy(options)
            for o in changed:
                if 'shared_observation' in o:o['shared_observation']['group_id']='renamed'
            with self.assertRaisesRegex(ValueError,'checkpoint'):new.solve_options(self.parents,self.candidates,changed,checkpoint_path=path)
    def test_malformed_or_conflicting_group_metadata_is_rejected(self):
        original=self.normal+[option('shared_a',0,[0],.1,0,'g'),option('shared_b',1,[],.1,5,'g')]
        for change in (lambda g:g.update(parent_indices=[0,0]),lambda g:g.update(source_indices=[]),lambda g:g.update(source_indices=[99]),lambda g:g.update(group_id='')):
            options=copy.deepcopy(original);change(options[-1]['shared_observation'])
            with self.assertRaises(ValueError):self.ids(options)
    def test_post_solve_validation_rejects_half_group_even_if_solver_claims_success(self):
        options=self.normal+[option('shared_a',0,[0],4,0,'g'),option('shared_b',1,[],0,5,'g')]
        _,groups=new.shared_constraints(self.parents,self.candidates,options)
        with self.assertRaises(RuntimeError):new.verify_shared_selection(options,[0,3],groups)

if __name__=='__main__':unittest.main()
