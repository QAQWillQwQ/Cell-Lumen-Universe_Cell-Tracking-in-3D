import unittest
from copy import deepcopy
import json
import numpy as np
from hayes_tracking.scene_assignment import (enumerate_scenes, review_assignment,
                                            structural_identity_priors, volume_flags)
from hayes_tracking.scene_evidence import compare_scenes


def body(name, x, radius=2.):
    return dict(cell_id=name, center_xyz=[x, 10., 10.], shape_matrix=(np.eye(3)*radius**2).tolist())


def option(name, parent, sources, cells, score=1., kind='continuation'):
    return dict(hypothesis_id=name, parent_index=parent, source_indices=sources,
                cells=cells, terms=dict(total=score, motion=0., shape=0., complexity=0.), kind=kind)


def two_body_fixture():
    def ellipsoid(name, center, radii):
        return dict(cell_id=name, center_xyz=center,
                    shape_matrix=np.diag(np.square(radii)).tolist())
    a = ellipsoid('a', [29., 40., 16.], [10., 10., 4.])
    b = ellipsoid('b', [65., 40., 16.], [10., 10., 4.])
    union = ellipsoid('union', [47., 40., 16.], [28., 11., 4.5])
    z, y, x = np.indices((33, 80, 96))
    xyz = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
    image = 20 + .02*x + .03*y + np.random.default_rng(1112).normal(0, 1., z.shape)
    for cell, amplitude in [(a, 120.), (b, 100.)]:
        delta = xyz - cell['center_xyz']
        rho = np.einsum('ij,ij->i', delta,
                        np.linalg.solve(cell['shape_matrix'], delta.T).T)
        image += amplitude * (np.exp(-2*rho)*(rho <= 4)).reshape(z.shape)
    return image, a, b, union


class SceneAssignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.two_image, cls.left, cls.right, cls.union = two_body_fixture()

    def setUp(self):
        self.parents = [body('a', 8.), body('b', 16.)]
        self.candidates = [body('d0', 8.), body('d1', 16.)]
        self.merge = option('merge', 0, [0, 1], [body('big', 12., 6.)], .8, 'merge_correction')
        self.death = option('b_disappearance', 1, [], [], 1.05, 'disappearance')
        self.a = option('a_cont', 0, [0], [self.candidates[0]], 1.1)
        self.b = option('b_cont', 1, [1], [self.candidates[1]], 1.1)
        self.hyp = [self.merge, self.a, self.b]
        self.settings = dict(birth_cost=1.2, disappearance_cost=1.05,
                             roi_extent_multiplier=2., extra_body_penalty=.03)

    def test_complete_ownership_and_full_frame_conflicts(self):
        scenes, _ = enumerate_scenes([self.merge, self.death], self.hyp + [self.death], self.merge, self.death)
        self.assertTrue(any({o['hypothesis_id'] for o in s} == {'a_cont', 'b_cont'} for s in scenes.values()))
        # A cell in the third, untouched identity blocks the repaired body.
        other = option('third', 2, [2], [body('c', 16.)])
        scenes, _ = enumerate_scenes([self.merge, self.death, other], self.hyp + [self.death], self.merge, self.death)
        self.assertFalse(any({o['hypothesis_id'] for o in s} == {'a_cont', 'b_cont'} for s in scenes.values()))

    def test_accepted_image_evidence_restores_two_existing_ids(self):
        def evidence(image, plans, neighbors, spacing, **kwargs):
            name = next(n for n, b in plans.items() if len(b) == 2)
            return dict(status='selected', selected_name=name)
        selected, report = review_assignment(np.zeros((25,25,25)), self.parents, self.candidates,
            self.hyp, [self.merge, self.death], {}, self.settings, [1.,1.,1.], evidence)
        self.assertEqual({o['hypothesis_id'] for o in selected}, {'a_cont', 'b_cont'})
        self.assertTrue(report['scene_review']['reviews'][0]['changed'])

    def test_two_existing_cells_survive_three_detector_fragments(self):
        # One biological cell has two detector peaks. Its one-body proposal is
        # named merge_correction, which must still participate as continuation.
        self.candidates.append(body('fragment',16.5))
        self.merge['source_indices']=[0,1,2]
        self.b.update(kind='merge_correction',source_indices=[1,2])
        selected,report=review_assignment(np.zeros((25,25,25)),self.parents,self.candidates,
            self.hyp,[self.merge,self.death],{},self.settings,[1.,1.,1.],self.contact_evidence,
            historical_separation=lambda ids:dict(complete=True,separated=True))
        self.assertEqual({o['hypothesis_id'] for o in selected},{'a_cont','b_cont'})
        self.assertTrue(report['scene_review']['reviews'][0]['changed'])
        self.assertEqual(sorted(i for o in selected for i in o['source_indices']),[0,1,2])

    def test_uncertainty_retains_result_but_records_review(self):
        def evidence(*args, **kwargs):
            return dict(status='needs_review', selected_name='selected')
        selected, report = review_assignment(np.zeros((25,25,25)), self.parents, self.candidates,
            self.hyp, [self.merge, self.death], {}, self.settings, [1.,1.,1.], evidence)
        self.assertEqual(selected, [self.merge, self.death])
        self.assertEqual(report['scene_review']['reviews'][0]['status'], 'needs_review')

    def contact_evidence(self, image, plans, neighbors, spacing, **kwargs):
        from hayes_tracking.scene_evidence import MODELS
        return dict(status='selected', selected_name='selected',
            geometry_groups=[[name] for name in plans],
            model_reports=[dict(status='scored', background=b, template=t,
                plans={name:dict(body_count=len(cells),
                    target_weights=[1.]*(len(cells)*(1 if t=='mask' else 2)),
                    cv_fits=[dict(body_weights=[1.]*(len(cells)*(1 if t=='mask' else 2)))]*2)
                    for name,cells in plans.items()}) for b,t in MODELS])

    def test_established_contact_can_override_current_single_body_image_ranking(self):
        selected, report = review_assignment(np.zeros((25,25,25)), self.parents, self.candidates,
            self.hyp, [self.merge,self.death], {}, self.settings, [1.,1.,1.], self.contact_evidence,
            historical_separation=lambda ids:dict(complete=True,separated=True))
        self.assertEqual({o['hypothesis_id'] for o in selected},{'a_cont','b_cont'})
        self.assertTrue(report['scene_review']['reviews'][0]['contact_identity_evidence']['image_ranking_overridden'])

    def test_one_coarse_observation_preserves_two_established_ids_without_double_ownership(self):
        coarse=body('coarse',12.,6.)
        merge=option('one_source',0,[0],[coarse],.8)
        shared=dict(group_id='pair',parent_indices=[0,1],source_indices=[0])
        a=dict(self.a, hypothesis_id='shared_a', source_indices=[0],shared_observation=shared)
        b=dict(self.b, hypothesis_id='shared_b', source_indices=[],shared_observation=shared)
        hypotheses=[merge]
        selected,report=review_assignment(np.zeros((25,25,25)),self.parents,[coarse],hypotheses,
            [merge,self.death],{},self.settings,[1.,1.,1.],self.contact_evidence,
            historical_separation=lambda ids:dict(complete=True,separated=True),
            contact_proposals=lambda m,d:[a,b])
        self.assertEqual({o['hypothesis_id'] for o in selected},{'shared_a','shared_b'})
        self.assertEqual([i for o in selected for i in o['source_indices']],[0])
        self.assertEqual({o['parent_index'] for o in selected},{0,1})
        self.assertEqual(report['scene_review']['shared_observation_proposals'][0]['status'],'proposed')

    def test_no_shared_observation_fit_without_established_history(self):
        coarse=body('coarse',12.,6.)
        merge=option('one_source',0,[0],[coarse],.8)
        def forbidden(*args):raise AssertionError('unestablished identities must not fit extra bodies')
        selected,report=review_assignment(np.zeros((25,25,25)),self.parents,[coarse],[merge],
            [merge,self.death],{},self.settings,[1.,1.,1.],self.contact_evidence,
            historical_separation=lambda ids:dict(complete=True,separated=False),contact_proposals=forbidden)
        self.assertEqual(selected,[merge,self.death])
        self.assertEqual(report['scene_review']['shared_observation_proposals'][0]['status'],'not_established')

    def test_shared_motion_seed_survives_isolated_cost_compression(self):
        coarse=body('coarse',12.,6.)
        merge=option('one_source',0,[0],[coarse],.8)
        shared=dict(group_id='pair',parent_indices=[0,1],source_indices=[0])
        a=dict(self.a,source_indices=[0],shared_observation=shared)
        b=dict(self.b,source_indices=[],shared_observation=shared)
        moved=dict(b,hypothesis_id='b_motion_seed',cells=[body('b',17.)],
                   terms=dict(total=5.,motion=.02,shape=0.,complexity=0.))
        duplicate=dict(moved,hypothesis_id='duplicate',terms=dict(total=6.))
        scenes,_=enumerate_scenes([merge,self.death],[merge,self.death,a,b,moved,duplicate],merge,self.death)
        pairs=[s for s in scenes.values() if sum(len(o['cells']) for o in s)==2]
        self.assertEqual(len(pairs),2)
        self.assertTrue(any(any(o['hypothesis_id']=='b_motion_seed' for o in s) for s in pairs))
        self.assertFalse(any(any(o['hypothesis_id']=='duplicate' for o in s) for s in pairs))

    def test_incomplete_image_review_is_not_reported_as_negative_evidence(self):
        def evidence(*args, **kwargs):
            return dict(status='resource_limit', selected_name='selected',
                        reason='Estimated scene working memory exceeds configured budget')
        selected, report = review_assignment(np.zeros((25,25,25)), self.parents, self.candidates,
            self.hyp, [self.merge, self.death], {}, self.settings, [1.,1.,1.], evidence)
        self.assertEqual(selected, [self.merge, self.death])
        review = report['scene_review']['reviews'][0]
        self.assertEqual(review['status'], 'needs_review')
        self.assertIn('incomplete (resource_limit)', review['reason'])
        self.assertIn('not verified', review['reason'])

        # The same failed comparison must not acquire a misleading completed
        # status when the large body also appears in the volume alert list.
        parents, candidates = list(self.parents), list(self.candidates)
        chosen, hypotheses = [self.merge, self.death], list(self.hyp)
        for i in range(2, 5):
            cell = body(str(i), 30.*i)
            parents.append(cell)
            candidates.append(cell)
            ordinary = option(str(i), i, [i], [cell])
            chosen.append(ordinary)
            hypotheses.append(ordinary)
        _, report = review_assignment(np.zeros((25,25,155)), parents, candidates,
            hypotheses, chosen, {}, self.settings, [1.,1.,1.], evidence)
        flag = report['scene_review']['volume_flags'][0]
        self.assertEqual(flag['hypothesis_id'], 'merge')
        self.assertEqual(flag['status'], 'joint_scene_review_incomplete')
        self.assertEqual(flag['review_indices'], [0])

    def test_size_flag_does_not_force_division(self):
        parents = [body(str(i), 10*i, 2.) for i in range(8)]
        chosen = [option(str(i), i, [i], [body(str(i), 10*i, 2. if i else 6.)]) for i in range(8)]
        flags = volume_flags(parents, chosen)
        self.assertEqual(len(flags), 1)
        self.assertAlmostEqual(flags[0]['ratio_to_frame_median'], 27.)
        self.assertEqual(flags[0]['status'], 'requires_review')

    def test_one_parent_division_is_not_identity_restoration(self):
        div = option('div', 0, [0,1], self.candidates, .7, 'division')
        def evidence(image, plans, neighbors, spacing, **kwargs):
            # The division geometry is the same two bodies as continuations;
            # a scorer returning this hypothesis still cannot assert ancestry.
            return dict(status='needs_review', selected_name=None)
        selected, _ = review_assignment(np.zeros((25,25,25)), self.parents, self.candidates,
            self.hyp + [div], [self.merge, self.death], {}, self.settings, [1.,1.,1.], evidence)
        self.assertEqual(selected, [self.merge, self.death])

    def test_selected_division_cannot_bypass_existing_identity_review(self):
        division = option('wrong_division', 0, [0, 1], self.candidates, .7, 'division')
        def evidence(image, plans, neighbors, spacing, **kwargs):
            # Equal geometry provides no ancestry evidence. Explicit history
            # terms may resolve it; the review must at least expose the choice.
            return dict(status='needs_review', selected_name='selected')
        chosen, report = review_assignment(np.zeros((25,25,25)), self.parents, self.candidates,
            [division, self.a, self.b], [division, self.death], {}, self.settings,
            [1.,1.,1.], evidence)
        review = report['scene_review']['reviews'][0]
        self.assertEqual(review['selected_event_kind'], 'division')
        self.assertEqual(review['selected_body_count'], 2)
        self.assertTrue(any(p['independent_continuations'] for p in review['plans'].values()))
        self.assertEqual(chosen, [division, self.death])

    def test_real_division_without_a_disappearing_identity_is_not_blocked(self):
        division = option('division', 0, [0, 1], self.candidates, .7, 'division')
        def evidence(*args, **kwargs):
            self.fail('No identity loss: scene review must not invent another parent')
        chosen, report = review_assignment(np.zeros((25,25,25)), self.parents[:1], self.candidates,
            [division], [division], {}, self.settings, [1.,1.,1.], evidence)
        self.assertEqual(chosen, [division])
        self.assertEqual(report['scene_review']['reviews'], [])

    def test_conditional_identity_repair_is_recorded_in_solver_and_hypotheses(self):
        division = option('wrong_division', 0, [0, 1], self.candidates, .7, 'division')
        hypotheses = [division, self.a, self.b]
        original = [division, self.death]
        solver = dict(alternatives=[dict(hypothesis_id=o['hypothesis_id'],
            selected=o in original) for o in hypotheses + [self.death]])
        def score(pi, sources, cells):
            motion = float(np.linalg.norm(np.array(cells[0]['center_xyz'])
                           - self.parents[pi]['center_xyz']))
            return dict(residual=.2, normalized_residual=.4, motion=motion,
                shape=0., complexity=0., total=.4+motion, exact_full_roi=True), {}
        selected, report = review_assignment(np.zeros((25,25,25)), self.parents,
            self.candidates, hypotheses, original, solver, self.settings,
            [1.,1.,1.], lambda *a, **k: dict(status='needs_review'), score_option=score)
        self.assertEqual({o['parent_index'] for o in selected}, {0, 1})
        self.assertTrue(all(o['kind'] == 'continuation' for o in selected))
        self.assertTrue(all(o in hypotheses for o in selected))
        self.assertEqual({o['hypothesis_id'] for o in selected},
            {o['hypothesis_id'] for o in report['alternatives'] if o['selected']})
        self.assertEqual(solver['alternatives'][0]['selected'], True)
        self.assertTrue(report['scene_review']['reviews'][0]['identity_evidence']['changed'])
        self.assertEqual(sorted(c['center_xyz'] for o in selected for c in o['cells']),
                         sorted(c['center_xyz'] for c in division['cells']))

    def test_conditional_identity_does_not_hide_incomplete_image_review(self):
        division = option('wrong_division', 0, [0, 1], self.candidates, .7, 'division')
        def score(*args):
            self.fail('An incomplete image review must stop conditional repair')
        selected, report = review_assignment(np.zeros((25,25,25)), self.parents,
            self.candidates, [division, self.a, self.b], [division, self.death],
            {}, self.settings, [1.,1.,1.],
            lambda *a, **k: dict(status='resource_limit', reason='Memory budget'),
            score_option=score)
        self.assertEqual(selected, [division, self.death])
        review = report['scene_review']['reviews'][0]
        self.assertEqual(review['image_evidence']['status'], 'resource_limit')
        self.assertIn('not verified', review['reason'])

    def test_large_body_gets_image_recheck_without_forcing_a_split(self):
        parents = [body(str(i), i*20., 2.) for i in range(4)]
        large = option('large', 0, [0, 1], [body('large', 8., 6.)])
        candidates = [body('d0', 4.), body('d1', 12.)]
        chosen = [large]
        for i in range(1, 4):
            candidates.append(body('d'+str(i+1), i*20.))
            chosen.append(option(str(i), i, [i+1], [candidates[-1]]))
        division = option('possible_split', 0, [0, 1], candidates[:2], .9, 'division')
        calls = []
        def evidence(image, plans, neighbors, spacing, **kwargs):
            calls.append(plans)
            return dict(status='selected', selected_name='bodies_2')
        selected, report = review_assignment(np.zeros((25,25,85)), parents, candidates,
            chosen + [division], chosen, {}, self.settings, [1.,1.,1.], evidence)
        self.assertEqual(selected, chosen)
        self.assertTrue(calls)
        self.assertFalse(report['scene_review']['division_review']['changed'])
        self.assertFalse(report['scene_review']['division_review']['reviews'][0]['alternatives'][0]['positive_support']['supported'])
        flag = report['scene_review']['volume_flags'][0]
        self.assertIn('image_evidence', flag)
        self.assertEqual(flag['status'], 'needs_review')

    def test_cost_gap_flag_does_not_gate_image_review(self):
        self.a['terms']['total'] = 4.
        def evidence(*args, **kwargs):
            return dict(status='needs_review', selected_name='selected')
        _, report = review_assignment(np.zeros((25,25,25)), self.parents, self.candidates,
            self.hyp, [self.merge, self.death], {}, self.settings, [1.,1.,1.], evidence)
        review = report['scene_review']['reviews'][0]
        self.assertFalse(review['close_legacy_costs'])
        self.assertIn('image_evidence', review)

    def identity_fixture(self):
        merge = option('merge', 0, [0, 1], [self.union], .01, 'merge_correction')
        death = option('b_disappearance', 1, [], [], 1.05, 'disappearance')
        correct = [option('correct_a', 0, [0], [self.left], .8),
                   option('correct_b', 1, [1], [self.right], .8)]
        swapped = [option('swapped_a', 0, [1], [self.right], .6),
                   option('swapped_b', 1, [0], [self.left], .6)]
        for candidate in swapped:
            candidate['terms']['motion'] = .5
        return merge, death, correct, swapped

    def test_six_models_do_not_use_image_residual_to_swap_identical_geometry(self):
        merge, death, correct, swapped = self.identity_fixture()
        # Legacy totals prefer the wrong identity even though the independent
        # geometry is identical and only its parent allocation changes.
        self.assertLess(sum(o['terms']['total'] for o in swapped),
                        sum(o['terms']['total'] for o in correct))
        selected, report = review_assignment(self.two_image, [self.left, self.right],
            [self.left, self.right], [merge] + correct + swapped, [merge, death], {},
            self.settings, [1., 1., 2.], compare_scenes)
        self.assertEqual({o['hypothesis_id'] for o in selected}, {'correct_a', 'correct_b'})
        review = report['scene_review']['reviews'][0]
        evidence = review['image_evidence']
        self.assertEqual(len(evidence['model_reports']), 6)
        self.assertIn('structural prior', evidence['identity_resolution'])
        for plan in review['identity_priors']['plans'].values():
            for entry in plan['hypotheses']:
                self.assertNotIn('total', entry['components'])
                self.assertNotIn('normalized_residual', entry['components'])

    def test_missing_identity_term_keeps_real_geometry_tie_unresolved(self):
        merge, death, correct, swapped = self.identity_fixture()
        del correct[0]['terms']['motion']
        selected, report = review_assignment(self.two_image, [self.left, self.right],
            [self.left, self.right], [merge] + correct + swapped, [merge, death], {},
            self.settings, [1., 1., 2.], compare_scenes)
        self.assertEqual(selected, [merge, death])
        review = report['scene_review']['reviews'][0]
        self.assertEqual(review['status'], 'needs_review')
        self.assertFalse(review['identity_priors']['supplied_to_motion_priors'])
        self.assertTrue(review['identity_priors']['unresolved_plans'])
        self.assertEqual(review['image_evidence']['status'], 'needs_review')

    def test_structural_terms_and_declared_endpoints_are_auditable(self):
        unseen = option('unseen', 0, [], [self.left], 999., 'unobserved_continuation')
        unseen['terms'].update(motion=.1, shape=.2, complexity=.3, unobserved_penalty=.4)
        death = option('death', 1, [], [], 999., 'disappearance')
        birth = option('birth', None, [0], [self.right], 999., 'birth')
        priors, audit = structural_identity_priors(
            {'observed': [unseen], 'endpoints': [death, birth]}, self.settings)
        self.assertAlmostEqual(priors['observed'], 1.)
        self.assertAlmostEqual(priors['endpoints'], 2.25)
        self.assertEqual(audit['plans']['observed']['hypotheses'][0]['components'],
                         dict(motion=.1, shape=.2, complexity=.3, unobserved_penalty=.4))
        for term, bad in [('shape', float('nan')), ('complexity', float('inf')),
                          ('unobserved_penalty', None)]:
            invalid = deepcopy(unseen)
            invalid['terms'][term] = bad
            priors, audit = structural_identity_priors({'bad': [invalid]}, self.settings)
            self.assertIsNone(priors)
            self.assertIn(term, audit['plans']['bad']['hypotheses'][0]['missing_or_nonfinite'])
            json.dumps(audit, allow_nan=False)

    def test_competing_disappearances_are_permutation_invariant_with_six_models(self):
        merge = option('merge', 0, [0, 1], [self.union], .01, 'merge_correction')
        deaths = [option('b_disappearance', 1, [], [], 1.05, 'disappearance'),
                  option('c_disappearance', 2, [], [], 1.05, 'disappearance')]
        parents = [self.left, body('b', 60.), body('c', 70.)]
        hypotheses = [merge, option('a', 0, [0], [self.left], 1.1),
                      option('b', 1, [1], [self.right], 1.1),
                      option('c', 2, [1], [self.right], 1.1)]
        for order in (deaths, list(reversed(deaths))):
            chosen = [merge] + order
            selected, report = review_assignment(self.two_image, parents,
                [self.left, self.right], hypotheses, chosen, {}, self.settings,
                [1., 1., 2.], compare_scenes)
            self.assertEqual(selected, chosen)
            reviews = report['scene_review']['reviews']
            self.assertEqual(len(reviews), 2)
            for review in reviews:
                self.assertEqual(review['competing_disappearing_parent_ids'], ['b', 'c'])
                self.assertTrue(review['identity_competition_requires_review'])
                self.assertFalse(review['changed'])
                self.assertEqual(review['status'], 'needs_review')
                self.assertEqual(review['image_evidence']['status'], 'selected')




class SharedDisappearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        first, left, right, union = two_body_fixture()
        def shift(cell, name):
            moved = deepcopy(cell)
            moved['cell_id'] = name
            moved['center_xyz'][0] += first.shape[2]
            return moved
        third, fourth, other_union = shift(left, 'c'), shift(right, 'd'), shift(union, 'right_union')
        cls.image = np.concatenate((first, first), axis=2)
        cls.parents = [left, third, body('lost', 90.)]
        cls.candidates = [left, right, third, fourth]
        cls.merges = [option('left_merge', 0, [0, 1], [union], .01, 'merge_correction'),
                      option('right_merge', 1, [2, 3], [other_union], .01, 'merge_correction')]
        cls.death = option('lost_disappearance', 2, [], [], 1.05, 'disappearance')
        cls.hypotheses = cls.merges + [option('left_cont', 0, [0], [left], 1.1),
            option('right_cont', 1, [2], [third], 1.1),
            option('lost_on_left', 2, [1], [right], 1.1),
            option('lost_on_right', 2, [3], [fourth], 1.1)]
        cls.settings = dict(birth_cost=1.2, disappearance_cost=1.05,
                            roi_extent_multiplier=2., extra_body_penalty=.03)

    def check_competition(self, chosen, evidence):
        selected, report = review_assignment(self.image, self.parents, self.candidates,
            self.hypotheses, chosen, {}, self.settings, [1., 1., 2.], evidence)
        self.assertEqual(selected, chosen)
        reviews = report['scene_review']['reviews']
        self.assertEqual(len(reviews), 2)
        for r in reviews:
            self.assertEqual(r['status'], 'needs_review')
            self.assertFalse(r['changed'])
            self.assertTrue(r['identity_competition_requires_review'])
            self.assertEqual(r['competing_merged_hypothesis_ids'], ['left_merge', 'right_merge'])
            self.assertEqual(r['competing_merged_parent_ids'], ['a', 'c'])
            self.assertEqual(r['competing_disappearing_hypothesis_ids'], ['lost_disappearance'])
            self.assertEqual(r['competing_disappearing_parent_ids'], ['lost'])
            self.assertEqual({(edge['merged_hypothesis_id'], edge['disappearing_hypothesis_id'])
                              for edge in r['identity_competition_edges']},
                             {('left_merge', 'lost_disappearance'), ('right_merge', 'lost_disappearance')})
        return reviews

    def test_shared_disappearance_preserves_all_six_selected_orders(self):
        from itertools import permutations
        def evidence(image, plans, neighbors, spacing, **kwargs):
            return dict(status='selected', selected_name=next(n for n, cells in plans.items() if len(cells)==2))
        for chosen in permutations(self.merges + [self.death]):
            self.check_competition(list(chosen), evidence)

    def test_shared_disappearance_preserves_both_regions_with_real_six_models(self):
        for merges in (self.merges, list(reversed(self.merges))):
            reviews = self.check_competition(merges + [self.death], compare_scenes)
            for r in reviews:
                self.assertEqual(r['image_evidence']['status'], 'selected')
                self.assertEqual(len(r['image_evidence']['model_reports']), 6)



