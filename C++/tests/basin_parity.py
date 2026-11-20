"""Exact Python source differential test for native historical basin evidence."""
import argparse,ast,copy,hashlib,json,os,pathlib,subprocess,time
import numpy as np
import yaml
from scipy.ndimage import gaussian_filter,label
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--binary",required=True);ap.add_argument("--output",required=True);ap.add_argument("--real",required=True);ap.add_argument("--python-source",required=True)
 args=ap.parse_args();out=pathlib.Path(args.output);out.mkdir(parents=True,exist_ok=False)
 source=pathlib.Path(args.python_source).resolve()
 tree=ast.parse(source.read_text());nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {"_local_patch","_bottleneck","_saddle"}]
 scope={"np":np,"gaussian_filter":gaussian_filter,"label":label}
 exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),"exec"),scope)
 saddle=scope["_saddle"]
 cases=[]
 def cell(c,axes=(2,2,2),rot=None):
  a=np.diag(np.asarray(axes,dtype=float)**2)
  if rot is not None:a=rot@a@rot.T
  return dict(center_xyz=list(map(float,c)),shape_matrix=a.tolist())
 def add(name,image,cells,spacing=(1,1,1)):
  cases.append((name,np.asarray(image,dtype="<f8"),cells,np.asarray(spacing,dtype=float)))
 shape=(17,21,31);z,y,x=np.indices(shape);xyz=np.stack([x,y,z],axis=-1)
 def gaussian(c,s=2):return np.exp(-np.sum((xyz-c)**2,axis=-1)/(2*s*s))
 for value in [0.,1.,-7.,1e6,1e-200]:
  add("constant_"+str(value),np.full(shape,value),[cell((8,10,8)),cell((23,10,8))])
 add("duplicate_seed",gaussian((15,10,8)),[cell((13,10,8)),cell((17,10,8))])
 add("separated",gaussian((7,10,8))+gaussian((24,10,8)),[cell((7,10,8)),cell((24,10,8))])
 for sep in [0,1,2,3,4,5,6,7,8,9,10]:
  c1=np.array([15-sep/2,10,8]);c2=np.array([15+sep/2,10,8])
  add("contact_"+str(sep),gaussian(c1,2.1)+gaussian(c2,2.1),[cell(c1),cell(c2)])
 for center in [(0,0,0),(.5,.5,.5),(4.5,5.5,6.5),(30,20,16)]:
  add("round_boundary_"+str(center),gaussian(center),[cell(center),cell((15,10,8))])
 add("one_body",gaussian((15,10,8)),[cell((15,10,8))])
 rng=np.random.default_rng(183112)
 for i in range(24):
  image=rng.normal(size=(int(rng.integers(2,12)),int(rng.integers(3,16)),int(rng.integers(4,18))))
  cells=[]
  for k in range(2+i%3):
   center=rng.uniform(0,np.array(image.shape[::-1])-1)
   rotation,_=np.linalg.qr(rng.normal(size=(3,3)))
   cells.append(cell(center,rng.uniform(.3,3,size=3),rotation))
  add("random_rotated_"+str(i),image,cells,np.exp(rng.uniform(-1,1,size=3)))
 for shape0 in [(1,1,1),(1,2,3),(2,1,3),(3,2,1),(2,2,2)]:
  add("wide_reflect_"+str(shape0),rng.normal(size=shape0),[cell((0,0,0),(12,9,5)),cell(np.array(shape0[::-1])-1,(8,11,10))],(.4,1.1,2.2))
 realpath=pathlib.Path(args.real);real=yaml.safe_load(realpath.read_text())
 image=np.fromfile(real["image"]["raw_f64"],dtype="<f8").reshape(real["image"]["shape_zyx"])
 add("real_pos3_f47_two",image,real["plans"]["independent"],real["spacing"])
 add("real_pos3_f47_single",image,real["plans"]["selected"],real["spacing"])
 results=[];start=time.monotonic()
 for i,(name,image,cells,spacing) in enumerate(cases):
  folder=out/f"{i:03d}_{name.split('_')[0]}";folder.mkdir()
  raw=folder/"image.f64";image.tofile(raw)
  request=dict(image=dict(shape_zyx=list(image.shape),raw_f64=str(raw)),cells=cells,spacing=spacing.tolist())
  inp=folder/"request.yaml";inp.write_text(yaml.safe_dump(request,sort_keys=False))
  expected=float(saddle(image,cells,spacing))
  run=subprocess.run([args.binary,str(inp)],capture_output=True,text=True,timeout=90)
  (folder/"stdout.yaml").write_text(run.stdout);(folder/"stderr.txt").write_text(run.stderr)
  if run.returncode:
   results.append(dict(name=name,passed=False,exit=run.returncode,stderr=run.stderr[-1000:]));continue
  got=yaml.safe_load(run.stdout)
  actual=float(got["saddle"])
  positive_equal=(expected>0)==(actual>0)
  equal=bool(np.isclose(expected,actual,rtol=2e-12,atol=1e-14)) and positive_equal
  results.append(dict(name=name,expected=expected,actual=actual,positive_equal=positive_equal,absolute_error=abs(expected-actual),passed=equal,image_sha256=sha(raw)))
 report=dict(schema="native_basin_parity_v1",binary=str(pathlib.Path(args.binary).resolve()),binary_sha256=sha(args.binary),python_source=str(source),python_source_sha256=sha(source),real_request=str(realpath),real_request_sha256=sha(realpath),real_raw_sha256=sha(real["image"]["raw_f64"]),rtol=2e-12,atol=1e-14,strict_positive_decision=True,passed=sum(x["passed"] for x in results),total=len(results),seconds=time.monotonic()-start,results=results)
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n")
 print(json.dumps({k:report[k] for k in ["passed","total","seconds"]}))
 for row in results:
  if not row["passed"]:print(json.dumps(row))
 return 0 if all(x["passed"] for x in results) else 1
if __name__=="__main__":raise SystemExit(main())

