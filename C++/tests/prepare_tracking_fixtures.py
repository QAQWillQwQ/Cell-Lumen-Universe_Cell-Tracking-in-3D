"""Freeze original candidate construction, pulling, assignment and trace output."""
import argparse
import copy
import hashlib
import itertools
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(); p.add_argument('--scripts', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=False); sys.path.insert(0, str(a.scripts))
    import hayes_hierarchy_runtime as rt
    from hayes_tracking.scene_tracking import track_frame, nearest_candidates, proposal_coverage
    from hayes_tracking.ellipsoid_contact import ellipsoid_contact
    from hayes_tracking.hierarchy import union_groups
    from hayes_tracking.assignment import solve_assignment
    rows = []
    def emit(name, request, call):
        directory = a.output/f'{len(rows):03d}_{name}'; directory.mkdir()
        if '_image' in request:
            image = request.pop('_image'); image.astype('<f8').tofile(directory/'image.f64')
            request['image'] = dict(shape_zyx=list(image.shape), raw_f64='image.f64')
        source = directory/'request.json'; source.write_text(json.dumps(request, ensure_ascii=False, allow_nan=False, indent=2)+'\n')
        try: result = call()
        except Exception as e: result = dict(status='error', python_exception=type(e).__name__, reason=str(e))
        expected = directory/'expected.json'; expected.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)+'\n')
        rows.append(dict(name=directory.name, operation=request['operation'], request=str(source), request_sha256=sha(source), expected=str(expected), expected_sha256=sha(expected)))
    def value(result): return dict(status='evaluated', value=result)
    for distances in [[], [3., 1., 1.], [0., -0., 2.]]:
        emit('nearest', dict(operation='nearest', distances=distances), lambda d=distances: value(nearest_candidates(d)))
    for policy in ['all_sources', 'physical_support', 'invalid']:
        settings = dict(nearest_supplement_pair_scope=policy)
        emit('coverage_'+policy, dict(operation='coverage', settings=settings), lambda s=settings: value(proposal_coverage(s)))
    def cell(name, center, shape=4., **metadata):
        tensor = np.eye(3)*shape if np.ndim(shape) == 0 else np.asarray(shape)
        return rt.geometry(name, center, tensor, **metadata)
    rng = np.random.default_rng(20261120)
    contacts = [(cell('a', [0, 0, 0]), cell('b', [d, 0, 0])) for d in [0., 1., 4., 4.-1e-9, 4.+1e-9, 8.]]
    for i in range(18):
        qa, _ = np.linalg.qr(rng.normal(size=(3, 3))); qb, _ = np.linalg.qr(rng.normal(size=(3, 3)))
        left = cell('a', rng.normal(size=3), qa@np.diag(np.exp(rng.uniform(-1, 2, 3)))@qa.T)
        right = cell('b', rng.normal(size=3)*3, qb@np.diag(np.exp(rng.uniform(-1, 2, 3)))@qb.T)
        contacts.append((left, right))
    for left, right in contacts:
        emit('contact', dict(operation='contact', left=left, right=right), lambda l=left,r=right: value(ellipsoid_contact(l, r)))
    for edges in [[(1, 2, 10.), (2, 3, 8.), (3, 4, 2.)], [(1, 2, 10.), (2, 3, 10.), (3, 4, 10.)], [(1, 2, 3.), (3, 4, 2.)]]:
        for permutation in [edges, list(reversed(edges))]:
            graph = dict(regions=[dict(id=i) for i in range(1, 5)], edges=[dict(left=l, right=r, saddle=s) for l,r,s in permutation]); groups={i:[i-1] for i in range(1,5)}
            emit('hierarchy', dict(operation='union_groups', graph=graph, groups=groups), lambda g=graph,s=groups: value(union_groups(g,s)))
    settings = dict(roi_extent_multiplier=1.5, screen_voxels=4096, minimum_axis=.5,
        extra_body_penalty=.03, motion_weight=.01, volume_weight=.01, step_fractions=[],
        search_radius_multiplier=2.5, birth_cost=.6, disappearance_cost=1.05, unobserved_penalty=.5)
    shape = (13,17,29); z,y,x=np.indices(shape)
    def image_at(centers):
        image=np.full(shape, 10.)
        for c in centers: image += 80*np.exp(-((x-c[0])**2+(y-c[1])**2+(z-c[2])**2)/6)
        return image
    cases=[('empty', [], [], []), ('births', [], [cell('d0',[8,8,6]),cell('d1',[20,8,6])], [[8,8,6],[20,8,6]]),
           ('continuation',[cell('p',[8,8,6],parent_id='grand',custom={'boolean':'false','number':'0012'})],[cell('d',[8.2,8,6],native_name='α')],[[8.2,8,6]]),
           ('fast_parent',[cell('p0',[5,8,6]),cell('p1',[20,8,6])],[cell('d',[21,8,6])],[[21,8,6]]),
           ('division',[cell('p',[14,8,6],9.)],[cell('d0',[11,8,6],2.),cell('d1',[17,8,6],2.)],[[11,8,6],[17,8,6]]),
           ('dropout',[cell('p',[8,8,6])],[],[[8,8,6]]),
           ('physical',[cell('p',[7,8,6])],[cell('d0',[8,8,6]),cell('d1',[24,8,6])],[[8,8,6],[24,8,6]]),
           ('exact_tie',[cell('p',[14,8,6])],[cell('d0',[14,8,6]),cell('d1',[14,8,6])],[[14,8,6]]),
           ('perturbed',[cell('p',[8,8,6])],[cell('d',[8.7,8,6])],[[9,8,6]]),
           ('three_region_hierarchy',[cell('p',[14,8,6],25.)],[cell('d0',[7,8,6],2.),cell('d1',[14,8,6],2.),cell('d2',[22,8,6],2.)],[[7,8,6],[14,8,6],[22,8,6]]),
           ('anisotropic',[cell('p',[8,8,6],[[5.,1.,0.],[1.,3.,0.],[0.,0.,1.]])],[cell('d',[8.5,8,6],[[5.,1.,0.],[1.,3.,0.],[0.,0.,1.]])],[[8.5,8,6]])]
    for name,parents,candidates,centers in cases:
        configured=copy.deepcopy(settings)
        if name=='physical':configured['nearest_supplement_pair_scope']='physical_support'
        if name=='perturbed':configured['step_fractions']=[.08]
        spacing=[1.,1.3,2.] if name=='anisotropic' else [1.,1.,1.]
        volume=image_at(centers); request=dict(operation='track', previous=parents, candidates=candidates, frame=2, spacing=spacing, next_id=7, settings=configured, _image=volume)
        def compute(volume=volume, parents=parents, candidates=candidates, configured=configured, spacing=spacing):
            events=[];progress=[];captured=[]
            def solver(p,c,h,b,d):
                captured.extend(copy.deepcopy(h));return solve_assignment(p,c,h,b,d,seconds=120.)
            def report(stage,frame,current,total,message):
                progress.append(dict(type='progress',stage=stage,frame=frame,current=current,total=total,message=message))
            trace=SimpleNamespace(emit=lambda **e:events.append(copy.deepcopy(e)))
            before=copy.deepcopy((parents,candidates,configured))
            with patch.object(rt,'solve_assignment',side_effect=solver), patch.object(rt,'progress',side_effect=report):
                cells,edges,serial,decision=track_frame(rt,volume,parents,candidates,2,trace,configured,np.asarray(spacing),7)
            assert before==(parents,candidates,configured)
            return dict(status='evaluated',cells=cells,edges=edges,next_id=serial,decision=decision,hypotheses=captured,trace=events,progress=progress)
        emit('track_'+name,request,compute)
    sources=[a.scripts/n for n in ['hayes_tracking/scene_tracking.py','hayes_tracking/hierarchy.py','hayes_tracking/proposals.py','hayes_tracking/regions.py','hayes_tracking/ellipsoid_contact.py','hayes_tracking/assignment.py','hayes_hierarchy_runtime.py']]
    receipt=dict(status='reference_ready',fixtures=rows,sources=[dict(path=str(p),sha256=sha(p)) for p in sources],scope='Actual original candidate construction, native-style hierarchy, original pull and current exact global assignment. No mock regions, mock scoring or GT answer selection.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');print(json.dumps(dict(fixtures=len(rows),track_frames=len(cases))))


if __name__=='__main__':main()