class PotentialCompetitionTests(unittest.TestCase):
    def fixture(self):
        parents = [body('N', 0.), body('M', 20.), body('P', 40.),
                   body('D', 0.), body('E', 4.)]
        candidates = [body(str(i), i*20.) for i in range(6)]
        merged = [option('N_old', 0, [0, 1], [body('N', 0., 5.)], kind='merge_correction'),
                  option('M_old', 1, [2, 3], [body('M', 20., 5.)], kind='merge_correction'),
                  option('P_old', 2, [4, 5], [body('P', 40., 5.)], kind='merge_correction')]
        hypotheses = merged + [option('N_cont', 0, [0], [body('N', -4., 1.)]),
            option('E_cont', 4, [1], [body('E', 4., 1.)]),
            option('M_cont', 1, [2], [body('M', 20., 1.)]),
            option('D_from_M', 3, [3], [body('D', 0., 1.)]),
            option('P_cont', 2, [4], [body('P', 40., 1.)]),
            option('D_from_P', 3, [5], [body('D', 46., 1.)])]
        deaths = [option('D_disappearance', 3, [], [], 1.05, 'disappearance'),
                  option('E_disappearance', 4, [], [], 1.05, 'disappearance')]
        settings = dict(birth_cost=.6, disappearance_cost=1.05,
                        extra_body_penalty=.03, roi_extent_multiplier=2.)
        return parents, candidates, merged, hypotheses, deaths, settings

    def test_later_geometry_change_cannot_create_unrecorded_identity_competition(self):
        parents, candidates, merged, hypotheses, deaths, settings = self.fixture()
        def evidence(image, plans, neighbors, spacing, **kwargs):
            winner = next(n for n, cs in plans.items() if n != 'selected' and len(cs) == 2)
            return dict(status='selected', selected_name=winner, changed=True)
        expected = {'N_cont', 'E_cont', 'M_old', 'P_old', 'D_disappearance'}
        for order in (merged, [merged[2], merged[0], merged[1]]):
            chosen, report = review_assignment(np.zeros((1,1,1)), parents, candidates,
                hypotheses, order+deaths, {}, settings, [1.,1.,1.], evidence)
            self.assertEqual({o['hypothesis_id'] for o in chosen}, expected)
            competitors = [r for r in report['scene_review']['reviews'] if 'D' in r['parent_ids']]
            self.assertTrue(competitors)
            for r in competitors:
                self.assertTrue(r['identity_competition_requires_review'])
                self.assertFalse(r['changed'])
                self.assertEqual(r['status'], 'needs_review')
                self.assertEqual(r['competing_merged_hypothesis_ids'], ['M_old', 'P_old'])

    def test_potential_graph_does_not_relax_actual_neighbor_feasibility(self):
        _, _, merged, hypotheses, deaths, _ = self.fixture()
        selected = merged+deaths
        actual, _ = enumerate_scenes(selected, hypotheses+deaths, merged[1], deaths[0])
        potential, _ = enumerate_scenes(selected, hypotheses+deaths, merged[1], deaths[0],
                                         check_outside_geometry=False)
        independent = lambda plans: any(all(len(o['cells']) == 1 and o['source_indices'] for o in scene)
                                        for scene in plans.values())
        self.assertFalse(independent(actual))
        self.assertTrue(independent(potential))

    def test_all_geometry_variants_contribute_before_cost_compression(self):
        _, _, merged, hypotheses, deaths, _ = self.fixture()
        # The cheaper same-allocation proposal overlaps M internally. It must
        # not suppress the expensive valid variant when discovering the edge.
        cheap = option('cheap_bad_D', 3, [3], [body('D', 20., 1.)], -.5)
        potential, _ = enumerate_scenes(merged+deaths, hypotheses+deaths+[cheap],
            merged[1], deaths[0], check_outside_geometry=False)
        self.assertTrue(any({o['hypothesis_id'] for o in s} == {'M_cont', 'D_from_M'}
                            for s in potential.values()))
        invalid = [o for o in hypotheses+deaths if o['hypothesis_id'] != 'D_from_M']+[cheap]
        no_edge, _ = enumerate_scenes(merged+deaths, invalid, merged[1], deaths[0],
                                        check_outside_geometry=False)
        self.assertFalse(any(all(len(o['cells']) == 1 and o['source_indices'] for o in s)
                             for s in no_edge.values()))


