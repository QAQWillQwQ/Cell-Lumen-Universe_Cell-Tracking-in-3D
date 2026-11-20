"""Real small MILP checkpoint interchange, never a fabricated run checkpoint."""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import yaml


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2)+'\n')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--python-source',type=Path,required=True)
    p.add_argument('--fixtures',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('reference_assignment_interop',a.python_source)
    rt=importlib.util.module_from_spec(spec);sys.modules[spec.name]=rt;spec.loader.exec_module(rt)
    original=a.fixtures/'external_conflict_cuts/request.json'
    request=json.loads(original.read_text())
    expected_ids=['a','safe']; evidence=[]
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',
             VECLIB_MAXIMUM_THREADS='1',TMPDIR=str(a.output),PYTHONDONTWRITEBYTECODE='1')
    binary_hash=sha(a.binary)

    def python_solve(checkpoint, callback=None):
        calls=[]; actual=rt.milp
        def observed(*args,**kwargs):
            matrix=kwargs['constraints'].A
            calls.append(dict(shape=list(matrix.shape),indptr=matrix.indptr.tolist(),
                              indices=matrix.indices.tolist(),data=matrix.data.tolist()))
            return actual(*args,**kwargs)
        with patch.object(rt,'milp',side_effect=observed):
            chosen,report=rt.solve_options(request['parents'],request['candidates'],request['options'],
                seconds=request['seconds'],checkpoint_path=checkpoint,on_progress=callback)
        assert [o['hypothesis_id'] for o in chosen]==expected_ids and report['mip_gap']==0.
        return chosen,report,calls

    def native_solve(name, checkpoint):
        r=copy.deepcopy(request);r['checkpoint_path']=str(checkpoint)
        rp=a.output/(name+'.request.json');dump(rp,r)
        op=a.output/(name+'.stdout.yaml');ep=a.output/(name+'.stderr.log')
        with op.open('w') as out,ep.open('w') as err:
            result=subprocess.run([str(a.binary),str(rp)],stdout=out,stderr=err,env=env,timeout=60)
        content=op.read_text()
        native=json.loads(content) if content.lstrip().startswith('{') else yaml.safe_load(content)
        assert result.returncode==0 and native['status']=='solved',(result.returncode,native)
        assert [o['hypothesis_id'] for o in native['chosen']]==expected_ids
        assert native['report']['mip_gap']==0.
        evidence.append(dict(name=name,request=str(rp),request_sha256=sha(rp),
                             output=str(op),output_sha256=sha(op),stderr_bytes=ep.stat().st_size))
        return native

    # The original Python solver reaches and saves an actual geometric cut,
    # then an explicit callback interrupts at its documented safe boundary.
    checkpoint=a.output/'python_cancelled.json'
    def interrupt(event):
        if event['status']=='cuts_added':raise InterruptedError('Synthetic test pauses after real saved cuts')
    try:
        python_solve(checkpoint,interrupt)
        raise AssertionError('Python synthetic checkpoint did not interrupt')
    except InterruptedError:
        pass
    saved=json.loads(checkpoint.read_text())
    assert saved['status']=='cuts_added' and saved['pairs']==[[0,1]] and len(saved['iterations'])==1
    snapshot=a.output/'python_cancelled_seed.json';snapshot.write_bytes(checkpoint.read_bytes())
    native=native_solve('python_to_native_resume',checkpoint)
    assert native['report']['resumed_from_checkpoint']
    assert len(native['report']['iterations'])==2
    assert native['report']['pair_constraints_added']==1
    assert native['progress'][0]['status']=='resumed'
    first_complete=a.output/'python_to_native_complete.json';first_complete.write_bytes(checkpoint.read_bytes())
    native=native_solve('native_completed_resolve',checkpoint)
    assert native['report']['resumed_from_checkpoint'] and len(native['report']['iterations'])==3
    assert native['report']['objective']==3.

    # A separately created native checkpoint must be readable by the original
    # Python implementation. A completion flag must never bypass MILP.
    native_checkpoint=a.output/'native_created.json'
    native=native_solve('native_new_checkpoint',native_checkpoint)
    assert not native['report']['resumed_from_checkpoint'] and len(native['report']['iterations'])==2
    native_seed=a.output/'native_created_seed.json';native_seed.write_bytes(native_checkpoint.read_bytes())
    chosen,report,calls=python_solve(native_checkpoint)
    assert report['resumed_from_checkpoint'] and len(calls)==1
    assert len(report['iterations'])==3 and calls[0]['shape']==[5,3]
    assert json.loads(native_checkpoint.read_text())['status']=='complete'
    python_result=a.output/'native_to_python_resume.json'
    dump(python_result,dict(chosen=chosen,report=report,milp_calls=calls))
    assert sha(a.binary)==binary_hash
    receipt=dict(status='passed',binary=str(a.binary),binary_sha256=binary_hash,
        python_source=str(a.python_source),python_source_sha256=sha(a.python_source),
        original_request=str(original),original_request_sha256=sha(original),
        checks=dict(python_real_cut_then_callback_interrupt=True,python_to_native_resume=True,
                    native_completed_checkpoint_resolved=True,native_to_python_resume=True,
                    python_completed_checkpoint_milp_calls=len(calls)),native_runs=evidence,
        checkpoints=[dict(path=str(path),sha256=sha(path)) for path in (snapshot,first_complete,native_seed,native_checkpoint)],
        python_output=dict(path=str(python_result),sha256=sha(python_result)),
        scope='Small three-option synthetic assignment using real solvers; no production checkpoints changed or fabricated.')
    dump(a.output/'receipt.json',receipt)
    print(json.dumps(dict(status='passed',checks=receipt['checks'])))


if __name__=='__main__':main()
