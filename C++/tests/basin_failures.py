import argparse,json,pathlib,struct,subprocess,hashlib
import yaml
def main():
 p=argparse.ArgumentParser();p.add_argument("--binary",required=True);p.add_argument("--output",required=True);a=p.parse_args()
 out=pathlib.Path(a.output);out.mkdir(parents=True,exist_ok=False)
 records=[]
 for name,value,axis,spacing,expected in [
  ("oversized_kernel",1.,1e8,[1.,1.,1.],"memory budget"),
  ("nan_roi",float("nan"),2.,[1.,1.,1.],"Nonfinite basin ROI"),
  ("infinite_roi",float("inf"),2.,[1.,1.,1.],"Nonfinite basin ROI"),
  ("zero_spacing",1.,2.,[1.,0.,1.],"spacing must be positive")]:
  raw=out/(name+".f64");raw.write_bytes(struct.pack("<d",value))
  q=[[axis*axis if i==j else 0. for j in range(3)] for i in range(3)]
  request={"image":{"shape_zyx":[1,1,1],"raw_f64":str(raw)},"cells":[{"center_xyz":[0.,0.,0.],"shape_matrix":q}],"spacing":spacing}
  path=out/(name+".yaml");path.write_text(yaml.safe_dump(request))
  r=subprocess.run([a.binary,str(path)],capture_output=True,text=True,timeout=10)
  records.append({"name":name,"passed":r.returncode!=0 and not r.stdout.strip() and expected in r.stderr,"exit":r.returncode,"stdout":r.stdout,"stderr":r.stderr})
 report={"schema":"native_basin_failure_contract_v1","binary":a.binary,"binary_sha256":hashlib.sha256(pathlib.Path(a.binary).read_bytes()).hexdigest(),"passed":sum(x["passed"] for x in records),"total":len(records),"cases":records}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n")
 print(json.dumps({"passed":report["passed"],"total":report["total"]}))
 return 0 if report["passed"]==report["total"] else 1
if __name__=="__main__":raise SystemExit(main())

