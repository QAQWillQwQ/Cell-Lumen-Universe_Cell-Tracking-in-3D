"""Verify every decoded sample against tifffile; all fixtures stay in evidence directory."""
import argparse,hashlib,json,subprocess
from pathlib import Path
import numpy as np,tifffile
p=argparse.ArgumentParser();p.add_argument('driver',type=Path);p.add_argument('out',type=Path);p.add_argument('--real-tiff',type=Path);p.add_argument('--libtiff',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
rng=np.random.default_rng(20261119);cases=[]
for dtype in ['uint8','uint16','uint32','float32','float64']:
 data=(rng.integers(0,np.iinfo(dtype).max,(3,17,19),dtype=dtype) if dtype.startswith('uint') else rng.normal(size=(3,17,19)).astype(dtype))
 for tiled in [False,True]:
  for compression in [None,'deflate','lzw','packbits']:
   for order in ['<','>']:
    name=f'{dtype}_{tiled}_{compression}_{order=="<"}';path=a.out/(name+'.tif')
    tifffile.imwrite(path,data,photometric='minisblack',tile=(16,16) if tiled else None,rowsperstrip=None if tiled else 5,compression=compression,byteorder=order,metadata={'axes':'ZYX'})
    cases.append((name,path,0,512*1024**2))
white=a.out/'miniswhite.tif';tifffile.imwrite(white,np.arange(3*17*19,dtype=np.uint16).reshape(3,17,19),photometric='miniswhite',metadata={'axes':'ZYX'});cases.append(('miniswhite_raw_values',white,0,512*1024**2))
imagej=a.out/'imagej.tif';tifffile.imwrite(imagej,np.arange(3*17*19,dtype=np.uint16).reshape(3,17,19),imagej=True,metadata={'axes':'ZYX'});cases.append(('imagej_zyx',imagej,0,512*1024**2))
for name,data,kwargs in [
 ('rgb',np.zeros((2,17,19,3),np.uint8),dict(photometric='rgb')),
 ('signed',np.zeros((3,17,19),np.int16),dict(photometric='minisblack')),
 ('orientation',np.zeros((3,17,19),np.uint16),dict(photometric='minisblack',extratags=[(274,'H',1,6,False)])),
 ('time_channels',np.zeros((2,2,17,19),np.uint16),dict(photometric='minisblack',metadata={'axes':'TCYX'})),
 ('ome',np.zeros((3,17,19),np.uint16),dict(photometric='minisblack',ome=True,metadata={'axes':'ZYX'})),
]:
 path=a.out/(name+'.tif');tifffile.imwrite(path,data,**kwargs);cases.append((name,path,1,512*1024**2))
sub=a.out/'subifd.tif'
with tifffile.TiffWriter(sub) as f:
 f.write(np.zeros((17,19),np.uint16),subifds=1);f.write(np.zeros((8,9),np.uint16),subfiletype=1)
cases.append(('subifd',sub,1,512*1024**2))
inc=a.out/'inconsistent.tif'
with tifffile.TiffWriter(inc) as f:f.write(np.zeros((17,19),np.uint16));f.write(np.zeros((18,19),np.uint16))
cases.append(('inconsistent',inc,1,512*1024**2));cases.append(('budget',imagej,3,1024*1024));cases.append(('tiny_budget',imagej,3,100))
truncated=a.out/'truncated.tif';truncated.write_bytes(imagej.read_bytes()[:512]);cases.append(('truncated',truncated,1,512*1024**2))
if a.real_tiff:cases.append(('actual_pos3_f47',a.real_tiff,0,512*1024**2))
results=[]
for name,path,code,budget in cases:
 output=a.out/(name+'.f64');run=subprocess.run([str(a.driver.resolve()),str(path.resolve()),str(output),str(budget)],capture_output=True,text=True)
 record=dict(name=name,tiff=str(path),tiff_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),returncode=run.returncode)
 try:
  assert run.returncode==code,(run.returncode,run.stderr)
  if code==0:
   ref=tifffile.imread(path).astype('<f8');native=np.fromfile(output,dtype='<f8').reshape(tuple(map(int,run.stdout.split())))
   if ref.ndim==2:ref=ref[None]
   assert native.shape==ref.shape,(native.shape,ref.shape)
   assert np.array_equal(native,ref,equal_nan=True),'Decoded samples differ'
   digest=hashlib.sha256(ref.tobytes()).hexdigest();assert hashlib.sha256(output.read_bytes()).hexdigest()==digest,'Byte hashes differ'
   record.update(shape=list(ref.shape),sample_count=ref.size,decoded_f64_sha256=digest,bitwise_equal=True)
   # Reproducible decoded transport cache is removed only after byte verification.
   output.unlink();record['decoded_cache_removed_after_verified_hash']=True
  else:assert not output.exists(),'Failure exposed partial output'
  record['status']='passed'
 except Exception as error:record.update(status='failed',error=str(error),stderr=run.stderr)
 results.append(record)
receipt=dict(passed=sum(r['status']=='passed' for r in results),failed=sum(r['status']=='failed' for r in results),scope='Native TIFF transport parity, not algorithm accuracy',tifffile_version=tifffile.__version__,cases=results,driver_sha256=hashlib.sha256(a.driver.read_bytes()).hexdigest(),libtiff=str(a.libtiff.resolve()),libtiff_sha256=hashlib.sha256(a.libtiff.read_bytes()).hexdigest())
(a.out/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in receipt.items() if k!='cases'},indent=2));print(json.dumps([r for r in results if r['status']=='failed'],indent=2));raise SystemExit(bool(receipt['failed']))
