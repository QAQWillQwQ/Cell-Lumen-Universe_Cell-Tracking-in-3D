"""Differential contract for native temporal division timing; no GT is read."""
import argparse,copy,hashlib,importlib,json,subprocess,sys
from pathlib import Path
import numpy as np
from scipy.optimize import nnls

def clean(x):
    if isinstance(x,np.ndarray):return x.tolist()
    if isinstance(x,np.generic):return x.item()
    if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)):return [clean(v) for v in x]
    return x

def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);sys.path.insert(0,str(a.scripts));tt=importlib.import_module('hayes_tracking.temporal_timing');cases=[];rng=np.random.default_rng(201126)
    def add(name,r,force_error=None):
        op=r['operation'];error=None
        try:
            if force_error:raise ValueError(force_error)
            if op=='window':e=tt.window(np.asarray(r['xyz']),r['cell'])
            elif op=='texture':e=tt.texture(read(r['image']),r['source'],r['destination'],np.asarray(r['xyz']),r['neighbors'],r.get('deform',False))
            elif op=='score':e=tt.score(np.asarray(r['X']),np.asarray(r['y']),np.asarray(r['xyz']),np.asarray(r['spacing']))
            elif op=='nnls':e=nnls(np.asarray(r['X']),np.asarray(r['y']),maxiter=10000)[0]
            elif op=='evidence':e=tt.evidence(r['scores'])
            elif op=='pairs':e=tt.propose_pairs(r['frame'],r['lineage'],r['registrations'])
            elif op=='family':e=tt.compare_family(r['frame'],r['family'],r['frames'],{int(k):read(v) for k,v in r['images'].items()},r['spacing'])
            elif op=='review':e=tt.review_timing_case(r['case'],r['frames'],lambda f:read(r['images'][f]),r['spacing'])
            elif op=='acceptance':e=tt._timing_scene_acceptance(r['case'])
            elif op=='retime':e=dict(zip(['lineage','decisions'],tt.retime(r['lineage'],r['cases'],require_scene_evidence=r.get('require_scene',False))))
            e=clean(e);json.dumps(e,allow_nan=False)
        except Exception as exc:e=None;error=dict(type=type(exc).__name__,message=str(exc))
        cases.append((name,clean(r),e,error))
    def image(raw,name):path=a.output/(name+'.f64');np.asarray(raw,dtype='<f8').tofile(path);return dict(raw_f64=str(path.resolve()),shape_zyx=list(raw.shape))
    def read(im):return np.fromfile(im['raw_f64'],dtype='<f8').reshape(im['shape_zyx'])
    def cell(i,center,T=None):return dict(cell_id=f'cell_{i:05}',center_xyz=list(center),shape_matrix=(np.eye(3) if T is None else T).tolist())
    z,y,x=np.mgrid[:13,:14,:15];xyz=np.column_stack([x.ravel(),y.ravel(),z.ravel()]);raw=rng.normal(size=z.shape)+3*np.exp(-((x-6)**2+(y-6)**2+(z-6)**2)/9);im=image(raw,'raw');c=cell(1,[6.,6.,6.],np.diag([4.,9.,2.]));neighbor=cell(2,[9.,7.,6.],np.diag([4.,3.,5.]));coords=rng.uniform(-2,17,(77,3))
    for i in range(8):
        A=rng.normal(size=(3,3));body=cell(i,rng.uniform(2,10,3),A@A.T+np.eye(3));add(f'window_{i}',dict(operation='window',xyz=coords,cell=body))
        for deform in [False,True]:add(f'texture_{i}_{deform}',dict(operation='texture',image=im,source=c,destination=body,xyz=coords,neighbors=[] if i%2 else [neighbor],deform=deform))
    scores=[]
    for cols in [0,1,2,5,10]:
        for mode in ['random','constant','correlated']:
            X=rng.normal(size=(len(xyz),cols));target=rng.normal(size=len(xyz))
            if mode=='constant':X[:]=1.;target[:]=2.
            elif mode=='correlated':target=X@rng.uniform(0,2,cols)+rng.normal(size=len(xyz))*.1
            add(f'nnls_{cols}_{mode}',dict(operation='nnls',X=X,y=target))
            r=dict(operation='score',X=X,y=target,xyz=xyz,spacing=[.7,1.1,2.3]);add(f'score_{cols}_{mode}',r)
            if cols and mode!='constant':scores.append(tt.score(X,target,xyz,np.array([.7,1.1,2.3])))
    def synthetic_scores(delta):
        def report(nll):return dict(cv_nll=nll,cv_mse=0.,folds=[dict(blocks=[dict(id=[i,0,0],weight=.25,nll=nll) for i in subset]) for subset in ([0,2],[1,3])])
        return dict(pair=report(2.),single_future_0=report(2.+delta),single_future_1=report(3.+delta),mother_translation=report(4.+delta),mother_affine=report(5.+delta))
    penalty=.5*np.log(4)/4
    for i,d in enumerate([-.3,0.,.1,penalty,np.nextafter(penalty,0.),np.nextafter(penalty,np.inf),.5]):add(f'evidence_{i}',dict(operation='evidence',scores=synthetic_scores(d)))
    models=[dict(background=b,template=t,status='scored') for b in ['constant','affine','quadratic'] for t in ['mask','smooth']];review=dict(status='selected',selected_name='pair',model_reports=models)
    for name,rv in [('complete',review),('selected_mother',dict(review,selected_name='selected')),('incomplete',dict(review,model_reports=models[:5])),('ruled_out',dict(review,status='ruled_out')),('fatal',dict(review,status='resource_limit')),('model_fatal',dict(review,model_reports=[dict(models[0],status='fit_failed')]+models[1:]))]:add('acceptance_'+name,dict(operation='acceptance',case=dict(common_scene_evidence=rv)))
    add('acceptance_missing',dict(operation='acceptance',case={}))
    parent=cell(1,[6.,6.,6.],np.diag([16.,4.,4.]));kids=[cell(2,[3.,6.,6.],np.eye(3)*2),cell(3,[9.,6.,6.],np.eye(3)*2)];edge=lambda ff,fc,tf,tc,k:dict(from_frame=ff,from_cell_id=fc,to_frame=tf,to_cell_id=tc,kind=k);lineage=dict(frames=[dict(frame=1,cells=[parent]),dict(frame=2,cells=[parent]),dict(frame=3,cells=kids)],edges=[edge(1,parent['cell_id'],2,parent['cell_id'],'continuation')]+[edge(2,parent['cell_id'],3,c['cell_id'],'division') for c in kids],decisions=[dict(original=True)])
    registrations={mode:[dict(future_id=c['cell_id'],success=True,cell=c,after=dict(normalized_mse=.3-i*.1,gain=1.)) for i,c in enumerate(kids)] for mode in ['local','coarse']};add('pairs_normal',dict(operation='pairs',frame=2,lineage=lineage,registrations=registrations));reg=copy.deepcopy(registrations);reg['local'][0]['success']=False;add('pairs_partial',dict(operation='pairs',frame=2,lineage=lineage,registrations=reg));reg=copy.deepcopy(registrations)
    for rows in reg.values():rows[0]['cell']['center_xyz']=copy.deepcopy(kids[1]['center_xyz'])
    add('pairs_conflict',dict(operation='pairs',frame=2,lineage=lineage,registrations=reg));add('pairs_absent',dict(operation='pairs',frame=2,lineage=lineage,registrations={}))
    case=dict(frame=2,parent=parent['cell_id'],children=[c['cell_id'] for c in kids],cells=[{k:v for k,v in c.items() if k!='cell_id'} for c in kids],scores=synthetic_scores(.5),common_scene_evidence=review)
    for name,cs,require in [('accepted',[case],False),('accepted_review',[case],True),('weak',[dict(case,scores=synthetic_scores(0.))],True),('unsupported',[dict(frame=2,unsupported='No preceding frame')],True),('twice',[case,case],True),('review_rejected',[dict(case,common_scene_evidence=dict(review,selected_name='selected'))],True),('review_missing',[{k:v for k,v in case.items() if k!='common_scene_evidence'}],True),('review_fatal',[dict(case,common_scene_evidence=dict(review,status='resource_limit'))],True)]:add('retime_'+name,dict(operation='retime',lineage=lineage,cases=cs,require_scene=require))
    invalid=copy.deepcopy(lineage);invalid['edges']=invalid['edges'][1:];add('retime_no_continuation',dict(operation='retime',lineage=invalid,cases=[case]))
    frames={f:r['cells'] for f,r in zip([1,2,3],lineage['frames'])};family=dict(parent=parent['cell_id'],children=case['children'],proposal=dict(cells=kids));images={1:im,2:im,3:im}
    add('family_normal',dict(operation='family',frame=2,family=family,frames=frames,images=images,spacing=np.array([.7,1.1,2.3])))
    add('family_no_prior',dict(operation='family',frame=2,family=family,frames={2:frames[2],3:frames[3]},images=images,spacing=np.ones(3)))
    add('family_different_prior',dict(operation='family',frame=2,family=family,frames=dict(frames,**{} )|{1:[neighbor]},images=images,spacing=np.ones(3)))
    add('family_budget',dict(operation='family',frame=2,family=family,frames=frames,images=images,spacing=np.ones(3),memory_budget=1),'Explicit native memory budget rejected before allocation')
    add('review_not_requested',dict(operation='review',case=dict(frame=2,unsupported='No prior'),frames=frames,images=images,spacing=np.ones(3)))
    add('review_weak',dict(operation='review',case=dict(case,scores=synthetic_scores(0.)),frames=frames,images=images,spacing=np.ones(3)))
    add('review_complete',dict(operation='review',case=case,frames=frames,images=images,spacing=np.ones(3)))
    records=[];fail=[];maxerror=0.
    for name,request,expected,error in cases:
        directory=a.output/name;directory.mkdir();(directory/'request.json').write_text(json.dumps(request,allow_nan=False));(directory/'expected.json').write_text(json.dumps(dict(result=expected,error=error),indent=2,allow_nan=False));r=subprocess.run([str(a.binary.resolve()),str(directory/'request.json')],capture_output=True,text=True,timeout=60);(directory/'native.json').write_text(r.stdout);(directory/'stderr').write_text(r.stderr);dif=[];local=[0.]
        if error:
            if r.returncode==0 or r.stdout.strip():dif.append(['failure_status',r.returncode,r.stdout])
        elif r.returncode:dif.append(['exit',r.returncode,r.stderr])
        else:
            actual=json.loads(r.stdout)
            def compare(x,y,path=''):
                if isinstance(x,dict):
                    if not isinstance(y,dict) or set(x)!=set(y):dif.append([path+'.keys',list(x),list(y) if isinstance(y,dict) else y]);return
                    for k in x:compare(x[k],y[k],path+'.'+k)
                elif isinstance(x,list):
                    if not isinstance(y,list) or len(x)!=len(y):dif.append([path+'.length',len(x),len(y) if isinstance(y,list) else y]);return
                    for i,(xx,yy) in enumerate(zip(x,y)):compare(xx,yy,path+f'[{i}]')
                elif isinstance(x,float):
                    if isinstance(y,bool) or not isinstance(y,(float,int)) or not np.isclose(x,y,atol=1e-12,rtol=2e-12):dif.append([path,x,y])
                    if isinstance(y,(float,int)):local[0]=max(local[0],abs(x-y))
                elif type(x)!=type(y) or x!=y:dif.append([path,x,y])
            compare(expected,actual)
        maxerror=max(maxerror,local[0]);record=dict(name=name,status='failed' if dif else 'passed',expected_error=error,differences=dif,max_abs_error=local[0]);records.append(record)
        if dif:fail.append(record)
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();receipt=dict(status='failed' if fail else 'passed',total=len(cases),passed=len(cases)-len(fail),max_abs_error=maxerror,binary_sha256=sha(a.binary),python_sha256=sha(a.scripts/'hayes_tracking/temporal_timing.py'),cases=records);(a.output/'receipt.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n');print(json.dumps({k:receipt[k] for k in ['status','total','passed','max_abs_error']}));print(json.dumps(fail,indent=2));return bool(fail)
if __name__=='__main__':raise SystemExit(main())
