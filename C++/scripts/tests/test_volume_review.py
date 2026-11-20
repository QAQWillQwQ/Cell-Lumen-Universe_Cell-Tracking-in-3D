"""Volume review diagnostics must not turn size alone into biological labels."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import unittest
from copy import deepcopy
from unittest.mock import patch
import numpy as np
from hayes_tracking.scene_assignment import volume_flags, review_assignment

def body(i, volume):
    return dict(cell_id=str(i), center_xyz=[i*30., 10., 10.],
                shape_matrix=(np.eye(3)*volume**(2/3)).tolist())
def fixtures(old, new, kind='continuation'):
    parents=[body(i,v) for i,v in enumerate(old)]
    chosen=[dict(hypothesis_id=str(i), parent_index=i, source_indices=[i],
                 cells=[body(i,v)], kind=kind,
                 terms=dict(total=1.,motion=0.,shape=0.,complexity=0.))
            for i,v in enumerate(new)]
    return parents,chosen

class VolumeReviewTests(unittest.TestCase):
    def test_both_large_and_small_and_no_mutation(self):
        parents,chosen=fixtures([10]*10,[.1]+[10]*8+[1000])
        original=deepcopy((parents,chosen));flags=volume_flags(parents,chosen)
        self.assertEqual((parents,chosen),original)
        self.assertEqual([f['hypothesis_id'] for f in flags],['0','9'])
        self.assertIn('same_frame_lower_volume',flags[0]['triggers'])
        self.assertIn('same_frame_upper_volume',flags[1]['triggers'])
    def test_temporal_growth_and_shrink_inside_broad_same_frame_distribution(self):
        new=np.geomspace(5,160,10)
        ratios=np.array([.1,.9,.95,.98,1.,1.02,1.05,1.1,1.15,8.])
        parents,chosen=fixtures(new/ratios,new)
        flags=volume_flags(parents,chosen)
        self.assertEqual([f['hypothesis_id'] for f in flags],['0','9'])
        self.assertEqual(flags[0]['triggers'],['continuation_shrink_outlier'])
        self.assertEqual(flags[1]['triggers'],['continuation_growth_outlier'])
    def test_scale_and_permutation_invariance(self):
        parents,chosen=fixtures([10]*10,[.1]+[10]*8+[1000])
        a=volume_flags(parents,chosen)
        for cell in parents+[c for o in chosen for c in o['cells']]:
            cell['shape_matrix']=(np.asarray(cell['shape_matrix'])*17**2).tolist()
        b=volume_flags(parents,list(reversed(chosen)))
        self.assertEqual({f['hypothesis_id']:f['triggers'] for f in a},
                         {f['hypothesis_id']:f['triggers'] for f in b})
    def test_division_uses_group_metric_no_false_temporal_halving_alarm(self):
        parents,chosen=fixtures([10]*8,[10]*8)
        chosen[0]['kind']='division'
        chosen[0]['cells']=[body(0,.1),body(20,9.9)]
        flags=volume_flags(parents,chosen)
        flag=next(f for f in flags if f['hypothesis_id']=='0')
        self.assertFalse(flag['temporal_eligible'])
        self.assertAlmostEqual(flag['output_group_ratio_to_previous'],1.)
        self.assertFalse(any('shrink' in t for t in flag['triggers']))
    def test_birth_has_no_growth_and_unobserved_not_peer(self):
        parents,chosen=fixtures([10]*8,[.1]+[10]*7)
        chosen[0]['parent_index']=None;chosen[0]['kind']='birth'
        chosen[1]['kind']='unobserved_continuation';chosen[1]['source_indices']=[]
        flag=volume_flags(parents,chosen)[0]
        self.assertIsNone(flag['ratio_to_previous']);self.assertFalse(flag['temporal_eligible'])
        self.assertEqual(flag['temporal_reference']['count'],6)
    def test_sparse_and_degenerate_temporal_spread_are_explicit(self):
        parents,chosen=fixtures([10]*3,[10,10,1000])
        self.assertEqual(volume_flags(parents,chosen),[])
        parents,chosen=fixtures([10]*8,[10]*7+[1000])
        flag=volume_flags(parents,chosen)[0]
        self.assertEqual(flag['temporal_reference']['status'],'degenerate_peer_spread')
        self.assertNotIn('continuation_growth_outlier',flag['triggers'])
    def test_uniform_growth_not_relative_outlier(self):
        parents,chosen=fixtures([10]*8,[20]*8)
        self.assertEqual(volume_flags(parents,chosen),[])
    def test_small_body_rechecked_but_not_deleted_or_relabeled(self):
        parents,chosen=fixtures([10]*8,[.1]+[10]*7)
        candidates=[o['cells'][0] for o in chosen]
        alternative=deepcopy(chosen[0]);alternative['hypothesis_id']='split'
        alternative['kind']='division';alternative['cells']=[body(0,.01),body(30,.01)]
        calls=[]
        def compare(*args,**kwargs):
            calls.append((deepcopy(args[1]), deepcopy(kwargs)));return dict(status='needs_review')
        selected,report=review_assignment(np.zeros((25,25,250)),parents,candidates,
            chosen+[alternative],chosen,{},dict(birth_cost=1.2,disappearance_cost=1.05,
            roi_extent_multiplier=2.,extra_body_penalty=.03),[1,1,1],compare)
        self.assertEqual(selected,chosen)
        # Legacy size diagnostics and the newer missed-division review have
        # different scoring contracts even if this fixture has zero priors.
        self.assertEqual(len(calls),2)
        self.assertEqual(set(calls[0][0]), {'selected','bodies_2'})
        self.assertIn('motion_priors', calls[0][1])
        self.assertNotIn('required_dominance', calls[0][1])
        self.assertEqual(set(calls[1][0]), {'selected','division'})
        self.assertEqual(calls[1][1]['required_dominance'], ('division','selected'))
        self.assertNotIn('motion_priors', calls[1][1])
        self.assertEqual(calls[0][0]['bodies_2'], calls[1][0]['division'])
        for phase in ('initial','final'):
            audit=report['scene_review']['volume_sanity_review'][phase]
            self.assertEqual(audit['status'], 'not_enabled')
            self.assertEqual(audit['comparison_count'], 0)
            self.assertEqual(audit['cached_comparison_count'], 0)
        self.assertIn('image_evidence',report['scene_review']['volume_flags'][0])
        # Isolate the original diagnostic: neither terminal volume audit nor
        # another stage repeats it. The independent division pass is call 2.
        calls.clear()
        with patch('hayes_tracking.scene_division.review_divisions',
                   side_effect=lambda *a,**k:(a[4],dict(reviews=[],changed=False))):
            unchanged,isolated=review_assignment(np.zeros((25,25,250)),parents,candidates,
                chosen+[alternative],chosen,{},dict(birth_cost=1.2,disappearance_cost=1.05,
                roi_extent_multiplier=2.,extra_body_penalty=.03),[1,1,1],compare)
        self.assertEqual(unchanged,chosen)
        self.assertEqual(len(calls),1)
        self.assertEqual(set(calls[0][0]), {'selected','bodies_2'})