class SolverSelectionProvenanceTests(unittest.TestCase):
    def fixture(self):
        parents = [body('a', 8.), body('b', 16.)]
        candidates = [body('d0', 8.), body('d1', 16.)]
        merge = option('merge', 0, [0, 1], [body('big', 12., 6.)], .8, 'merge_correction')
        death = option('b_disappearance', 1, [], [], 1.05, 'disappearance')
        a = option('a_cont', 0, [0], [candidates[0]], 1.1)
        b = option('b_cont', 1, [1], [candidates[1]], 1.1)
        hypotheses = [merge, a, b]
        solver = dict(objective=1.85, status='optimal', mip_gap=0.,
            alternatives=[dict(hypothesis_id=o['hypothesis_id'], selected=o in [merge, death])
                          for o in [merge, death, a, b]])
        settings = dict(birth_cost=.6, disappearance_cost=1.05,
                        extra_body_penalty=.03, roi_extent_multiplier=2.)
        return parents, candidates, hypotheses, [merge, death], solver, settings

    @staticmethod
    def evidence(image, plans, neighbors, spacing, **kwargs):
        return dict(status='selected', selected_name=next(n for n, cs in plans.items() if len(cs) == 2))

    def test_current_flags_match_reviewed_choices_and_initial_solver_is_preserved(self):
        parents, candidates, hypotheses, chosen, solver, settings = self.fixture()
        original = deepcopy(solver)
        selected, report = review_assignment(np.zeros((1,1,1)), parents, candidates,
            hypotheses, chosen, solver, settings, [1.,1.,1.], self.evidence)
        self.assertEqual(solver, original)
        self.assertEqual({o['hypothesis_id'] for o in report['alternatives'] if o['selected']},
                         {o['hypothesis_id'] for o in selected})
        self.assertEqual({o['hypothesis_id'] for o in report['alternatives'] if o['original_selected']},
                         {'merge', 'b_disappearance'})
        self.assertEqual(report['original_solver_selection']['selected_hypotheses'],
                         ['b_disappearance', 'merge'])
        self.assertEqual(report['original_solver_selection']['objective'], 1.85)
        self.assertEqual(report['original_solver_selection']['status'], 'optimal')

    def test_repeated_review_does_not_overwrite_initial_flags_or_solver_receipt(self):
        parents, candidates, hypotheses, chosen, solver, settings = self.fixture()
        selected, first = review_assignment(np.zeros((1,1,1)), parents, candidates,
            hypotheses, chosen, solver, settings, [1.,1.,1.], self.evidence)
        saved = deepcopy(first['original_solver_selection'])
        first['objective'] = 2.2
        first['status'] = 'revised by image evidence'
        final, second = review_assignment(np.zeros((1,1,1)), parents, candidates,
            hypotheses, selected, first, settings, [1.,1.,1.], self.evidence)
        self.assertEqual(second['original_solver_selection'], saved)
        self.assertEqual({o['hypothesis_id'] for o in second['alternatives'] if o['original_selected']},
                         {'merge', 'b_disappearance'})
        self.assertEqual({o['hypothesis_id'] for o in second['alternatives'] if o['selected']},
                         {o['hypothesis_id'] for o in final})

if __name__ == '__main__':
    unittest.main()
