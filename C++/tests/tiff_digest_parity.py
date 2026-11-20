import argparse,hashlib,json,subprocess
from pathlib import Path
import numpy as np,tifffile
p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(exist_ok=False)
cases=[];rng=np.random.default_rng(20261120)
for dtype in ['uint8','uint16','uint32','float32','float64']:
    values=(rng.integers(0,np.iinfo(dtype).max,(3,17,19),dtype=dtype) if dtype.startswith('u') else rng.normal(size=(3,17,19)).astype(dtype))
    if dtype.startswith('f'):
        values.flat[0]=-0.;values.flat[1]=np.finfo(dtype).tiny;values.flat[2]=np.nextafter(np.dtype(dtype).type(0),np.dtype(dtype).type(1));values.flat[3]=np.finfo(dtype).max
    for tiled in [False,True]:
      for order in ['<','>']:
        name=f'{dtype}_tile{tiled}_little{order=="<"}';path=a.output/(name+'.tif');out=a.output/(name+'.f64')
        tifffile.imwrite(path,values,photometric='minisblack',tile=(16,16) if tiled else None,compression='deflate',byteorder=order,metadata={'axes':'ZYX'})
        got=subprocess.run([str(a.binary),str(path),str(out),str(128*1024**2)],capture_output=True,text=True)
        assert got.returncode==0,(name,got.stderr)
        ref=tifffile.imread(path);actual=got.stdout.splitlines()
        digest=hashlib.sha256(str((ref.shape,ref.dtype.str)).encode()+ref.tobytes(order='C')).hexdigest()
        assert actual[0]==ref.dtype.str and actual[1]==digest,(name,actual[:2],ref.dtype.str,digest)
        assert out.read_bytes()==ref.astype('<f8').tobytes()
        out.unlink();cases.append(dict(name=name,status='passed',array_sha256=digest))
for dtype in ['float32','float64']:
    path=a.output/(dtype+'_nan.tif');data=np.ones((3,4,5),dtype=dtype);data.flat[0]=np.nan;tifffile.imwrite(path,data,photometric='minisblack',metadata={'axes':'ZYX'})
    out=path.with_suffix('.f64');got=subprocess.run([str(a.binary),str(path),str(out),str(128*1024**2)],capture_output=True,text=True)
    assert got.returncode==1 and not out.exists();cases.append(dict(name=dtype+'_nonfinite_rejected',status='passed'))
r=dict(status='passed',count=len(cases),cases=cases,binary_sha256=hashlib.sha256(a.binary.read_bytes()).hexdigest(),
       scope='Decoded native sample dtype and NumPy image_digest equivalence, not biological accuracy. NaN samples rejected before review.')
(a.output/'receipt.json').write_text(json.dumps(r,indent=2));print(json.dumps(dict(passed=len(cases))))

