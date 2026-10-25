"""Hierarchy invariants and 3D image symmetries; no GT or external disk needed."""
from pathlib import Path
import itertools
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hayes_tracking.hierarchy import union_groups
from hayes_tracking.regions import regions

def graph(n,edges):
    return dict(regions=[dict(id=i) for i in range(1,n+1)],
                edges=[dict(left=a,right=b,saddle=s) for a,b,s in edges])

class HierarchyTests(unittest.TestCase):
    def test_all_larger_levels(self):
        g=graph(4,[(1,2,10.),(2,3,8.),(3,4,2.)])
        result=union_groups(g,{i:[i-1] for i in range(1,5)})
        self.assertEqual([n['sources'] for n in result],[[0,1,2],[0,1,2,3]])

    def test_equal_saddles_ignore_edge_order(self):
        g=graph(4,[(1,2,10.),(2,3,10.),(3,4,10.)])
        results=[union_groups(dict(g,edges=list(edges)),{i:[i-1] for i in range(1,5)})
                 for edges in itertools.permutations(g['edges'])]
        self.assertTrue(all(r==results[0] for r in results))
        self.assertEqual(len(results[0]),1)

    def test_single_basin_not_duplicated(self):
        self.assertEqual(union_groups(graph(3,[(1,2,10.),(2,3,8.)]),{1:[0,1,2]}),[])

    def test_existing_pairs_not_duplicated(self):
        self.assertEqual(union_groups(graph(2,[(1,2,1.)]),{1:[0],2:[1]}),[])

    def test_no_join_between_disconnected_regions(self):
        r=union_groups(graph(5,[(1,2,5.),(2,3,4.),(4,5,8.)]),
                       {i:[i-1] for i in range(1,6)})
        self.assertEqual([n['sources'] for n in r],[[0,1,2]])

    def test_candidate_ownership_is_unique_without_count_cap(self):
        r=union_groups(graph(5,[(1,2,4.),(2,3,3.),(3,4,2.),(4,5,1.)]),
                       {1:[0],2:[0,1],3:[2],4:[3],5:[4]})
        self.assertTrue(all(len(n['sources'])==len(set(n['sources'])) for n in r))
        self.assertEqual(r[-1]['sources'],[0,1,2,3,4])

    @staticmethod
    def synthetic_image():
        zz,yy,xx=np.mgrid[:24,:48,:52]
        centers=np.array([[12,24,12],[20,24,12],[28,24,12],[42,12,12]])
        raw=np.full(xx.shape,10.)
        for i,(x,y,z) in enumerate(centers):
            raw+=(60+7*i)*np.exp(-.5*(((xx-x)/3.2)**2+((yy-y)/4.)**2+((zz-z)/2.5)**2))
        raw+=np.random.default_rng(20261024).normal(0,.15,raw.shape)
        return raw,centers,np.array([1.,1.,2.])

    @staticmethod
    def image_groups(raw,points,spacing):
        g,labels=regions(raw,1.3,spacing)
        groups={}
        for i,pt in enumerate(points):
            groups.setdefault(int(labels[tuple(pt[::-1])]),[]).append(i)
        return sorted(tuple(n['sources']) for n in union_groups(g,groups))

    def test_positive_gain_and_background_offset(self):
        raw,points,spacing=self.synthetic_image()
        self.assertEqual(self.image_groups(raw,points,spacing),
                         self.image_groups(raw*4+500,points,spacing))

    def test_image_coordinate_permutation(self):
        raw,points,spacing=self.synthetic_image()
        self.assertEqual(self.image_groups(raw,points,spacing),
                         self.image_groups(raw.transpose(0,2,1),points[:,[1,0,2]],spacing[[1,0,2]]))

if __name__=='__main__':
    unittest.main()
