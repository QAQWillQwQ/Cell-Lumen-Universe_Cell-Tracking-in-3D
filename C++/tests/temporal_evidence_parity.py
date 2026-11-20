"""Compare every temporal appearance/motion primitive with the active Python source."""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.ndimage import map_coordinates
import yaml


def convert(value):
    if isinstance(value,np.ndarray):return value.tolist()
    if isinstance(value,np.generic):return value.item()
    if isinstance(value,dict):return {k:convert(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [convert(x) for x in value]
    return value


def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--python-source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    spec=importlib.util.spec_from_file_location('temporal_reference',a.python_source);te=importlib.util.module_from_spec(spec);spec.loader.exec_module(te)
    rng=np.random.default_rng(112026);cases=[]
    def add(name,request,expected):cases.append((name,convert(request),convert(expected)))
    def image(raw,name):
        path=a.output/(name+'.f64');np.asarray(raw,dtype='<f8').tofile(path);return dict(raw_f64=str(path.resolve()),shape_zyx=list(raw.shape))
    def cell(name,center=(4.,4.,4.),tensor=None):return dict(cell_id=name,center_xyz=list(center),shape_matrix=(np.eye(3)*2 if tensor is None else tensor).tolist())
    z,y,x=np.mgrid[:9,:10,:11];volumes=[x+2*y+3*z,rng.normal(size=(9,10,11)),np.ones((9,10,11))*2]
    for v,raw in enumerate(volumes):
        raw=raw.astype(float);im=image(raw,f'image_{v}')
        coords=rng.uniform(-2,12,size=(30,3));coords=np.vstack([coords,[0,0,0],[10,9,8],[-.5,2,3],[10.5,9.2,7]])
        add(f'sample_{v}',dict(operation='sample',image=im,xyz=coords),map_coordinates(raw,coords[:,::-1].T,order=1,mode='nearest',prefilter=False))
        edges=np.array([[np.nextafter(0.,1.),2.,3.],[np.nextafter(1.,0.),2.3,3.1],[np.nextafter(1.,2.),2.3,3.1],[2.**-54,2.3,3.1],[1.-2.**-53,2.3,3.1],[1.+2.**-52,2.3,3.1]])
        add(f'sample_coefficients_{v}',dict(operation='sample',image=im,xyz=edges),map_coordinates(raw,edges[:,::-1].T,order=1,mode='nearest',prefilter=False))
        boundary=np.array([[-2.15e-11,1.3,1.7],[10.+2.15e-11,1.3,1.7],[1.4,-2.15e-11,2.7],[1.4,9.+2.15e-11,2.7],[1.4,1.3,-2.15e-11],[1.4,1.3,8.+2.15e-11],[-.2,1.3,1.7],[10.2,1.3,1.7]])
        add(f'sample_nearest_edges_{v}',dict(operation='sample',image=im,xyz=boundary),map_coordinates(raw,boundary[:,::-1].T,order=1,mode='nearest',prefilter=False))
        for i in range(4):
            rotation,_=np.linalg.qr(rng.normal(size=(3,3)));tensor=(rotation*np.array([1.,2.,4.]))@rotation.T
            c=cell('object',center=[1.,3.,7.] if i==0 else [5.,4.,3.],tensor=tensor);peers=[] if i<2 else [cell('peer',[4.,5.,3.],np.diag([3.,2.,1.]))]
            spacing=[1.,1.,1.] if i%2==0 else [.7,1.1,2.3];grid=5 if i<3 else 7
            values,weights=te.texture_descriptor(raw,c,peers,spacing,grid=grid,radius=1.5)
            add(f'descriptor_{v}_{i}',dict(operation='descriptor',image=im,cell=c,neighbors=peers,spacing=spacing,grid=grid,radius=1.5),dict(intensity=values,weights=weights))
    for n in [1,7,128,129,1000]:
        x=rng.random(n);w=rng.uniform(.1,1.,n)
        for mode,y in [('scaled',3*x+7),('reversed',5-x),('flat',np.ones(n)),('random',rng.random(n))]:
            targetw=rng.uniform(.1,1.,n)
            add(f'affinity_{n}_{mode}',dict(operation='affinity',source=dict(intensity=x,weights=w),target=dict(intensity=y,weights=targetw)),te.texture_affinity((x,w),(y,targetw)))
    for corr,gain in [(0,0),(.7,.8),(1.,2.),(1.0000001,0.),(.9999999999999999,1e9)]:
        affinity=dict(positive_correlation=corr,gain=gain);add(f'features_{corr}_{gain}',dict(operation='features',affinity=affinity),te.appearance_features(affinity))
    for dim in [1,2,3,9]:
        for n in [0,1,7,129]:
            samples=rng.normal(size=(n,dim));mean=rng.normal(size=dim);variance=rng.uniform(.1,3,size=dim);model=te.feature_posterior(samples,mean,variance)
            add(f'posterior_{dim}_{n}',dict(operation='feature_posterior',samples=samples,prior_mean=mean,prior_variance=variance),model)
            value=rng.normal(size=dim);add(f'density_{dim}_{n}',dict(operation='feature_density',value=value,model=model),te.feature_log_density(value,model))
    for df in [3.,4.,21.,101.,1001.,10001.]:
        model=dict(df=df,scale2=[.2,3.],location=[1.,-2.]);value=np.array([2.,5.]);add(f'large_df_density_{df}',dict(operation='feature_density',value=value,model=model),te.feature_log_density(value,model))
    for n in [0,1,6,31]:
        frames=[];edges=[];affinities={};center=np.zeros(3)
        for f in range(1,n+2):
            c=cell('cell_0',center,np.diag([9.,4.,1.]));frames.append(dict(frame=f,cells=[c]));center=center+rng.normal(size=3)
            if f>1:edges.append(dict(from_frame=f-1,to_frame=f,from_cell_id='cell_0',to_cell_id='cell_0',kind='continuation' if f%3 else 'division'))
            affinities[f]=dict(parents=['cell_0'],children=['cell_0'],values=[[dict(positive_correlation=float(rng.uniform(.1,.9)),gain=float(rng.uniform(.1,2.)))]]);
        S=np.diag([.7,1.3,2.1]);model=te.motion_posterior(frames,edges,S)
        add(f'motion_posterior_{n}',dict(operation='motion_posterior',frames=frames,edges=edges,spacing_matrix=S),model)
        for scale in [1.,1e6]:
            delta=rng.normal(size=3)*scale;add(f'motion_cost_{n}_{scale}',dict(operation='motion_cost',delta=delta,model=model),te.motion_cost(delta,model))
        current=dict(values=[[dict(positive_correlation=.5,gain=1.)]])
        appearance=te.calibrate_appearance(frames,edges,affinities,current)
        add(f'calibrate_{n}',dict(operation='calibrate',frames=frames,edges=edges,affinities=affinities,current=current),appearance)
        affinity=dict(positive_correlation=.7,gain=1.2);add(f'appearance_cost_{n}',dict(operation='appearance_cost',affinity=affinity,model=appearance),te.appearance_cost(affinity,appearance))
    for c in [dict(cell_id='123'),dict(cell_id='a',geometry_source_id='001'),dict(cell_id='a',geometry_source_id=None)]:add('geometry_id_'+str(len(cases)),dict(operation='geometry_id',cell=c),te.geometry_id(c))
    records=[];failures=[];maxerror=0
    for name,request,expected in cases:
        directory=a.output/name;directory.mkdir();path=directory/'request.yaml';path.write_text(yaml.safe_dump(request,allow_unicode=True));(directory/'expected.json').write_text(json.dumps(expected,allow_nan=False,indent=2)+'\n')
        result=subprocess.run([str(a.binary.resolve()),str(path)],capture_output=True,text=True,timeout=30);(directory/'native.json').write_text(result.stdout);(directory/'stderr').write_text(result.stderr);differences=[];local=[0.]
        if result.returncode:differences.append(('exit',result.returncode,result.stderr))
        else:
            native=json.loads(result.stdout)
            def compare(x,y,path):
                if isinstance(x,dict):
                    if not isinstance(y,dict) or set(x)!=set(y):differences.append((path+'.keys',list(x),list(y) if isinstance(y,dict) else y));return
                    for k in x:compare(x[k],y[k],path+'.'+str(k))
                elif isinstance(x,list):
                    if not isinstance(y,list) or len(x)!=len(y):differences.append((path+'.length',len(x),len(y) if isinstance(y,list) else y));return
                    for i,(a,b) in enumerate(zip(x,y)):compare(a,b,path+f'[{i}]')
                elif isinstance(x,float):
                    if not isinstance(y,(int,float)):differences.append((path,x,y));return
                    err=abs(x-y);local[0]=max(local[0],err)
                    if not np.isclose(x,y,rtol=2e-12,atol=1e-12):differences.append((path,x,y,err))
                elif type(x)!=type(y) or x!=y:differences.append((path,x,y))
            compare(expected,native,'output')
        maxerror=max(maxerror,local[0]);records.append(dict(name=name,passed=not differences,differences=differences[:12],max_abs_error=local[0]));
        if differences:failures.append(name)
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    receipt=dict(status='failed' if failures else 'passed',total=len(records),passed=len(records)-len(failures),failures=failures,cases=records,max_abs_error=maxerror,rtol=2e-12,atol=1e-12,binary=str(a.binary.resolve()),binary_sha256=digest(a.binary),python_source=str(a.python_source.resolve()),python_source_sha256=digest(a.python_source),test_sha256=digest(Path(__file__)))
    (a.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:receipt[k] for k in ['status','passed','total','max_abs_error','failures']}));return bool(failures)


if __name__=='__main__':raise SystemExit(main())
