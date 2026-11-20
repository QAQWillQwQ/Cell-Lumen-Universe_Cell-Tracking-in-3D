"""Full voxel and graph differential for the unmodified production regions function."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import scipy
import skimage
import yaml


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--python-source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--real-request', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location('regions_reference', args.python_source)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    cases = []
    def add(name, array, sigma=0., spacing=(1., 1., 1.)):
        cases.append((name, np.asarray(array, dtype=np.float64), float(sigma), list(spacing)))
    for shape in [(1,1,1),(1,1,7),(1,7,1),(7,1,1),(2,2,2),(3,4,5)]:
        add('constant_'+'_'.join(map(str,shape)),np.full(shape,3.))
    rng = np.random.default_rng(49103)
    for i,shape in enumerate([(1,1,9),(1,9,1),(9,1,1),(1,3,4),(2,1,3),(2,3,1),(2,3,4),(3,4,5),(5,6,7)]):
        for sigma in [0.,.25,1.,3.]:
            add(f'random_{i}_{sigma}',rng.normal(10,3,size=shape),sigma,(.7,1.3,2.1))
    for i in range(8):
        add(f'plateaus_{i}',rng.integers(-2,3,size=(5,6,7)),0.)
    for axis in range(3):
        raw=np.zeros((9,9,9));p=[4,4,4];p[axis]=2;raw[tuple(p)]=3;p[axis]=6;raw[tuple(p)]=3
        for sigma in [0.,.6,1.5]:add(f'equal_peaks_{axis}_{sigma}',raw,sigma)
    raw=np.zeros((5,6,7));raw[:2,:2,:2]=2;raw[3:,4:,5:]=2;add('border_plateaus',raw)
    raw=np.zeros((5,5,5));raw[1,1,1]=2;raw[2,2,2]=2;add('diagonal_26_peak',raw)
    raw=np.zeros((5,5,5));raw[2,2,2]=2;raw[1:4,1:4,1:4]=1;raw[2,2,2]=2;add('nested_plateaus',raw)
    for sigma in [0.,1e-16,1e-14,.9,2.2]:
        raw=np.array([0.,np.nextafter(np.float32(1.),np.float32(2.)),1.,0.,1.],dtype=np.float64).reshape(1,1,5)
        add(f'float32_near_tie_{sigma}',raw,sigma)
    add('float32_subnormal',np.array([0,1e-44,0,5e-45,0]).reshape(1,1,5),.2)
    add('wide_reflect',np.arange(6).reshape(2,1,3),8.,(.3,1.1,2.))
    real = None
    if args.real_request:
        request=yaml.safe_load(args.real_request.read_text());image=request['image'];path=Path(image['raw_f64'])
        if not path.is_absolute():path=args.real_request.parent/path
        raw=np.fromfile(path,dtype='<f8').reshape(image['shape_zyx'])
        # Small raw ROI inside a previously retained image only; no GT labels.
        slices=tuple(slice(max(0,n//2-5),min(n,n//2+6)) for n in raw.shape)
        add('real_retained_roi',raw[slices],1.,request['spacing'])
        real=dict(request=str(args.real_request),request_sha256=sha(args.real_request),raw=str(path),raw_sha256=sha(path),crop_slices=[(s.start,s.stop) for s in slices])
    records=[];failures=[];maximum_error=0.
    for name,raw,sigma,spacing in cases:
        directory=args.output/name;directory.mkdir();file=directory/'raw.f64';raw.astype('<f8').tofile(file)
        request=dict(shape_zyx=list(raw.shape),raw_f64=str(file.resolve()),sigma=sigma,spacing=spacing)
        request_path=directory/'request.yaml';request_path.write_text(yaml.safe_dump(request))
        graph,labels=module.regions(raw,sigma,spacing)
        expected=dict(graph=graph,labels=labels.ravel().tolist());(directory/'expected.json').write_text(json.dumps(expected,allow_nan=False,indent=2)+'\n')
        result=subprocess.run([str(args.binary.resolve()),str(request_path)],capture_output=True,text=True,timeout=60)
        (directory/'native.yaml').write_text(result.stdout);(directory/'stderr').write_text(result.stderr)
        differences=[];local_error=[0.]
        if result.returncode:
            differences.append(('exit_code',result.returncode,result.stderr))
        else:
            output=yaml.safe_load(result.stdout)
            predicted=np.asarray(output['labels'],dtype=np.int32)
            if not np.array_equal(predicted,labels.ravel()):differences.append(('labels',int(np.count_nonzero(predicted!=labels.ravel()))))
            def compare(a,b,path):
                if isinstance(a,dict):
                    if not isinstance(b,dict) or set(a)!=set(b):differences.append((path+'.keys',list(a),list(b) if isinstance(b,dict) else b));return
                    for key in a:compare(a[key],b[key],path+'.'+str(key))
                elif isinstance(a,list):
                    if not isinstance(b,list) or len(a)!=len(b):differences.append((path+'.length',len(a),len(b) if isinstance(b,list) else b));return
                    for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+f'[{i}]')
                elif isinstance(a,float):
                    if not isinstance(b,(int,float)):differences.append((path,a,b));return
                    err=abs(a-b);local_error[0]=max(err,local_error[0]);
                    if not np.isclose(a,b,rtol=2e-12,atol=1e-14):differences.append((path,a,b,err))
                elif type(a)!=type(b) or a!=b: differences.append((path,a,b))
            compare(graph,output['graph'],'graph')
        maximum_error=max(maximum_error,local_error[0]);record=dict(name=name,passed=not differences,differences=differences[:15],max_abs_error=local_error[0],raw_sha256=sha(file));records.append(record)
        if differences:failures.append(name)
    receipt=dict(status='failed' if failures else 'passed',cases=records,passed=len(records)-len(failures),total=len(records),failures=failures,max_abs_error=maximum_error,rtol=2e-12,atol=1e-14,binary=str(args.binary.resolve()),binary_sha256=sha(args.binary),python_source=str(args.python_source.resolve()),python_source_sha256=sha(args.python_source),versions=dict(numpy=np.__version__,scipy=scipy.__version__,skimage=skimage.__version__),real=real)
    (args.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:receipt[k] for k in ['status','passed','total','max_abs_error','failures']}));return bool(failures)


if __name__=='__main__':raise SystemExit(main())
