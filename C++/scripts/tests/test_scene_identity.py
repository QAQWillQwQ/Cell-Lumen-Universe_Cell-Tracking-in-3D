import unittest
from copy import deepcopy
import numpy as np

import hayes_hierarchy_runtime as rt
from hayes_tracking.scene_evidence import geometry_key
from hayes_tracking.scene_identity import review_fixed_geometry_identities


def body(name, x):
    return dict(cell_id=name, center_xyz=[x, 10., 10.],
                shape_matrix=(np.eye(3) * 4.).tolist())


def option(name, parent, sources, bodies, kind='continuation', structural=0.):
    return dict(hypothesis_id=name, parent_index=parent, source_indices=sources,
                cells=bodies, kind=kind,
                terms=dict(total=.7 + structural, residual=.1, normalized_residual=.7,
                           motion=structural, shape=0., complexity=0., exact_full_roi=True))


class FixedGeometryIdentityTests(unittest.TestCase):
    def setUp(self):
        self.parents = [body('a', 8.), body('b', 18.)]
        self.candidates = [body('d0', 8.), body('d1', 18.)]
        self.div = option('division', 0, [0, 1], deepcopy(self.candidates), 'division', .03)
        self.death = option('b_death', 1, [], [], 'disappearance')
        # Existing optimized continuations have different fitted geometry.
        self.a = option('a_cont', 0, [0], [body('fit_a', 8.2)])
        self.b = option('b_cont', 1, [1], [body('fit_b', 17.8)])
        self.scenes = dict(selected=[self.div, self.death], independent=[self.a, self.b])
        self.settings = dict(birth_cost=1.2, disappearance_cost=1.05,
            roi_extent_multiplier=2., screen_voxels=100, extra_body_penalty=.03,
            motion_weight=.01, volume_weight=.01)
        z, y, x = np.indices((24, 24, 30))
        self.image = 10. + 100.*(np.exp(-((x-8.)**2+(y-10.)**2+(z-10.)**2)/4.)
                       + np.exp(-((x-18.)**2+(y-10.)**2+(z-10.)**2)/4.))
        self.calls = []

    def score(self, pi, sources, cells):
        domain = rt.Domain(self.image, self.parents[pi], self.candidates,
                           self.settings, np.ones(3))
        terms = domain.score(cells, exact=True)
        self.calls.append((pi, sources, deepcopy(cells), deepcopy(terms)))
        return terms, domain.description

    def run_review(self, **kw):
        return review_fixed_geometry_identities(self.scenes, kw.pop('outside', []),
            self.parents, self.candidates, self.settings, kw.pop('score', self.score), **kw)

    def test_restores_two_identities_without_moving_any_selected_body(self):
        before = deepcopy(self.scenes)
        replacement, generated, audit = self.run_review()
        self.assertEqual(audit['status'], 'corrected')
        self.assertEqual(self.scenes, before)
        self.assertEqual([o['parent_index'] for o in replacement], [0, 1])
        self.assertEqual([o['cells'][0]['center_xyz'][0] for o in replacement], [8., 18.])
        self.assertEqual(geometry_key([c for o in replacement for c in o['cells']]),
                         geometry_key(self.div['cells']))
        self.assertEqual(len(generated), 4)
        self.assertEqual(len(self.calls), 4)
        for o in generated:
            domain = rt.Domain(self.image, self.parents[o['parent_index']], self.candidates,
                               self.settings, np.ones(3))
            self.assertEqual(o['terms'], domain.score(o['cells'], exact=True))
            self.assertFalse(o['conditional_identity']['geometry_optimized'])
        self.assertIn('not newly verified', audit['image_claim'])

    def test_no_new_identity_when_no_independent_proposal(self):
        del self.scenes['independent']
        replacement, generated, audit = self.run_review()
        self.assertIsNone(replacement)
        self.assertEqual(generated, [])
        self.assertEqual(self.calls, [])
        self.assertEqual(audit['status'], 'needs_review')

    def test_one_body_merge_never_becomes_two_new_bodies(self):
        self.div['cells'] = [body('union', 13.)]
        replacement, generated, audit = self.run_review()
        self.assertIsNone(replacement)
        self.assertFalse(generated)
        self.assertEqual(audit['status'], 'not_applicable')

    def test_duplicate_sources_and_wrong_parents_do_not_support_repair(self):
        for change in ({'source_indices': [0]}, {'source_indices': [1, 1]},
                       {'parent_index': 0}, {'parent_index': 2}, {'source_indices': [2]},
                       {'kind': 'birth'}, {'source_indices': []}):
            with self.subTest(change=change):
                original = deepcopy(self.b)
                self.b.update(change)
                replacement, _, _ = self.run_review()
                self.assertIsNone(replacement)
                self.b.clear(); self.b.update(original)
        self.assertEqual(self.calls, [])

    def test_outside_body_conflict_and_internal_conflict_block_repair(self):
        third = option('third', 2, [2], [body('c', 18.)])
        replacement, generated, _ = self.run_review(outside=[third])
        self.assertIsNone(replacement)
        self.assertFalse(generated)
        self.div['cells'][1]['center_xyz'] = [8.5, 10., 10.]
        replacement, generated, _ = self.run_review()
        self.assertIsNone(replacement)
        self.assertFalse(generated)

    def test_shared_competition_is_unresolved_before_any_rescoring(self):
        replacement, generated, audit = self.run_review(competition_requires_review=True)
        self.assertIsNone(replacement)
        self.assertFalse(generated)
        self.assertEqual(self.calls, [])
        self.assertEqual(audit['status'], 'needs_review')

    def test_full_assignment_ownership_is_checked_beyond_local_region(self):
        duplicate = option('outside_duplicate', 1, [], [])
        replacement, generated, audit = self.run_review(outside=[duplicate])
        self.assertIsNone(replacement)
        self.assertFalse(generated)
        self.assertIn('every parent and candidate', audit['reason'])

    def test_equal_structural_scores_do_not_arbitrarily_select_parent(self):
        def score(pi, sources, cells):
            result, domain = self.score(pi, sources, cells)
            result.update(motion=0., shape=0., complexity=0.)
            return result, domain
        replacement, _, audit = self.run_review(score=score)
        self.assertIsNone(replacement)
        self.assertEqual(len(audit['lowest_prior_names']), 2)
        self.assertEqual(audit['status'], 'needs_review')

    def test_missing_terms_and_nonexact_rescores_cannot_be_used(self):
        def bad(pi, sources, cells):
            result, domain = self.score(pi, sources, cells)
            result['exact_full_roi'] = False
            return result, domain
        with self.assertRaisesRegex(ValueError, 'exact Domain.score'):
            self.run_review(score=bad)
        self.div['terms'].pop('motion')
        replacement, _, audit = self.run_review()
        self.assertIsNone(replacement)
        self.assertEqual(audit['status'], 'needs_review')

    def test_scoring_must_not_refit_geometry(self):
        def bad(pi, sources, cells):
            cells[0]['center_xyz'][0] += .1
            return self.score(pi, sources, cells)
        with self.assertRaisesRegex(ValueError, 'changed fixed geometry'):
            self.run_review(score=bad)

    def test_proposal_and_body_order_do_not_change_selected_identity(self):
        original = self.run_review()[0]
        self.scenes['selected'].reverse()
        self.div['cells'].reverse()
        self.scenes['independent'].reverse()
        self.scenes['duplicate'] = deepcopy(self.scenes['independent'])
        alternate, generated, _ = self.run_review()
        self.assertEqual(original, alternate)
        self.assertEqual(len(generated), 4)


if __name__ == '__main__':
    unittest.main()
