"""Strict full tracking differential: identities, seeds, choices and trace order."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import time


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--fixtures',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);reference=json.loads((a.fixtures/'receipt.json').read_text());binary_hash=sha(a.binary);rows=[];worst=dict(error=0.);started=time.monotonic()
    for item in reference['fixtures']:
        request=Path(item['request']);expected_path=Path(item['expected']);assert sha(request)==item['request_sha256'] and sha(expected_path)==item['expected_sha256']
        expected=json.loads(expected_path.read_text());result=subprocess.run([str(a.binary),str(request)],capture_output=True,text=True,timeout=180)
        output=a.output/(item['name']+'.json');output.write_text(result.stdout);(a.output/(item['name']+'.stderr')).write_text(result.stderr);differences=[]
        try:actual=json.loads(result.stdout)
        except Exception as e:actual=None;differences.append(dict(path='/',reason='invalid JSON',detail=str(e)))
        if expected['status']=='error':
            if result.returncode!=1 or not actual or actual.get('status') not in ['error','resource_limit'] or not actual.get('reason'):differences.append(dict(path='/',reason='missing failure',actual=actual))
        else:
            def compare(left,right,path=''):
                if isinstance(left,dict):
                    if not isinstance(right,dict) or left.keys()!=right.keys():differences.append(dict(path=path,reason='keys',expected=list(left),actual=list(right) if isinstance(right,dict) else right));return
                    for key in left:
                        if key in ['elapsed_seconds','seconds']:
                            if not isinstance(right[key],(int,float)) or not math.isfinite(right[key]) or right[key]<0:differences.append(dict(path=path+'/'+key,reason='invalid measured time'))
                            continue
                        compare(left[key],right[key],path+'/'+key)
                elif isinstance(left,list):
                    if not isinstance(right,list) or len(left)!=len(right):differences.append(dict(path=path,reason='length',expected=len(left),actual=len(right) if isinstance(right,list) else right));return
                    for index,(l,r) in enumerate(zip(left,right)):compare(l,r,path+'/'+str(index))
                elif isinstance(left,float):
                    if isinstance(right,bool) or not isinstance(right,(int,float)) or not math.isfinite(right):differences.append(dict(path=path,reason='finite numeric type',actual=right));return
                    error=abs(left-right)
                    if error>worst['error']:worst.update(error=error,case=item['name'],path=path,expected=left,actual=right)
                    if not math.isclose(left,right,rel_tol=3e-12,abs_tol=3e-12):differences.append(dict(path=path,reason='number',expected=left,actual=right,error=error))
                elif type(left) is not type(right) or left!=right:differences.append(dict(path=path,reason='exact value/type',expected=left,actual=right))
            compare(expected,actual)
            if result.returncode: differences.append(dict(path='/',reason='nonzero exit',actual=result.returncode))
        rows.append(dict(name=item['name'],passed=not differences,differences=differences[:25],difference_count=len(differences),output_sha256=sha(output)))
        print(json.dumps(dict(name=item['name'],passed=not differences,count=len(differences),first=differences[:1])),flush=True)
    assert sha(a.binary)==binary_hash
    receipt=dict(status='passed' if all(x['passed'] for x in rows) else 'failed',passed=sum(x['passed'] for x in rows),total=len(rows),cases=rows,binary=str(a.binary),binary_sha256=binary_hash,reference_sha256=sha(a.fixtures/'receipt.json'),largest_difference=worst,seconds=time.monotonic()-started,
                 policy='All metadata, identifiers, geometry list order, source indices, selected IDs, complete edges, seeds and trace order are compared. Float tolerance 3e-12 absolute and relative. Only measured seconds are checked for validity instead of equality.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:receipt[k] for k in ['status','passed','total','largest_difference']}));return 0 if receipt['status']=='passed' else 1


if __name__=='__main__':raise SystemExit(main())
