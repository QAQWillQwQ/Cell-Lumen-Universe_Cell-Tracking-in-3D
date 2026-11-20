"""Exact pure-decision parity for established contact continuity."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import yaml


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--fixtures',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((a.fixtures/'receipt.json').read_text())
    initial_hash=sha(a.binary);results=[]
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',
             TMPDIR=str(a.output),PYTHONDONTWRITEBYTECODE='1')
    for fixture in manifest['fixtures']:
        request=Path(fixture['request']);expected_path=Path(fixture['expected'])
        assert sha(request)==fixture['request_sha256'] and sha(expected_path)==fixture['expected_sha256']
        expected=json.loads(expected_path.read_text());differences=[]
        output=a.output/(fixture['name']+'.yaml');error=a.output/(fixture['name']+'.stderr.log')
        with output.open('w') as out,error.open('w') as err:
            result=subprocess.run([str(a.binary),str(request)],stdout=out,stderr=err,env=env,timeout=30)
        content=output.read_text()
        try:actual=json.loads(content) if content.lstrip().startswith('{') else yaml.safe_load(content)
        except (yaml.YAMLError,json.JSONDecodeError) as exc:
            actual=None;differences.append(dict(path='/',reason='Invalid YAML',actual=str(exc)))
        def compare(x,y,path=''):
            if isinstance(x,dict):
                if not isinstance(y,dict) or set(x)!=set(y):
                    differences.append(dict(path=path,reason='Map keys',expected=list(x),actual=list(y) if isinstance(y,dict) else y));return
                for key in x:compare(x[key],y[key],path+'/'+str(key))
            elif isinstance(x,list):
                if not isinstance(y,list) or len(x)!=len(y):
                    differences.append(dict(path=path,reason='List length',expected=len(x),actual=len(y) if isinstance(y,list) else y));return
                for i,(left,right) in enumerate(zip(x,y)):compare(left,right,path+'/'+str(i))
            elif isinstance(x,bool) or x is None or isinstance(x,str):
                if type(x) is not type(y) or x!=y:
                    differences.append(dict(path=path,reason='Exact scalar',expected=x,actual=y))
            elif isinstance(x,int):
                if type(y) is not int or x!=y:differences.append(dict(path=path,reason='Exact integer',expected=x,actual=y))
            elif isinstance(x,float):
                if isinstance(y,bool) or not isinstance(y,(int,float)) or not math.isfinite(y) or x!=y:
                    differences.append(dict(path=path,reason='Exact numerical value',expected=x,actual=y))
            else:raise TypeError(type(x))
        compare(expected,actual)
        if result.returncode:differences.append(dict(path='/',reason='Nonzero CLI exit',actual=result.returncode))
        row=dict(name=fixture['name'],passed=not differences,differences=differences[:20],
                 difference_count=len(differences),request_sha256=sha(request),expected_sha256=sha(expected_path),
                 output=str(output),output_sha256=sha(output),stderr_bytes=error.stat().st_size)
        results.append(row)
        print(json.dumps(dict(name=row['name'],passed=row['passed'],differences=len(differences),first=differences[:1])),flush=True)
    assert sha(a.binary)==initial_hash,'Binary changed while validating'
    receipt=dict(status='passed' if all(r['passed'] for r in results) else 'failed',
        binary=str(a.binary),binary_sha256=initial_hash,passed=sum(r['passed'] for r in results),total=len(results),
        fixture_receipt=dict(path=str(a.fixtures/'receipt.json'),sha256=sha(a.fixtures/'receipt.json')),
        comparison_policy='All returned keys, values, decisions, list order, reasons and floating values exact. No tolerance masks boundary decisions.',
        cases=results,scope='Pure contact continuity policy; no images scored, assignments solved or GT consulted.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','passed','total')}))
    return 0 if receipt['status']=='passed' else 1


if __name__=='__main__':raise SystemExit(main())
