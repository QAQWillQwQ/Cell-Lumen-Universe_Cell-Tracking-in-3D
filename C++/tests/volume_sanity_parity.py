"""Differential numerical tests; never changes the production Python backend.

Run with the verified Python environment, native CLI path, scripts path and an
external evidence directory. Input fixtures and differences stay in that dir.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import warnings

import numpy as np
import yaml

BINARY, SCRIPTS, OUT = map(Path, sys.argv[1:4])
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(SCRIPTS))
from hayes_tracking.volume_sanity_review import collect_volume_triggers

POLICY = dict(volume_sanity_review=dict(schema='volume_sanity_review_v1',
    same_frame_volume_ratio=[.1, 3.5], continuation_volume_ratio=[.25, 2.5],
    calibration_sha256='a'*64))

def body(volume, center=None):
    return dict(center_xyz=[0., 0., 0.] if center is None else center,
                shape_matrix=np.diag([float(volume)**2, 1., 1.]).tolist())

def fixture(volumes, previous=None, kinds=None):
    parents=[] if previous is None else [body(v, [float(i),0.,0.]) for i,v in enumerate(previous)]
    chosen=[]
    for i,v in enumerate(volumes):
        kind=('birth' if previous is None else 'continuation') if kinds is None else kinds[i]
        chosen.append(dict(hypothesis_id=f'h{i}',parent_index=None if previous is None else i,
            kind=kind,source_indices=[] if kind=='unobserved_continuation' else [i],
            cells=[body(v,[float(i),0.,0.])]))
    return dict(parents=parents,chosen=chosen,settings=copy.deepcopy(POLICY),spacing=[1.,1.,4.])

cases=[]
def add(name, request):cases.append((name, request))
add('empty',fixture([]))
f=fixture([1,1,1,100]);f['chosen'][0]['cells'][0]['shape_matrix'][0][0]=True;f['spacing'][0]=True;add('boolean_numpy_coercion',f)
add('disabled_invalid_geometry',dict(parents=[],chosen=[{}],settings={},spacing=[]))
add('one_peer',fixture([5]))
add('two_peer_arithmetic_median',fixture([1,100]))
add('three_peer',fixture([.01,1,20]))
add('equal_peer',fixture([1]*8))
add('two_sided',fixture([.01,1,1,1,1,1,1,100]))
add('even_median',fixture([1,2,3,100]))
add('uniform_growth',fixture([8]*8,[1]*8))
add('mixed_growth',fixture([.01,1,2,3,4,5,6,100],[1]*8))
add('unobserved_growth_excluded',fixture([8]*8,[1]*8,['unobserved_continuation']*8))
add('division_growth_excluded',fixture([8]*8,[1]*8,['division']*8))
division=fixture([1,1,1,1,1,1],[1]*6)
division['chosen'][0].update(kind='division',cells=[body(.01),body(7)],source_indices=[0,6])
add('division_daughter_group',division)
duplicate=copy.deepcopy(division)
duplicate['chosen'][0]['cells']=[body(.01),body(7)]
add('same_center_legacy_union',duplicate)
disappearance=fixture([1,1,1,1],[1]*4)
disappearance['chosen'][0].update(kind='disappearance',cells=[],source_indices=[])
add('disappearance_empty',disappearance)
for key in ('same_frame_volume_ratio','continuation_volume_ratio'):
    for tag,v in [('exact_low',.25),('exact_high',2.5),('near_low',np.nextafter(.25,0)),('near_high',np.nextafter(2.5,np.inf))]:
        f=fixture([float(v),1.,1.,1.],[1.,1.,1.,1.])
        f['settings']['volume_sanity_review'][key]=[.25,2.5]
        add(key+'_'+tag,f)
for value in (True,0.,-1.,float('nan'),float('inf')):
    f=fixture([1]);f['settings']['volume_sanity_review']['same_frame_volume_ratio'][0]=value
    add('invalid_policy_'+str(value),f)
for value in ([],[1,0,4],[1,float('inf'),4]):
    f=fixture([1]);f['spacing']=value;add('invalid_spacing_'+str(value),f)
for tag,m in [('negative',np.diag([-1.,1,1])),('singular',np.diag([0.,1,1])),
              ('asymmetric',np.array([[1.,.2,0],[0,1,0],[0,0,1]])),('nan',np.full((3,3),np.nan))]:
    f=fixture([1]);f['chosen'][0]['cells'][0]['shape_matrix']=m.tolist();add(tag,f)
f=fixture([1]);f['chosen'][0]['cells'][0]['shape_matrix']=[[1,0],[0,1]];add('wrong_shape',f)
f=fixture([1]);f['settings']['volume_sanity_review']['extra']=1;add('unknown_policy_field',f)
f=fixture([1]);f['settings']['volume_sanity_review']['calibration_sha256']='A'*64;add('bad_hash',f)
f=fixture([1,2,3,100]);f['chosen'][0]['cells'][0]['label']='Abnormal Spheroid';add('manual_label_ignored',f)
f=fixture([1,2,3,100]);f['spacing']=[.1625,.1625,.65];add('physical_spacing',f)
f=fixture([1e-150,1e-150,1e-150,1e150]);add('underflow_median',f)
rng=np.random.default_rng(19112026)
for index in range(100):
    n=int(rng.integers(1,16));vol=np.exp(rng.uniform(-5,5,n));prev=np.exp(rng.uniform(-5,5,n))
    f=fixture(vol,prev)
    for i,option in enumerate(f['chosen']):
        for target in (option['cells'][0],f['parents'][i]):
            q,_=np.linalg.qr(rng.normal(size=(3,3)));axes=np.exp(rng.uniform(-2,2,3))
            shape=(q*axes**2)@q.T
            target['shape_matrix']=shape.tolist()
        if i%5==0:option['kind']='unobserved_continuation';option['source_indices']=[]
    f['spacing']=np.exp(rng.uniform(-2,2,3)).tolist();add('random_spd_'+str(index),f)

# Optional real inference requests are fixture inputs, never GT or inference labels.
for fixture_path in map(Path, sys.argv[4:]):
    add('recorded_' + fixture_path.stem, json.loads(fixture_path.read_text()))

numeric_differences = dict(compared=0, max_absolute=0., max_relative=0., max_absolute_location=None, max_relative_location=None)
def compare(a,b,path=''):

    if isinstance(a,dict):
        assert isinstance(b,dict) and set(a)==set(b),(path,'keys',a,b)
        for k in a:compare(a[k],b[k],path+'/'+k)
    elif isinstance(a,(tuple,list)):
        assert isinstance(b,(tuple,list)) and len(a)==len(b),(path,'length',a,b)
        for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+'/'+str(i))
    elif isinstance(a,bool):
        assert isinstance(b,bool) and a == b,(path,'boolean',a,b)
    elif isinstance(a,float):
        if isinstance(b,(int,float)) and np.isfinite([a,b]).all():
            numeric_differences['compared'] += 1
            absolute = abs(a-b)
            relative = absolute / max(abs(a), abs(b), 1e-300)
            for metric,value in [('max_absolute',absolute),('max_relative',relative)]:
                if value > numeric_differences[metric]:
                    numeric_differences[metric] = value
                    numeric_differences[metric+'_location'] = dict(case=name,field=path,python=a,native=b)
        assert isinstance(b,(int,float)) and np.isclose(a,b,rtol=5e-10,atol=5e-12,equal_nan=True),(path,'number',a,b)
    else:assert a==b,(path,'value',a,b)

results=[]
for name,request in cases:
    path=OUT/(name.replace('/','_')+'.yaml');path.write_text(yaml.safe_dump(request,sort_keys=False))
    error=None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            expected=collect_volume_triggers(request['parents'],request['chosen'],request['settings'],request['spacing'])
    except Exception as exc:error=type(exc).__name__+': '+str(exc)
    result=subprocess.run([str(BINARY),str(path)],capture_output=True,text=True)
    try:
        if error:assert result.returncode==1 and not result.stdout,('Expected rejection without partial output',error,result.stdout)
        else:
            assert result.returncode==0,result.stderr
            compare(expected,yaml.safe_load(result.stdout))
        results.append(dict(name=name,status='passed',python_rejected=error is not None))
    except AssertionError as exc:
        results.append(dict(name=name,status='failed',difference=str(exc),python_error=error,native_error=result.stderr))
        (OUT/(name+'_native.yaml')).write_text(result.stdout)
        if error is None:(OUT/(name+'_python.yaml')).write_text(yaml.safe_dump(expected))
record=dict(schema='native_volume_parity_v1',scope='Numerical trigger module only, not image review or complete native algorithm.',
    tolerance=dict(rtol=5e-10,atol=5e-12),numeric_differences=numeric_differences,exact_fields='Trigger membership, audit keys, strings, booleans, indices and geometry keys',
    binary=str(BINARY),binary_sha256=hashlib.sha256(BINARY.read_bytes()).hexdigest(),
    python_source_sha256=hashlib.sha256((SCRIPTS/'hayes_tracking/volume_sanity_review.py').read_bytes()).hexdigest(),
    cases=results,passed=sum(r['status']=='passed' for r in results),failed=sum(r['status']=='failed' for r in results))
(OUT/'parity_receipt.json').write_text(json.dumps(record,indent=2,allow_nan=False)+'\n')
print(json.dumps(dict(passed=record['passed'],failed=record['failed'],failures=[r for r in results if r['status']=='failed']),indent=2))
raise SystemExit(bool(record['failed']))
