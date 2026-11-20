"""Small explicit-failure contracts for native 3D region proposals."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
import yaml


def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    cases=[]
    for name,changes,voxel,expected in [
        ('negative_sigma',{'sigma':-1.},1.,'invalid_input'),
        ('nan_sigma',{'sigma':float('nan')},1.,'invalid_input'),
        ('infinite_sigma',{'sigma':float('inf')},1.,'invalid_input'),
        ('zero_spacing',{'spacing':[0.,1.,1.]},1.,'invalid_input'),
        ('negative_spacing',{'spacing':[1.,-1.,1.]},1.,'invalid_input'),
        ('nan_spacing',{'spacing':[1.,1.,float('nan')]},1.,'invalid_input'),
        ('nan_voxel',{},float('nan'),'invalid_input'),
        ('infinite_voxel',{},float('inf'),'invalid_input'),
        ('float32_overflow_voxel',{},1e300,'invalid_input'),
        ('workspace_budget',{'memory_budget_bytes':1},1.,'resource_limit'),
        ('kernel_budget',{'sigma':1e12},1.,'resource_limit'),
    ]:
        directory=a.output/name;directory.mkdir();raw=directory/'raw.f64';np.full((3,3,3),voxel,dtype='<f8').tofile(raw)
        request=dict(shape_zyx=[3,3,3],raw_f64=str(raw.resolve()),sigma=.8,spacing=[1.,1.,1.]);request.update(changes);source=directory/'request.yaml';source.write_text(yaml.safe_dump(request));result=subprocess.run([str(a.binary.resolve()),str(source)],capture_output=True,text=True,timeout=30)
        (directory/'stdout').write_text(result.stdout);(directory/'stderr').write_text(result.stderr)
        assert result.returncode==1 and expected in result.stderr and not result.stdout,(name,result.returncode,result.stdout,result.stderr)
        cases.append(dict(name=name,exit_code=result.returncode,error_category=expected))
    receipt=dict(status='passed',cases=cases,binary=str(a.binary.resolve()),binary_sha256=hashlib.sha256(a.binary.read_bytes()).hexdigest(),test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),scope='Explicit refusal without a partial graph or label field. No production experiment is run.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(dict(status='passed',cases=len(cases))))


if __name__=='__main__':main()
