"""A visible image component and its lineage parent require separate evidence."""
import unittest
from unittest.mock import Mock, patch

import numpy as np

from hayes_tracking import scene_source_review as review


def body(x):
    return dict(center_xyz=[float(x), 10., 10.], shape_matrix=(np.eye(3)*4).tolist())


class TestSceneSourceReview(unittest.TestCase):
    def setUp(self):
        self.parents = [dict(body(10), cell_id='p'), dict(body(20), cell_id='q')]
        self.sources = [dict(body(10), cell_id='a'), dict(body(20), cell_id='b')]
        self.merge = dict(hypothesis_id='union', kind='merge_correction', parent_index=0,
                          cells=[body(15)], source_indices=[0, 1])
        self.death = dict(hypothesis_id='q_disappearance', kind='disappearance', parent_index=1,
                          cells=[], source_indices=[])
        self.settings = dict(merge_source_review='persistent_image_basins', minimum_axis=.5,
                             roi_extent_multiplier=1.5, birth_cost=.6)

    def test_parentless_observation_and_distinct_existing_ids(self):
        self.assertEqual(review._owners([body(10), body(30)], self.parents, 0, {0}), [0, None])
        self.assertEqual(review._owners(self.sources, self.parents, 0, {0, 1}), [0, 1])
        self.assertIsNone(review._owners(self.sources, self.parents, 0, {0}))

    def test_overlapping_parent_envelope_does_not_assign_identity(self):
        large = dict(body(15), shape_matrix=(np.eye(3)*100).tolist())
        self.assertIsNone(review._owners(self.sources, [large], 0, {0}))
        self.assertIsNone(review._owners(self.sources, [body(10), body(10)], 0, {0, 1}))

    @patch.object(review, '_previous_basins')
    @patch.object(review, '_support', return_value={'supported': True})
    @patch.object(review, 'source_basin_proposal')
    def test_replacement_conserves_sources_and_existing_parents(self, measure, support, prior):
        measure.return_value = dict(bodies=self.sources, source_groups=[[0],[1]],
                                    peaks_xyz=[[10,10,10],[20,10,10]])
        prior.return_value = [self.sources]
        compare = Mock(return_value={'status': 'selected', 'selected_name': 'lobes'})
        score = Mock(return_value=({'total': .25}, {}))
        image = np.zeros((32,32,32))
        def run(parents, chosen, **kw):
            return review.review_source_basins(image, parents, self.sources, chosen,
                self.settings, [1,1,1], compare, score, lambda:image, **kw)

        result, additions, audit = run(self.parents, [self.merge, self.death])
        self.assertEqual(result, additions)
        self.assertEqual([o['kind'] for o in result], ['continuation','continuation'])
        self.assertEqual([o['parent_index'] for o in result], [0, 1])
        self.assertEqual([o['source_indices'] for o in result], [[0], [1]])
        self.assertEqual(audit['changed_count'], 1)
        result, _, _ = run(self.parents[:1], [self.merge])
        self.assertEqual([o['kind'] for o in result], ['continuation','birth'])
        self.assertIsNone(result[1]['parent_index'])
        self.assertEqual(result[1]['terms']['total'], .6)
        chosen = [self.merge,self.death]
        self.assertEqual(run(self.parents, chosen, protected_hypotheses=['union'])[0], chosen)
        self.assertEqual(run(self.parents, chosen, protected_hypotheses=['q_disappearance'])[0], chosen)
        prior.return_value = None
        self.assertEqual(run(self.parents, chosen)[0], chosen)
        compare.return_value = dict(status='fit_failed')
        with self.assertRaises(RuntimeError):
            run(self.parents, chosen)
