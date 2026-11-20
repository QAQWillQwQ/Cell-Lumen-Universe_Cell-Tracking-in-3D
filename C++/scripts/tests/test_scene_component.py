import copy
import unittest
import numpy as np
from hayes_tracking.scene_component import review_components
from hayes_tracking.scene_evidence import MODELS


def body(name,x,r=2.):
    return dict(cell_id=name,center_xyz=[x,10.,10.],shape_matrix=np.diag([r*r,4.,4.]).tolist())


def option(name,parent,sources,x,prior,cost=.8,r=2.,kind='continuation'):
    return dict(hypothesis_id=name,parent_index=parent,source_indices=sources,cells=[body(name,x,r)],
                terms=dict(total=cost,motion=prior,shape=0.,complexity=0.),kind=kind)


def fixture():
    parents=[body('A',10),body('B',20),body('C',30)]
    candidates=[body(f'd{i}',x) for i,x in enumerate((10,20,30,40))]
    chosen=[option('fused',0,[0,1],15,.3,.4,8.,'merge_correction'),
            option('displaced_B',1,[2],30,.3,.4),option('displaced_C',2,[3],40,.3,.4)]
    alternatives=[option('A_stay',0,[0],10,.01),option('B_stay',1,[1],20,.01),
                  option('C_fragments',2,[2,3],35,.01,.8,6.,'merge_correction')]
    settings=dict(birth_cost=1.2,disappearance_cost=1.05,roi_extent_multiplier=1.5)
    return parents,candidates,chosen+alternatives,chosen,settings


def history(indices):return dict(complete=True,separated=True)


def evidence(image,plans,neighbors,spacing,**kwargs):
    models=[]
    for b,t in MODELS:
        per=1 if t=='mask' else 2
        models.append(dict(background=b,template=t,status='scored',plans={name:dict(body_count=len(cells),
            target_weights=[1.]*(per*len(cells)),cv_fits=[dict(body_weights=[1.]*(per*len(cells)))]*2)
            for name,cells in plans.items()}))
    return dict(status='needs_review',selected_name='selected',model_reports=models,
        geometry_groups=[[name] for name in plans],dominance={name:[dict(other='selected',background=b,
            template=t,cv_improvement=.02,paired_improvement=.01,passes=True) for b,t in MODELS]
            for name in plans if name!='selected'})


class ComponentTests(unittest.TestCase):
    def run_review(self,compare=evidence,history_fn=history,**kwargs):
        p,c,o,s,k=fixture()
        return review_components(np.zeros((30,30,60)),p,c,o,s,k,[1.,1.,1.],compare,history_fn,**kwargs)

    def test_global_component_releases_wrong_outside_assignments(self):
        selected,audit=self.run_review()
        self.assertEqual({o['hypothesis_id'] for o in selected},{'A_stay','B_stay','C_fragments'})
        self.assertEqual(sorted(i for o in selected for i in o['source_indices']),list(range(4)))
        self.assertEqual(audit['conditional_solves'],1)
        self.assertTrue(audit['components'][0]['changed'])
        self.assertEqual(len(audit['components'][0]['selected_before']),3)

    def test_main_scene_review_invokes_complete_component_repair(self):
        from hayes_tracking.scene_assignment import review_assignment
        p,c,o,s,k=fixture()
        selected,report=review_assignment(np.zeros((30,30,60)),p,c,o,s,{},k,
            [1.,1.,1.],evidence,historical_separation=history)
        self.assertEqual({x['hypothesis_id'] for x in selected},
                         {'A_stay','B_stay','C_fragments'})
        self.assertTrue(report['scene_review']['component_review']['changed'])
        self.assertEqual(set(report['selected_after_scene_review']),
                         {'A_stay','B_stay','C_fragments'})

    def test_unknown_history_cannot_protect_potential_oversegmentation(self):
        selected,audit=self.run_review(history_fn=lambda _:dict(complete=True,separated=False))
        self.assertFalse(audit['changed']);self.assertEqual(audit['conditional_solves'],0)

    def test_failed_model_or_fold_keeps_existing_scene(self):
        for case in ('model','fold','zero','cv','paired','full_gate'):
            def broken(*args,**kwargs):
                d=evidence(*args,**kwargs);name=next(n for n in d['dominance'])
                if case=='model':d['model_reports'].pop()
                elif case=='fold':d['model_reports'][0]['plans'][name]['cv_fits']=[]
                elif case=='zero':d['model_reports'][0]['plans'][name]['target_weights'][0]=0.
                elif case=='cv':d['dominance'][name][0]['cv_improvement']=-.01
                elif case=='paired':d['dominance'][name][0]['paired_improvement']=-.01
                else:
                    for x in d['dominance'][name]:x['passes']=False
                return d
            with self.subTest(case=case):
                selected,audit=self.run_review(compare=broken);self.assertFalse(audit['changed'])

    def test_locked_accepted_repair_is_not_silently_reverted(self):
        selected,audit=self.run_review(protected_hypotheses=['displaced_C'])
        self.assertFalse(audit['changed']);self.assertEqual(audit['proposals'][0]['status'],'infeasible')

    def test_numeric_solver_failure_is_not_a_valid_negative_result(self):
        def failed(*args,**kwargs):raise RuntimeError('solver numerical error')
        with self.assertRaisesRegex(RuntimeError,'numerical'):
            self.run_review(solve=failed)

    def test_competing_restorations_stay_explicitly_unresolved(self):
        p,c,o,s,k=fixture()
        o += [option('C_stay_B',2,[1],20,.01),option('B_fragments',1,[2,3],35,.01,.8,6.,'merge_correction')]
        def forbidden(*args,**kwargs):raise AssertionError('Conflicting pair identities must not use pairwise image choice')
        selected,audit=review_components(np.zeros((30,30,60)),p,c,o,s,k,[1.,1.,1.],forbidden,history)
        self.assertFalse(audit['changed']);self.assertEqual(audit['conditional_solves'],2)
        self.assertIn('no common feasible proposal',audit['components'][0]['reason'])

    def test_input_order_does_not_choose_between_competing_identities(self):
        p,c,o,s,k=fixture()
        a,ar=review_components(np.zeros((30,30,60)),p,c,o,s,k,[1.,1.,1.],evidence,history)
        b,br=review_components(np.zeros((30,30,60)),p,c,list(reversed(o)),list(reversed(s)),k,[1.,1.,1.],evidence,history)
        self.assertEqual({x['hypothesis_id'] for x in a},{x['hypothesis_id'] for x in b})
        self.assertEqual(ar['changed'],br['changed'])

    def test_better_image_alone_cannot_override_worse_history_prior(self):
        p,c,o,s,k=fixture()
        next(x for x in o if x['hypothesis_id']=='C_fragments')['terms']['motion']=2.
        _,audit=review_components(np.zeros((30,30,60)),p,c,o,s,k,[1.,1.,1.],evidence,history)
        self.assertFalse(audit['changed'])

    def test_current_original_options_are_not_mutated(self):
        p,c,o,s,k=fixture();before=copy.deepcopy((p,c,o,s,k))
        review_components(np.zeros((30,30,60)),p,c,o,s,k,[1.,1.,1.],evidence,history)
        self.assertEqual((p,c,o,s,k),before)


if __name__=='__main__':unittest.main()
