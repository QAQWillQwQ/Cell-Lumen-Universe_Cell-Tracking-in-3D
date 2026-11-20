import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hayes_tracking.temporal_registration import Patch
class RegistrationAnchorTests(unittest.TestCase):
 def context(self):
  rng=np.random.default_rng(150);source=rng.normal(size=(35,37,45));target=2*np.roll(source,(0,0,8),axis=(0,1,2))+4;cell=dict(cell_id='daughter',center_xyz=[18.,18.,17.],shape_matrix=np.diag([4.,4.,4.]).tolist());return Patch(source,target,cell,[],np.ones(3),dict(roi_extent_multiplier=1.5,screen_voxels=300,search_radius_multiplier=2.5))
 def test_existing_anchor_beyond_child_radius_is_a_competitor(self):
  p=self.context();original=np.array(p.bounds);anchor=dict(cell_id='mother',center_xyz=[26.,18.,17.],shape_matrix=np.diag([16.,9.,9.]).tolist());automatic=p.fit();r=p.fit_from_anchor(anchor);self.assertTrue(r['anchor']['outside_automatic_bounds']);self.assertTrue(r['success']);np.testing.assert_allclose(r['cell']['center_xyz'],anchor['center_xyz'],atol=1e-4);self.assertLess(r['after']['normalized_mse'],1e-10);self.assertGreater(automatic['after']['normalized_mse'],.1);np.testing.assert_array_equal(p.bounds,original);self.assertEqual(r['anchor']['cell_id'],'mother')
 def test_bad_anchor_is_not_silently_used(self):
  p=self.context()
  for tensor in [np.diag([1,1,-1]),np.array([[1,2,0],[0,1,0],[0,0,1]])]:
   with self.assertRaises(ValueError):p.fit_from_anchor(dict(center_xyz=[2,2,2],shape_matrix=tensor))
 def test_fit_failure_restores_automatic_domain(self):
  p=self.context();before=np.array(p.bounds)
  with patch.object(p,'_fit_from',side_effect=RuntimeError('fit failed')):
   with self.assertRaises(RuntimeError):p.fit_from_anchor(dict(center_xyz=[26.,18.,17.],shape_matrix=np.eye(3)))
  np.testing.assert_array_equal(p.bounds,before)
if __name__=='__main__':unittest.main()
