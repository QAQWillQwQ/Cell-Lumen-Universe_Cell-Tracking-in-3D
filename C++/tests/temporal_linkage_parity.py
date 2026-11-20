"""Compare temporal link models, complete native MILP decisions and reference events."""
import argparse,copy,hashlib,importlib,json,subprocess,sys
from pathlib import Path
import numpy as np

def clean(x):
    if isinstance(x,np.ndarray):return x.tolist()
    if isinstance(x,np.generic):return x.item()
    if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items() if k not in ('seconds','elapsed_seconds')}
    if isinstance(x,(tuple,list)):return [clean(v) for v in x]
    return x

def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);sys.path.insert(0,str(a.scripts));tl=importlib.import_module('hayes_tracking.temporal_linkage');cases=[];rng=np.random.default_rng(201126)
    def cell(i,c,T=None):return dict(cell_id=f'cell_{i:05}',center_xyz=list(c),shape_matrix=(np.eye(3) if T is None else T).tolist())
    def add(name,r):
        op=r['operation'];error=None
        try:
            if op=='body':e=tl.body_covariance(r['cell'],np.asarray(r['S']))
            elif op=='events':e=tl.event_parameters(r['frames'],r['edges'],np.asarray(r['S']))
            elif op=='gaussian':e=tl.gaussian_cost(np.asarray(r['delta']),np.asarray(r['covariance']))
            elif op=='predictive':e=tl.predictive_separation(np.asarray(r['delta']),np.asarray(r['parent_covariance']),np.asarray(r['quantization']),r['model'])
            elif op=='choose':
                chosen,solver,model=tl.choose(r['parents'],r['children'],r['frames'],r['edges'],np.asarray(r['S']),r['volume'],r['affinities'],r['frame'],r.get('division_model','empirical_gaussian'),r.get('support'),r.get('reference'));e=dict(chosen=chosen,solver=solver,model=model)
            elif op=='reference':e=tl.reference_events_for_frame(r['lineage'],r['frame'],r['parents'],r['children'])
            elif op=='merge_reference':e=tl.reference_after_body_merges(r['geometry'],r['reference'],r['reports'])
            elif op=='sequence':e=tl.link_sequence(r['lineage'],r['manifest'],r['affinities'],division_model=r.get('division_model','empirical_gaussian'),reference_policy=r.get('reference_policy','legacy'),continuation_evidence=r.get('continuation_evidence'))
        except Exception as exc:e=None;error=dict(type=type(exc).__name__,message=str(exc))
        cases.append((name,clean(r),clean(e),error))
    S=np.diag([.7,1.1,2.3])
    for i in range(12):
        A=rng.normal(size=(3,3));T=A@A.T+np.eye(3);c=cell(i,rng.normal(size=3),T);d=rng.normal(size=3)*i
        add(f'body_{i}',dict(operation='body',cell=c,S=S));add(f'gaussian_{i}',dict(operation='gaussian',delta=d,covariance=T))
        add(f'predictive_{i}',dict(operation='predictive',delta=d,parent_covariance=T,quantization=S@S/12,model=dict(previous_divisions=i,division_scale=.2+i/3)))
    def affinities(parents,children,corr=.7):return dict(parents=[c.get('geometry_source_id',c.get('cell_id')) for c in parents],children=[c.get('geometry_source_id',c.get('cell_id')) for c in children],values=[[dict(positive_correlation=corr if i==j else .1,gain=1.) for j in range(len(children))] for i in range(len(parents))])
    for pcount in [1,2,3]:
        parents=[cell(i+1,[i*8.,0.,0.],np.diag([4.,3.,2.])) for i in range(pcount)];history=[dict(frame=1,cells=parents)]
        add(f'events_empty_{pcount}',dict(operation='events',frames=history,edges=[],S=S))
        for mode in ['near','far','split','tie']:
            children=[cell(10+i,[i*8.+(.3 if mode=='near' else 30 if mode=='far' else 0.),0.,0.]) for i in range(pcount)]
            if mode=='split':children=[cell(10,[-1.5,0.,0.]),cell(11,[1.5,0.,0.])]+[cell(11+i,[i*8.,0.,0.]) for i in range(1,pcount)]
            af={2:affinities(parents,children,.7 if mode!='tie' else 0.)}
            for model in ['empirical_gaussian','predictive_separation']:
                r=dict(operation='choose',parents=parents,children=children,frames=history,edges=[],S=S,volume=100000.,affinities=af,frame=2,division_model=model)
                add(f'choose_{pcount}_{mode}_{model}',r)
                if mode=='far':r=copy.deepcopy(r);r['support']={parents[0]['cell_id']:20.};add(f'support_{pcount}_{model}',r)
            if mode=='near':
                edges=[dict(from_frame=1,from_cell_id=p['cell_id'],to_frame=2,to_cell_id=c['cell_id'],kind='continuation') for p,c in zip(parents,children)];lineage=dict(frames=history+[dict(frame=2,cells=children)],edges=edges)
                add(f'events_continue_{pcount}',dict(operation='events',frames=lineage['frames'],edges=edges,S=S))
                add(f'reference_{pcount}',dict(operation='reference',lineage=lineage,frame=2,parents=parents,children=children))
                for policy in ['legacy','incremental']:
                    add(f'sequence_{pcount}_{policy}',dict(operation='sequence',lineage=lineage,manifest=dict(coordinate_system=dict(spacing_xyz=[.7,1.1,2.3]),frames=[dict(frame=2,shape_zyx=[50,50,50])]),affinities=af,reference_policy=policy))
                r=dict(operation='choose',parents=parents,children=children,frames=history,edges=[],S=S,volume=100000.,affinities=af,frame=2,reference=tl.reference_events_for_frame(lineage,2,parents,children));add(f'choose_reference_{pcount}',r)
    # Earlier real divisions, multi-frame calibration and geometry provenance.
    parent=cell(1,[0.,0.,0.],np.eye(3)*9);kids=[cell(2,[-2.,0.,0.]),cell(3,[2.,0.,0.])];now=[cell(4,[-2.2,.2,0.]),cell(5,[2.3,.3,0.])];edges=[dict(from_frame=1,from_cell_id=parent['cell_id'],to_frame=2,to_cell_id=c['cell_id'],kind='division') for c in kids];frames=[dict(frame=1,cells=[parent]),dict(frame=2,cells=kids)];afs={2:affinities([parent],kids),3:affinities(kids,now)}
    add('events_division',dict(operation='events',frames=frames,edges=edges,S=S));add('choose_history',dict(operation='choose',parents=kids,children=now,frames=frames,edges=edges,S=S,volume=100000.,affinities=afs,frame=3))
    lineage=dict(frames=frames+[dict(frame=3,cells=now)],edges=edges+[dict(from_frame=2,from_cell_id=p['cell_id'],to_frame=3,to_cell_id=c['cell_id'],kind='continuation') for p,c in zip(kids,now)])
    add('reference_division',dict(operation='reference',lineage=lineage,frame=2,parents=[parent],children=kids))
    for policy in ['legacy','incremental']:add('sequence_history_'+policy,dict(operation='sequence',lineage=lineage,manifest=dict(coordinate_system=dict(spacing_xyz=[.7,1.1,2.3]),frames=[dict(frame=f,shape_zyx=[50,50,50]) for f in [2,3]]),affinities=afs,reference_policy=policy))
    geometry=copy.deepcopy(lineage);geometry['frames'][1]['cells']=kids[:1];report=dict(merge=True,frame=2,source_ids=[c['cell_id'] for c in kids],saddle=.2,registration_uncertainty=.1)
    add('merge_reference',dict(operation='merge_reference',geometry=geometry,reference=lineage,reports=[report]));add('merge_nochange',dict(operation='merge_reference',geometry=lineage,reference=lineage,reports=[dict(merge=False)]))
    for field,value in [('merge','true'),('source_ids',[kids[0]['cell_id']]),('registration_uncertainty',None)]:r=copy.deepcopy(report);r[field]=value;add('merge_invalid_'+field,dict(operation='merge_reference',geometry=geometry,reference=lineage,reports=[r]))
    for failure in ['duplicate_edge','incomplete_division','changed_geometry','missing_body','containment']:
        lin=copy.deepcopy(lineage);pp=[copy.deepcopy(parent)];cc=copy.deepcopy(kids)
        if failure=='duplicate_edge':lin['edges'].append(copy.deepcopy(edges[0]))
        elif failure=='incomplete_division':lin['edges'].remove(lin['edges'][0])
        elif failure=='changed_geometry':cc[0]['center_xyz'][0]+=.1
        elif failure=='missing_body':cc=cc[:1]
        elif failure=='containment':lin['frames'][1]['cells'][1]['center_xyz']=copy.deepcopy(cc[0]['center_xyz']);cc=copy.deepcopy(lin['frames'][1]['cells'])
        add('reference_invalid_'+failure,dict(operation='reference',lineage=lin,frame=2,parents=pp,children=cc))
    records=[];maxerror=0.;fail=[]
    for name,request,expected,error in cases:
        directory=a.output/name;directory.mkdir();(directory/'request.json').write_text(json.dumps(request,allow_nan=False));(directory/'expected.json').write_text(json.dumps(dict(result=expected,error=error),indent=2,allow_nan=False));r=subprocess.run([str(a.binary.resolve()),str(directory/'request.json')],capture_output=True,text=True,timeout=60);(directory/'native.json').write_text(r.stdout);(directory/'stderr').write_text(r.stderr);dif=[];local=[0.]
        if error:
            if r.returncode==0 or r.stdout.strip():dif.append(['failure_status',r.returncode,r.stdout])
        elif r.returncode:dif.append(['exit',r.returncode,r.stderr])
        else:
            actual=clean(json.loads(r.stdout))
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
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();receipt=dict(status='failed' if fail else 'passed',total=len(cases),passed=len(cases)-len(fail),max_abs_error=maxerror,binary_sha256=sha(a.binary),python_sha256=sha(a.scripts/'hayes_tracking/temporal_linkage.py'),cases=records);(a.output/'receipt.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n');print(json.dumps({k:receipt[k] for k in ['status','total','passed','max_abs_error']}));print(json.dumps(fail,indent=2));return bool(fail)
if __name__=='__main__':raise SystemExit(main())
