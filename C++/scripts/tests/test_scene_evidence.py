"""Numerical scene-review controls, not biological calibration or GT tests."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import numpy as np

from hayes_tracking import scene_evidence as evidence


def body(name, center, radii):
    return dict(cell_id=name, center_xyz=center,
                shape_matrix=np.diag(np.square(radii)).tolist())


class SceneEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Each image is below 2 MiB; shared scene ROIs are smaller still.
        z, y, x = np.indices((33, 80, 96))
        xyz = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
        cls.a = body('a', [29., 40., 16.], [10., 10., 4.])
        cls.b = body('b', [65., 40., 16.], [10., 10., 4.])
        cls.union = body('union', [47., 40., 16.], [28., 11., 4.5])
        cls.one = body('one', [47., 40., 16.], [14., 10., 4.])
        cls.inner = [body('inner_a', [40., 40., 16.], [9., 10., 4.]),
                     body('inner_b', [54., 40., 16.], [9., 10., 4.])]

        def peak(cell):
            d = xyz-cell['center_xyz']
            r = np.einsum('ij,ij->i', d, np.linalg.solve(cell['shape_matrix'], d.T).T)
            return (np.exp(-2*r)*(r <= 4)).reshape(z.shape)

        noise = np.random.default_rng(1112).normal(0, 1., z.shape)
        background = 20+.02*x+.03*y
        cls.background = background+noise
        cls.two_image = background+120*peak(cls.a)+100*peak(cls.b)+noise
        cls.one_image = background+120*peak(cls.one)+noise
        cls.plans = {'one': [cls.union], 'two': [cls.a, cls.b]}
        cls.spacing = [1., 1., 2.]

    def test_separated_bodies_have_joint_support(self):
        result = evidence.compare_scenes(self.two_image, self.plans, [], self.spacing,
                                         selected_name='one')
        self.assertEqual(result['status'], 'selected')
        self.assertEqual(result['selected_name'], 'two')
        self.assertTrue(result['changed'])
        self.assertEqual(len(result['model_reports']), 6)
        self.assertIn('not a probability', result['heuristic'])

    def test_single_body_is_not_split_by_internal_candidates(self):
        result = evidence.compare_scenes(self.one_image, {'one': [self.one], 'two': self.inner},
                                         [], self.spacing, selected_name='one')
        self.assertEqual(result['status'], 'selected')
        self.assertEqual(result['selected_name'], 'one')
        self.assertFalse(result['changed'])

    def test_background_does_not_force_a_second_body(self):
        result = evidence.compare_scenes(self.background, self.plans, [], self.spacing,
                                         selected_name='one')
        self.assertEqual(result['status'], 'needs_review')
        self.assertEqual(result['selected_name'], 'one')
        self.assertFalse(result['changed'])

    def test_intensity_units_and_order_do_not_change_scores(self):
        before = deepcopy(self.plans)
        original = evidence.score_scenes(self.two_image, self.plans, [], self.spacing)
        reversed_plans = {'two': list(reversed(self.plans['two'])), 'one': self.plans['one']}
        changed = evidence.score_scenes(3.5*self.two_image-27., reversed_plans, [], self.spacing)
        self.assertEqual(original['status'], 'scored')
        self.assertEqual(changed['status'], 'scored')
        self.assertEqual(self.plans, before)
        for name in self.plans:
            self.assertAlmostEqual(original['plans'][name]['cv_normalized_mse'],
                                   changed['plans'][name]['cv_normalized_mse'], places=12)
            self.assertAlmostEqual(original['plans'][name]['selected_geometry_bic'],
                                   changed['plans'][name]['selected_geometry_bic'], places=8)

    def test_extreme_spacing_units_do_not_overflow_blocks(self):
        reference = evidence.score_scenes(self.two_image, self.plans, [], self.spacing)
        scaled = evidence.score_scenes(self.two_image, self.plans, [], [5e307, 5e307, 1e308])
        self.assertEqual(scaled['status'], 'scored')
        self.assertEqual(reference['blocks'], scaled['blocks'])
        self.assertIsNone(scaled['block_side_physical'])
        for name in self.plans:
            self.assertAlmostEqual(reference['plans'][name]['cv_normalized_mse'],
                                   scaled['plans'][name]['cv_normalized_mse'], places=12)
        json.dumps(scaled, allow_nan=False)

    def test_same_geometry_needs_identity_evidence_and_ignores_signed_zero(self):
        alias = deepcopy(self.one)
        alias['cell_id'] = 'other_identity'
        alias['shape_matrix'][0][1] = -0.
        plans = {'left': [self.one], 'right': [alias]}
        self.assertEqual(evidence.geometry_key(plans['left']), evidence.geometry_key(plans['right']))
        result = evidence.compare_scenes(self.one_image, plans, [], self.spacing, selected_name='right')
        self.assertEqual(result['status'], 'needs_review')
        self.assertEqual(len(result['geometry_groups']), 1)
        prior = evidence.compare_scenes(self.one_image, plans, [], self.spacing, selected_name='right',
                                       motion_priors={'left': .1, 'right': .2})
        self.assertEqual(prior['status'], 'selected')
        self.assertEqual(prior['selected_name'], 'left')

    def test_budget_rejects_before_roi_allocation_without_changing_selection(self):
        class NoGrid:
            def __getitem__(self, key):
                raise AssertionError('ROI grid allocated despite insufficient budget')

        with patch.object(evidence.np, 'mgrid', NoGrid()):
            result = evidence.compare_scenes(self.two_image, self.plans, [], self.spacing,
                                             selected_name='one', memory_budget_bytes=1)
        self.assertEqual(result['status'], 'resource_limit')
        self.assertEqual(result['selected_name'], 'one')
        self.assertFalse(result['changed'])
        self.assertEqual(result['memory_budget_bytes'], 1)
        self.assertGreater(result['estimated_peak_bytes'], 1)
        self.assertGreater(result['model_reports'][0]['voxels'], 0)

    def test_default_budget_records_estimate_and_can_be_reconfigured(self):
        result = evidence.score_scenes(self.two_image, self.plans, [], self.spacing)
        self.assertEqual(result['status'], 'scored')
        self.assertEqual(result['memory_budget_bytes'], evidence.DEFAULT_MEMORY_BUDGET_BYTES)
        required = result['estimated_peak_bytes']
        rejected = evidence.score_scenes(self.two_image, self.plans, [], self.spacing,
                                         memory_budget_bytes=required-1)
        self.assertEqual(rejected['status'], 'resource_limit')
        accepted = evidence.score_scenes(self.two_image, self.plans, [], self.spacing,
                                         memory_budget_bytes=required)
        self.assertEqual(accepted['status'], 'scored')

    def test_invalid_inputs_and_unscorable_regions_have_explicit_status(self):
        cases = [
            ('empty', np.zeros((0, 1, 1)), self.plans, self.spacing, 'invalid_input'),
            ('flat', np.ones((33, 80, 96)), self.plans, self.spacing, 'flat_image'),
            ('spacing', self.two_image, self.plans, [1., 0., 2.], 'invalid_input'),
            ('outside', self.two_image, {'far': [body('far', [1e100]*3, [2.]*3)]},
             self.spacing, 'outside_image'),
            ('few_blocks', np.arange(8.).reshape(2, 2, 2),
             {'tiny': [body('tiny', [1.]*3, [1.]*3)]}, [1.]*3, 'insufficient_blocks'),
            ('variance_range', np.full((33, 80, 96), 1e308), self.plans, self.spacing, 'fit_failed'),
        ]
        for label, image, plans, spacing, expected in cases:
            with self.subTest(label=label):
                result = evidence.score_scenes(image, plans, [], spacing)
                self.assertEqual(result['status'], expected)
                json.dumps(result, allow_nan=False)
        nonfinite = self.two_image.copy()
        nonfinite[16, 40, 47] = np.nan
        self.assertEqual(evidence.score_scenes(nonfinite, self.plans, [], self.spacing)['status'], 'invalid_input')
        for bad_budget in (0, -1, 1.5, np.nan, True):
            with self.subTest(memory_budget=bad_budget):
                result = evidence.score_scenes(self.two_image, self.plans, [], self.spacing,
                                               memory_budget_bytes=bad_budget)
                self.assertEqual(result['status'], 'invalid_input')




def dense_scene_oracle(image, plans, neighbors, spacing, extent, background, template):
    """Small test-only dense oracle for the original all-voxel fit objective."""
    plans={n:sorted(cs,key=evidence._geometry_key) for n,cs in sorted(plans.items())}
    neighbors=sorted(neighbors,key=evidence._geometry_key)
    bodies=[c for cs in plans.values() for c in cs]
    widths=[extent*np.sqrt(np.diag(c['shape_matrix'])) for c in bodies]
    lo=np.floor(np.maximum(0,np.min([np.asarray(c['center_xyz'])-w for c,w in zip(bodies,widths)],axis=0))).astype(int)
    hi=np.minimum(image.shape[::-1],np.ceil(np.max([np.asarray(c['center_xyz'])+w for c,w in zip(bodies,widths)],axis=0))+1).astype(int)
    z,y,x=np.mgrid[lo[2]:hi[2],lo[1]:hi[1],lo[0]:hi[0]]
    xyz=np.column_stack((x.ravel(),y.ravel(),z.ravel()));raw=image[z,y,x].ravel().astype(float)
    target=(raw-raw.mean())/raw.std()
    block=np.floor(xyz*np.asarray(spacing)/max(spacing)/2).astype(np.int64)
    unique,index,count=np.unique(block,axis=0,return_inverse=True,return_counts=True)
    parity=block.sum(axis=1)%2;n=len(count)
    center=(lo+hi-1)/2;radius=np.maximum((hi-lo)/2,1.);x,y,z=((xyz-center)/radius).T
    bg=np.ones((len(raw),1))
    if background in ('affine','quadratic'):bg=np.column_stack((bg,x,y,z))
    if background=='quadratic':bg=np.column_stack((bg,x*x,x*y,x*z,y*y,y*z,z*z))
    nuisance=[];kept=[]
    for c in neighbors:
        columns=evidence._columns(xyz,c,template)
        if columns.any():nuisance.append(columns);kept.append(c['cell_id'])
    null=np.column_stack(nuisance) if nuisance else np.empty((len(raw),0))
    def aggregate(a):
        if a.ndim==1:return np.bincount(index,weights=a)/count
        return np.column_stack([aggregate(col) for col in a.T]) if a.shape[1] else np.empty((n,0))
    bgblock=aggregate(bg);yblock=aggregate(target);result={};errors={}
    for name,cs in plans.items():
        positive=np.column_stack([null]+[evidence._columns(xyz,c,template) for c in cs])
        error=np.empty(len(raw))
        for fold in (0,1):
            test=parity==fold;off,coef=evidence._fit(bg[~test],positive[~test],target[~test])
            error[test]=(target[test]-bg[test]@off-positive[test]@coef)**2
        blockpositive=aggregate(positive);off,coef=evidence._fit(bgblock,blockpositive,yblock)
        residual=yblock-bgblock@off-blockpositive@coef;rss=float(residual@residual)
        perbody=2 if template=='smooth' else 1;k=bg.shape[1]+perbody*(len(kept)+len(cs))+9*len(cs)
        result[name]=dict(cv=float(error.mean()),rss=rss,bic=float(n*np.log(max(rss/n,np.finfo(float).eps))+k*np.log(n)))
        errors[name]=aggregate(error)
    paired={}
    from itertools import combinations
    for left,right in combinations(sorted(plans),2):
        delta=errors[left]-errors[right]
        paired[(left,right)]=(float(delta.mean()),float(delta.std(ddof=1)/np.sqrt(n)))
    return dict(plans=result,paired=paired,blocks=n,voxels=len(raw),neighbors=kept,roi_lo=lo.tolist(),roi_hi=hi.tolist())


class StreamedSceneEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        z,y,x=np.indices((17,30,39));xyz=np.column_stack((x.ravel(),y.ravel(),z.ravel()))
        cls.left=body('left',[12.3,12.7,7.2],[6.,5.,3.])
        cls.right=body('right',[25.1,16.1,8.3],[5.,4.,2.4])
        cls.union=body('union',[18.3,14.7,7.5],[13.,7.,3.5])
        cls.neighbor=body('neighbor',[30.8,23.2,11.4],[3.,3.,2.])
        cls.image=20+.03*x+.02*y+.01*z+np.random.default_rng(2711).normal(0,.3,z.shape)
        for c,a in [(cls.left,70.),(cls.right,90.),(cls.neighbor,50.)]:
            cls.image+=a*evidence._columns(xyz,c,'smooth')[:,1].reshape(z.shape)
        cls.plans={'one':[cls.union],'two':[cls.left,cls.right]}
        cls.spacing=[.7,1.3,3.4]

    def check_dense(self,image,plans,neighbors,spacing,extent,chunk,models=None):
        for background,template in models or evidence.MODELS:
            with self.subTest(background=background,template=template,chunk=chunk):
                expected=dense_scene_oracle(image,plans,neighbors,spacing,extent,background,template)
                actual=evidence._score_scenes_chunked(image,plans,neighbors,spacing,extent=extent,
                    background=background,template=template,chunk_voxels=chunk)
                self.assertEqual(actual['status'],'scored',actual)
                for key in ('blocks','voxels','roi_lo','roi_hi'):self.assertEqual(actual[key],expected[key])
                self.assertEqual(actual['neighbor_ids'],expected['neighbors'])
                for name,p in expected['plans'].items():
                    self.assertAlmostEqual(actual['plans'][name]['cv_normalized_mse'],p['cv'],places=10)
                    self.assertAlmostEqual(actual['plans'][name]['block_rss'],p['rss'],places=9)
                    self.assertAlmostEqual(actual['plans'][name]['selected_geometry_bic'],p['bic'],places=7)
                for pair in actual['comparisons']:
                    mean,se=expected['paired'][(pair['left'],pair['right'])]
                    self.assertAlmostEqual(pair['equal_block_mean_delta'],mean,places=10)
                    self.assertAlmostEqual(pair['equal_block_naive_se'],se,places=10)
                json.dumps(actual,allow_nan=False)

    def test_small_chunks_cross_blocks_with_anisotropic_unaligned_roi(self):
        self.check_dense(self.image,self.plans,[self.neighbor],self.spacing,1.4,257)

    def test_duplicate_geometry_columns_remain_in_each_scene_model(self):
        duplicate=deepcopy(self.left);duplicate['cell_id']='duplicate'
        plans={'single':[self.left],'duplicate':[self.left,duplicate]}
        # A shared nuisance can have the same geometry too; its fitted columns
        # and parameter count must not disappear when the QR basis is pooled.
        self.check_dense(self.image,plans,[duplicate],self.spacing,1.7,113)

    def test_rank_deficient_background_matches_original_dense_objective(self):
        z,y,x=np.indices((1,31,35));image=10+.01*x+.02*y+2*np.exp(-((x-12)**2+(y-15)**2)/20)
        a=body('a',[12.2,15.4,0.],[5.,5.,.7]);b=body('b',[22.3,18.1,0.],[4.,4.,.8])
        self.check_dense(image,{'one':[a],'two':[a,b]},[],[1.,1.,1.],1.7,31,
                         [('quadratic','mask'),('quadratic','smooth')])

    def test_compressed_fit_retains_original_rank_and_norm_cutoffs(self):
        original_rows=1_000_000
        bg=np.array([[1000.,0.],[0.,1e-7],[0.,0.]])
        positive=np.array([[0.],[0.],[np.finfo(float).eps*original_rows/2]])
        off,weights=evidence._fit_compressed(bg,positive,np.array([0.,1.,1.]),original_rows)
        self.assertEqual(off[1],0.)
        self.assertEqual(weights[0],0.)

    def test_resource_guard_precedes_streaming_arrays(self):
        with patch.object(evidence.np,'arange',side_effect=AssertionError('Stream allocated before budget check')):
            result=evidence.score_scenes(self.image,self.plans,[],self.spacing,memory_budget_bytes=1)
        self.assertEqual(result['status'],'resource_limit')
        for chunk in (0,-1,True,1.5):
            result=evidence._score_scenes_chunked(self.image,self.plans,[],self.spacing,chunk_voxels=chunk)
            self.assertEqual(result['status'],'invalid_input')

    def test_concurrent_comparisons_do_not_replace_global_scorer(self):
        from concurrent.futures import ThreadPoolExecutor
        scorer=evidence.score_scenes
        def compare(offset):
            return evidence.compare_scenes(self.image+offset,self.plans,[self.neighbor],self.spacing,
                                           extent=1.4,selected_name='one')
        with ThreadPoolExecutor(max_workers=2) as pool:
            first,second=list(pool.map(compare,[0.,15.]))
        self.assertIs(evidence.score_scenes,scorer)
        self.assertEqual((first['status'],first['selected_name']),(second['status'],second['selected_name']))
        self.assertEqual(len(first['model_reports']),6)
        self.assertEqual(len(second['model_reports']),6)


if __name__ == '__main__':
    unittest.main()
