"""Numerical migration checks. Run using the verified Python environment.

Usage: python scene_numerics_parity.py DRIVER SCRIPTS EVIDENCE_DIR --openblas LIBRARY
All generated fixtures and differences are written only in EVIDENCE_DIR.
"""
import argparse,sys,json,subprocess,hashlib,warnings,importlib
from pathlib import Path
import numpy as np, scipy, yaml
parser=argparse.ArgumentParser(description='Compare native scene numerical kernels with the installed verified Python reference.')
parser.add_argument('binary',type=Path)
parser.add_argument('scripts',type=Path)
parser.add_argument('evidence_directory',type=Path)
parser.add_argument('--openblas',type=Path,required=True,help='Exact OpenBLAS library linked by the native driver')
args=parser.parse_args()
sys.path.insert(0,str(args.scripts.resolve()))
from hayes_tracking import scene_evidence as ref
OUT=args.evidence_directory.resolve();OUT.mkdir(parents=True,exist_ok=True)
BINARY=args.binary.resolve()
rng=np.random.default_rng(20261119)
cases=[]
def add(name,request):cases.append((name,request))
for i in range(100):
 m=int(rng.integers(12,120)); n=int(rng.integers(1,11)); k=int(rng.integers(0,9))
 bg=rng.normal(size=(m,n));bg[:,0]=1.
 if i%5==0 and n>1:bg[:,-1]=bg[:,0]
 p=np.maximum(rng.normal(size=(m,k)),0)
 if i%7==0 and k>1:p[:,-1]=p[:,0]
 y=rng.normal(size=m)+bg@rng.normal(size=n)
 add('fit_'+str(i),dict(op='fit',bg=bg.tolist(),positive=p.tolist(),y=y.tolist()))
 add('rank_'+str(i),dict(op='rank',a=np.column_stack([bg,p]).tolist()))
 if i<30:add('qr_'+str(i),dict(op='qr',a=np.column_stack([bg,p,y]).tolist()))
for original in [100,1000000]:
 bg=np.array([[1000.,0.],[0.,1e-7],[0.,0.]])
 for scale in [.5,1.,2.]:
  p=np.array([[0.],[0.],[np.finfo(float).eps*original*scale]])
  add('cutoff_'+str(original)+'_'+str(scale),dict(op='fit',bg=bg.tolist(),positive=p.tolist(),y=[0.,1.,1.],original_rows=original))
for i in range(25):
 xyz=rng.normal(size=(100,3));center=rng.normal(size=3);q,_=np.linalg.qr(rng.normal(size=(3,3)));a=(q*np.exp(rng.normal(size=3)))@q.T
 for template in ['mask','smooth']:add('columns_'+str(i)+'_'+template,dict(op='columns',xyz=xyz.tolist(),center=center.tolist(),shape=a.tolist(),template=template))
add('mask_boundary',dict(op='columns',xyz=[[1.,0,0],[float(np.nextafter(1.,0.)),0,0],[float(np.nextafter(1.,2.)),0,0],[0,0,1]],center=[0.,0,0],shape=np.eye(3).tolist(),template='mask'))
add('smooth_boundary',dict(op='columns',xyz=[[2.,0,0],[float(np.nextafter(2.,0.)),0,0],[float(np.nextafter(2.,3.)),0,0]],center=[0.,0,0],shape=np.eye(3).tolist(),template='smooth'))
for i in range(50):
 q,_=np.linalg.qr(rng.normal(size=(3,3)));a=(q*np.array([10.**(-i/2),1.,100.]))@q.T
 add('eigen_near_singular_'+str(i),dict(op='eigen',a=a.tolist()))
results=[];max_abs=0.;max_rel=0.
for name,c in cases:
 expected=None;error=None
 try:
  with warnings.catch_warnings():
   warnings.simplefilter('ignore')
   if c['op']=='fit':
    bg=np.asarray(c['bg']);p=np.asarray(c['positive']);y=np.asarray(c['y'])
    a,b=ref._fit_compressed(bg,p,y,c['original_rows']) if 'original_rows' in c else ref._fit(bg,p,y)
    expected=dict(background=a,weights=b)
   elif c['op']=='qr':expected=dict(r=np.linalg.qr(c['a'],mode='r'))
   elif c['op']=='rank':expected=dict(rank=np.linalg.matrix_rank(c['a']))
   elif c['op']=='eigen':expected=dict(values=np.linalg.eigvalsh(c['a']))
   else:expected=dict(columns=ref._columns(np.asarray(c['xyz']),dict(center_xyz=c['center'],shape_matrix=c['shape']),c['template']))
 except Exception as exc:error=str(exc)
 inp=OUT/(name+'.yaml');inp.write_text(yaml.safe_dump(c))
 run=subprocess.run([str(BINARY),str(inp)],capture_output=True,text=True)
 try:
  if error:assert run.returncode==1 and not run.stdout,('wanted error',error,run.stdout)
  else:
   assert run.returncode==0,run.stderr
   actual=yaml.safe_load(run.stdout)
   for key,value in expected.items():
    a=np.asarray(value);b=np.asarray(actual[key]);assert a.shape==b.shape,(key,a.shape,b.shape)
    if a.size:
     diff=np.abs(a-b);max_abs=max(max_abs,float(np.max(diff)));max_rel=max(max_rel,float(np.max(diff/np.maximum(1,np.abs(a)))))
    if key=='rank' or (c['op']=='columns' and c['template']=='mask'):assert np.array_equal(a,b),(key,a,b)
    else:
     assert np.allclose(a,b,rtol=2e-9,atol=2e-10),(key,float(np.max(np.abs(a-b))),a,b)
     if key=='weights':assert np.array_equal(a>0,b>0),('NNLS active set changed',a,b)
     if key=='values':assert np.array_equal(a>0,b>0),('Positive definite classification changed',a,b)
  results.append(dict(name=name,status='passed',reference_rejected=error is not None))
 except Exception as exc:
  results.append(dict(name=name,status='failed',difference=str(exc),reference_error=error,native_error=run.stderr))
  (OUT/(name+'_native.yaml')).write_text(run.stdout)
  if expected is not None:(OUT/(name+'_reference.yaml')).write_text(yaml.safe_dump({k:np.asarray(v).tolist() for k,v in expected.items()}))
record=dict(passed=sum(r['status']=='passed' for r in results),failed=sum(r['status']=='failed' for r in results),numpy=np.__version__,scipy=scipy.__version__,max_abs=max_abs,max_rel_to_max_1=max_rel,cases=results,binary_sha256=hashlib.sha256(BINARY.read_bytes()).hexdigest(),reference_sha256=hashlib.sha256(Path(ref.__file__).read_bytes()).hexdigest(),python_executable=sys.executable,nnls_source_sha256=hashlib.sha256(Path(importlib.import_module('scipy.optimize._nnls').__file__).read_bytes()).hexdigest(),openblas=str(args.openblas.resolve()),openblas_sha256=hashlib.sha256(args.openblas.read_bytes()).hexdigest())
(OUT/'receipt.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps({k:v for k,v in record.items() if k!='cases'},indent=2));print(json.dumps([r for r in results if r['status']=='failed'],indent=2))
raise SystemExit(bool(record['failed']))
