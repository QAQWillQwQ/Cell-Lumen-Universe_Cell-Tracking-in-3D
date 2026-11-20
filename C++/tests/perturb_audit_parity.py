"""Compare native diagnostic observer with unchanged Python pull and observer."""
import argparse, copy, hashlib, importlib.util, json, math, subprocess, sys
from pathlib import Path
import numpy as np, yaml

def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser(); p.add_argument('--binary',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--fixtures',required=True,type=Path); a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    repo=Path('/Users/wangyiding/CellUniverse/C++');sys.path.insert(0,str(repo/'scripts'))
    spec=importlib.util.spec_from_file_location('audit_reference',repo/'scripts/hayes_hierarchy_runtime.py')
    rt=importlib.util.module_from_spec(spec);sys.modules[spec.name]=rt;spec.loader.exec_module(rt)
    from hayes_tracking.perturb_audit import observe_pull, summarize_selection
    class Trace:
        def __init__(self): self.events=[]
        def emit(self,**event): self.events.append(copy.deepcopy(event))
    maximum=0.; checks=[]
    def compare(x,y,path='root'):
        nonlocal maximum
        if isinstance(x,dict):
            assert isinstance(y,dict) and x.keys()==y.keys(),(path,x.keys(),getattr(y,'keys',lambda:[])())
            for k,v in x.items():
                if k in ('seconds','elapsed_seconds_before_summary_write'):
                    assert isinstance(y[k],(float,int)) and math.isfinite(y[k]) and y[k]>=0,(path,k,y[k])
                else:compare(v,y[k],path+'.'+k)
        elif isinstance(x,list):
            assert isinstance(y,list) and len(x)==len(y),(path,len(x),len(y))
            for i,(u,v) in enumerate(zip(x,y)):compare(u,v,path+f'[{i}]')
        elif isinstance(x,(int,float)) and not isinstance(x,bool):
            assert isinstance(y,(int,float)) and not isinstance(y,bool),(path,x,y)
            diff=abs(float(x)-float(y));maximum=max(maximum,diff)
            assert math.isclose(x,y,rel_tol=3e-12,abs_tol=3e-12),(path,x,y,diff)
        else:assert x==y and type(x)==type(y),(path,x,y,type(x),type(y))
    def native(name,request,expected=None,failed=False):
        req=a.output/(name+'.request.json');req.write_text(json.dumps(request,allow_nan=False,ensure_ascii=False))
        proc=subprocess.run([str(a.binary),str(req)],capture_output=True,text=True)
        (a.output/(name+'.yaml')).write_text(proc.stdout);(a.output/(name+'.stderr')).write_text(proc.stderr)
        got=yaml.safe_load(proc.stdout)
        if failed: assert proc.returncode!=0 and got['status'] not in ('pulled','summarized'),(name,proc.stdout)
        else:
            assert proc.returncode==0,(name,proc.stderr,proc.stdout[:300])
            if expected is not None:compare(expected,got,name)
        checks.append(dict(name=name,status='passed'))
        return got
    observations=[]
    for fixture in json.loads((a.fixtures/'receipt.json').read_text())['fixtures']:
        request=json.loads(Path(fixture['request']).read_text())
        if request['operation']!='pull':continue
        image=np.fromfile(request['image']['raw_f64'],dtype='<f8').reshape(request['image']['shape_zyx'])
        domain=rt.Domain(image,request['parent'],request['candidates'],request['settings'],np.array(request['spacing_xyz']))
        trace=Trace()
        cells,terms=observe_pull(rt.pull,domain,request['seed'],trace,request['frame'],request['parent'],request['hypothesis_id'],request['settings'])
        plain=copy.deepcopy(request);request['operation']='observe'
        got=native(fixture['name'],request)
        compare(cells,got['cells'],fixture['name']+'.cells');compare(terms,got['score'],fixture['name']+'.score');compare(trace.events,got['events'],fixture['name']+'.events')
        original=native(fixture['name']+'_unobserved',plain)
        compare(original['cells'],got['cells']);compare(original['score'],got['score']);compare(original['stats'],got['stats'])
        observations.append(trace.events[-1])
    for i,events in enumerate([[],observations[:1], observations, observations+[copy.deepcopy(observations[0])]]):
        selected=['fixture_hypothesis','fixture_hypothesis','new_birth','old_disappearance','fixed_identity_x','not_found']
        expected=summarize_selection(events,selected);expected['status']='summarized'
        native(f'selection_{i}',dict(operation='selection',events=events,selected=selected,spacing_xyz=[1,1,1]),expected)
    events=copy.deepcopy(observations[-1:]);events[0]['status']='failed'
    expected=summarize_selection(events,['fixture_hypothesis']);expected['status']='summarized'
    native('selection_failed',dict(operation='selection',events=events,selected=['fixture_hypothesis'],spacing_xyz=[1,1,1]),expected)
    events=copy.deepcopy(observations[:2]);events[1]['frame']+=1
    native('selection_mixed_frames_rejected',dict(operation='selection',events=events,selected=[],spacing_xyz=[1,1,1]),failed=True)
    receipt=dict(status='passed',checks=checks,count=len(checks),maximum_numeric_difference=maximum,binary_sha256=digest(a.binary),
        reference={str(repo/'scripts'/x):digest(repo/'scripts'/x) for x in ['hayes_hierarchy_runtime.py','hayes_tracking/perturb_audit.py']},
        scope='Nine original bounded perturbation fixtures with complete observation events, unchanged geometry and selection summaries; clocks checked finite nonnegative only. Not full pipeline validation.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps({k:v for k,v in receipt.items() if k not in ('checks','reference')}))
if __name__=='__main__':main()

