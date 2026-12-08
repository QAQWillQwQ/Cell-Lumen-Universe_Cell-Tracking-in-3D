"""Endpoint recovery requires a traced shared observation and a distinct image peak."""
from copy import deepcopy
import unittest

import numpy as np

from hayes_tracking.shared_endpoint import review_shared_endpoints


def body(cid, x):
    return dict(cell_id=cid, center_xyz=[x, 22, 10], shape_matrix=np.diag([16.,16.,4.]).tolist())


class SharedEndpointTests(unittest.TestCase):
    def setUp(self):
        self.baseline = dict(
            frames=[dict(frame=f, cells=[body('a', 22), body('b', 45)]) for f in (1,2)],
            edges=[dict(from_frame=1, to_frame=2, from_cell_id=k, to_cell_id=k,
                        kind='continuation') for k in ('a','b')])
        self.tracked = deepcopy(self.baseline)
        # Exercise a downstream renaming; the join must use physical evidence.
        for frame in self.tracked['frames']:
            frame['cells'][0]['cell_id'] = 'tracked'
        self.tracked['edges'][0].update(from_cell_id='tracked', to_cell_id='tracked')
        for cell in self.baseline['frames'][1]['cells']:
            cell.update(event='continuation', source_candidate_ids=['native_1'],
                        shared_observation=dict(group_id='pair'))
        z,y,x = np.mgrid[:25,:50,:65]
        self.image = (20. + 0.3*x + 0.03*y + 200*np.exp(-((x-26)**2/6+(y-22)**2/6+(z-10)**2/2))
                      + 150*np.exp(-((x-45)**2/6+(y-22)**2/6+(z-10)**2/2)))

    def review(self):
        return review_shared_endpoints(self.tracked, self.baseline, {(2,'tracked')},
                                       lambda frame: self.image, [1.,1.,2.], 1.5)

    def test_single_peak_keeps_observation_without_using_labels(self):
        previous = deepcopy(self.tracked)
        result = self.review()
        self.assertEqual(result['shifts'], [dict(frame=2, cell_id='tracked', center_xyz=[26,22,10])])
        self.assertEqual(result['reviews'][0]['baseline_id'], 'a')
        self.assertEqual(self.tracked, previous)

    def test_unsupported_flat_image_and_occupied_peak_remain_trim_candidates(self):
        image = self.image.copy()
        self.image.fill(0)
        self.assertEqual(self.review()['reviews'][0]['status'], 'no_unique_peak')
        self.image = image
        self.tracked['frames'][1]['cells'][1]['center_xyz'][0] = 30
        result = self.review()
        self.assertEqual(result['reviews'][0]['status'], 'occupied_peak')
        self.assertEqual(result['shifts'], [])

    def test_relinked_parent_or_unshared_pose_cannot_claim_the_peak(self):
        self.tracked['frames'][0]['cells'][0]['center_xyz'][0] = 44
        self.assertEqual(self.review()['reviews'], [])
        self.tracked['frames'][0]['cells'][0]['center_xyz'][0] = 22
        del self.baseline['frames'][1]['cells'][1]['shared_observation']
        self.assertEqual(self.review()['reviews'], [])

    def test_two_image_peaks_do_not_resolve_a_single_endpoint(self):
        z,y,x = np.mgrid[:25,:50,:65]
        self.image += 200*np.exp(-((x-18)**2/6+(y-22)**2/6+(z-10)**2/2))
        result = self.review()
        self.assertEqual(result['reviews'][0]['status'], 'no_unique_peak')
        self.assertEqual(result['shifts'], [])
