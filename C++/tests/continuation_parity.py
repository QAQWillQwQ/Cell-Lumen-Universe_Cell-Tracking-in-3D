import argparse,copy,hashlib,importlib,json,subprocess,sys
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment

def clean(x):
 if isinstance(x,np.ndarray):return x.tolist()
 if isinstance(x,np.generic):return x.item()
 if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
 if isinstance(x,(tuple,list)):return [clean(v) for v in x]
 return x

def main():
 p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);sys.path.insert(0,str(a.scripts));c=importlib.import_module('hayes_joint.continuation');rng=np.random.default_rng(201126);cases=[]
 def add(name,r,budget=False):
  error=None
  try:
   if budget:raise ValueError('Explicit native memory budget')
   if r['operation']=='assignment':e=list(zip(*linear_sum_assignment(np.asarray(r['matrix']).reshape(-1,r.get('empty_columns',np.asarray(r['matrix']).shape[-1])))))
   elif r['operation']=='correspondence':e=c._correspondence(r['cells'],r['baseline'])
   else:e=c.continuation_support(r['frames'],r['baseline'])
  except Exception as exc:e=None;error=str(exc)
  cases.append((name,clean(r),clean(e),error))
 for rows,cols in [(1,1),(1,7),(7,1),(3,4),(4,3),(7,7),(21,19),(19,21)]:
  for mode in ['random','flat','integer','tiny']:
   matrix=rng.normal(size=(rows,cols))
   if mode=='flat':matrix[:]=1
   elif mode=='integer':matrix=rng.integers(0,3,size=(rows,cols))
   elif mode=='tiny':matrix=1+matrix*1e-15
   add(f'assignment_{rows}_{cols}_{mode}',dict(operation='assignment',matrix=matrix))
 def cell(i,center,shape=None):return dict(cell_id=f'cell_{i:05}',center_xyz=np.asarray(center).tolist(),shape_matrix=(np.eye(3) if shape is None else shape).tolist())
 for n,m in [(0,2),(2,0),(1,1),(2,2),(3,5),(5,3),(12,12)]:
  baseline=[cell(i,rng.normal(size=3)*5,np.diag(rng.uniform(1,4,3))) for i in range(m)];cells=[cell(100+i,np.array(baseline[i%m]['center_xyz'])+rng.normal(size=3)*.1 if m else rng.normal(size=3)) for i in range(n)];add(f'correspondence_{n}_{m}',dict(operation='correspondence',cells=cells,baseline=baseline))
 base=[cell(i,[i*5.,0.,0.]) for i in range(3)];final=[cell(100+i,[i*5.+.2,.1,0.]) for i in range(3)];baseline=dict(frames=[dict(frame=f,cells=copy.deepcopy(base)) for f in [1,2,3]],edges=[dict(from_frame=f,from_cell_id=b['cell_id'],to_frame=f+1,to_cell_id=b['cell_id'],kind='continuation') for f in [1,2] for b in base]);frames=[dict(frame=f,cells=copy.deepcopy(final)) for f in [1,2,3]]
 add('support_all',dict(operation='support',frames=frames,baseline=baseline));modified=copy.deepcopy(baseline);modified['edges'][0]['kind']='division';add('support_ignore_division',dict(operation='support',frames=frames,baseline=modified));modified=copy.deepcopy(baseline);modified['edges'].append(copy.deepcopy(modified['edges'][0]));add('support_multiple_outgoing',dict(operation='support',frames=frames,baseline=modified));tie=[cell(i,[0,0,0]) for i in range(3)];add('correspondence_tie',dict(operation='correspondence',cells=base,baseline=tie));bad=copy.deepcopy(base);bad[0]['shape_matrix']=(np.eye(3)*-1).tolist();add('correspondence_singular',dict(operation='correspondence',cells=base,baseline=bad));add('assignment_budget',dict(operation='assignment',matrix=np.ones((2,2)),memory_budget=1),True);add('correspondence_budget',dict(operation='correspondence',cells=base,baseline=base,memory_budget=1),True)
 results=[];maxerror=0.;fail=[]
 for name,r,e,error in cases:
  d=a.output/name;d.mkdir();(d/'request.json').write_text(json.dumps(r,allow_nan=False));(d/'expected.json').write_text(json.dumps(dict(result=e,error=error),indent=2));p=subprocess.run([str(a.binary.resolve()),str(d/'request.json')],capture_output=True,text=True,timeout=30);(d/'native.json').write_text(p.stdout);(d/'stderr').write_text(p.stderr);dif=[];local=[0.]
  if error:
   if p.returncode==0 or p.stdout.strip():dif.append(['expected_failure',p.returncode,p.stdout])
  elif p.returncode:dif.append(['exit',p.returncode,p.stderr])
  else:
   def compare(x,y,path=''):
    if isinstance(x,dict):
     if not isinstance(y,dict) or set(x)!=set(y):dif.append([path+'.keys',x,y]);return
     for k in x:compare(x[k],y[k],path+'.'+k)
    elif isinstance(x,list):
     if not isinstance(y,list) or len(x)!=len(y):dif.append([path+'.length',x,y]);return
     for i,(u,v) in enumerate(zip(x,y)):compare(u,v,path+f'[{i}]')
    elif isinstance(x,float):
     if not isinstance(y,(float,int)) or not np.isclose(x,y,atol=1e-12,rtol=2e-12):dif.append([path,x,y])
     if isinstance(y,(float,int)):local[0]=max(local[0],abs(x-y))
    elif type(x)!=type(y) or x!=y:dif.append([path,x,y])
   compare(e,json.loads(p.stdout))
  maxerror=max(maxerror,local[0]);record=dict(name=name,status='failed' if dif else 'passed',differences=dif,expected_error=error,max_abs_error=local[0]);results.append(record)
  if dif:fail.append(record)
 sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();receipt=dict(status='failed' if fail else 'passed',total=len(cases),passed=len(cases)-len(fail),max_abs_error=maxerror,binary_sha256=sha(a.binary),python_sha256=sha(a.scripts/'hayes_joint/continuation.py'),cases=results);(a.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:receipt[k] for k in ['status','total','passed','max_abs_error']}));print(json.dumps(fail,indent=2));return bool(fail)
if __name__=='__main__':raise SystemExit(main())
