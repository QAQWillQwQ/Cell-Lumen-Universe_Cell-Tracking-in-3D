"""Regression for a neighboring cell's shoulder being reported as a daughter."""
import unittest

import numpy as np

from hayes_tracking.scene_division_flank import persistent_flank, review_selected_division_flanks


def cell(x, name, radius=3):
    return dict(cell_id=name, center_xyz=[x, 35., 35.],
                shape_matrix=np.diag([radius**2] * 3).tolist())


class FlankReview(unittest.TestCase):
    def setUp(self):
        z, y, x = np.ogrid[:71, :71, :81]
        def peak(center, width, light):
            return light * np.exp(-((x-center)**2 + (y-35)**2 + (z-35)**2)/(2*width**2))
        self.parent = cell(28, 'mother', 5)
        self.children = [cell(28, 'first', 5), cell(40, 'second')]
        self.neighbor = cell(46, 'neighbor', 4)
        self.image = peak(28, 3, 100) + peak(46, 5, 80)
        self.divided = self.image + peak(40, 1.4, 95)

    def review(self, current, previous, children=None, neighbors=None):
        return persistent_flank(current, previous, self.parent, children or self.children,
                                [1., 1., 1.], [(self.neighbor,self.neighbor)] if neighbors is None else neighbors)[0]

    def test_requires_same_other_cell_across_both_frames(self):
        self.assertEqual(self.review(self.image, self.image), 0)
        self.assertEqual(self.review(self.image, self.image, self.children[::-1]), 1)
        self.assertIsNone(self.review(self.image, self.image, neighbors=[]))
        self.assertIsNone(self.review(self.image, self.image, neighbors=[(cell(60, 'distant'),self.neighbor)]))

    def test_true_or_unresolved_peaks_remain_divisions(self):
        self.assertIsNone(self.review(self.divided, self.image))
        self.assertIsNone(self.review(self.image, self.divided))
        self.assertIsNone(self.review(np.zeros_like(self.image), self.image))
        self.assertIsNone(self.review(self.image, None))

    def test_source_tokens_and_unchanged_neighbor(self):
        chosen = [dict(parent_index=0, kind='division', source_indices=[0,1],
                       cells=self.children, hypothesis_id='division'),
                  dict(parent_index=1, kind='continuation', source_indices=[2],
                       cells=[self.neighbor], hypothesis_id='neighbor')]
        score = lambda *args: ({'total': 2., 'exact_full_roi': True}, {})
        args = (self.image, self.image, [self.parent, self.neighbor], self.children+[self.neighbor],
                chosen, [1.,1.,1.], score)
        result, generated, audit = review_selected_division_flanks(*args)
        self.assertEqual(len(generated), 1)
        self.assertEqual(result[0]['source_indices'], [0,1])
        self.assertEqual(result[0]['cells'][0]['cell_id'], 'mother')
        self.assertEqual(audit[0]['neighbor_id'], 'neighbor')
        self.assertIs(result[1], chosen[1])
        self.assertFalse(review_selected_division_flanks(*args, protected_hypotheses=['division'])[1])


if __name__ == '__main__':
    unittest.main()
