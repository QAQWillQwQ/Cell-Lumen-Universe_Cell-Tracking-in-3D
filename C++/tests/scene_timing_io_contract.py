#!/usr/bin/env python3
"""Exclusive, atomic timing publication; all artifacts stay in output directory."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import signal
import struct
import subprocess
import sys

import yaml


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    image = args.output/'image.f64'
    data = [1. + math.exp(-((x-4)**2+(y-4)**2+(z-4)**2)/8)
            for z in range(9) for y in range(9) for x in range(9)]
    image.write_bytes(struct.pack('<'+'d'*len(data), *data))
    request = dict(operation='score', image=dict(shape_zyx=[9, 9, 9], raw_f64='image.f64'),
                   spacing=[1., 1., 1.], plans={'a': [dict(cell_id='a', center_xyz=[4., 4., 4.],
                   shape_matrix=[[4., 0., 0.], [0., 4., 0.], [0., 0., 4.]])]},
                   options=dict(background='constant', template='mask'))
    records = []

    def run_case(name, target, *, setup=None, limit_output=False):
        source = args.output/f'{name}.json'
        source.write_text(json.dumps(dict(request, timing_output=str(target)), ensure_ascii=False))
        if setup:
            setup(source)
        before = digest(source)
        def limited():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
        result = subprocess.run([str(args.binary), str(source)], capture_output=True, text=True,
            timeout=30, preexec_fn=limited if limit_output else None)
        (args.output/f'{name}.stdout').write_text(result.stdout)
        (args.output/f'{name}.stderr').write_text(result.stderr)
        assert digest(source) == before, name
        return result

    target = args.output/'completed.yaml'
    result = run_case('completed', target)
    assert result.returncode == 0, result.stderr
    baseline = yaml.safe_load(result.stdout)
    audit = yaml.safe_load(target.read_text())
    assert audit['schema'] == 'native_scene_timing_v1' and audit['status'] == baseline['status']
    backing = list(args.output.glob('.completed.yaml.*.data'))
    assert len(backing) == int(target.is_symlink())
    if target.is_symlink():
        assert os.readlink(target) == backing[0].name and backing[0].is_file()
    records.append(dict(name='completed', status='passed', audit_sha256=digest(target),
                        symlink_fallback=target.is_symlink(),
                        permanent_backing=os.readlink(target) if target.is_symlink() else None))
    if args.baseline:
        source = args.output/'unchanged_score.json'
        source.write_text(json.dumps(request))
        prior = subprocess.run([str(args.baseline), str(source)], capture_output=True, text=True, timeout=30)
        assert prior.returncode == 0 and yaml.safe_load(prior.stdout) == baseline, prior
        records.append(dict(name='unchanged_scoring', status='passed', baseline_sha256=digest(args.baseline)))

    existing = args.output/'existing.yaml'
    existing.write_text('unique existing audit\n')
    before = digest(existing)
    result = run_case('existing_target', existing)
    assert result.returncode == 1 and 'already exists' in result.stderr, result
    assert digest(existing) == before
    records.append(dict(name='existing_target', status='passed', preserved_sha256=before))

    dangling = args.output/'dangling.yaml'
    dangling.symlink_to('nonexistent_original_target')
    assert dangling.is_symlink() and not dangling.exists()
    result = run_case('dangling_target', dangling)
    assert result.returncode == 1 and 'already exists' in result.stderr, result
    assert dangling.is_symlink() and os.readlink(dangling) == 'nonexistent_original_target'
    records.append(dict(name='dangling_target', status='passed', link_target=os.readlink(dangling)))

    source_target = args.output/'request_overlap.json'
    result = run_case('request_overlap', source_target)
    assert result.returncode == 1 and 'already exists' in result.stderr, result
    records.append(dict(name='request_overlap', status='passed', input_sha256=digest(source_target)))
    image_before = digest(image)
    result = run_case('image_overlap', image)
    assert result.returncode == 1 and digest(image) == image_before, result
    records.append(dict(name='image_overlap', status='passed', input_sha256=image_before))

    target = args.output/'partial_failure.yaml'
    result = run_case('partial_write_failure', target, limit_output=True)
    assert result.returncode == 1 and 'Could not write timing audit' in result.stderr, result
    assert not target.exists() and not list(args.output.glob('.partial_failure.yaml.*.data'))
    records.append(dict(name='partial_write_failure', status='passed', final_name_absent=True,
                        owned_partial_removed=True, mechanism='Child RLIMIT_FSIZE=1; stdout remains a pipe'))

    # exec preserves the helper PID, allowing a real request or existing unique
    # file to occupy the exact temporary path without adding production hooks.
    helper = ('import json,os,pathlib,sys; b=pathlib.Path(sys.argv[1]); '
              'root=pathlib.Path(sys.argv[2]); kind=sys.argv[3]; '
              'r=json.loads(sys.argv[4]); target=root/(kind+".yaml"); '
              'partial=root/("."+target.name+"."+str(os.getpid())+".data"); '
              'r["timing_output"]=str(target); '
              'source=partial if kind=="temporary_request_collision" else root/(kind+".json"); '
              'source.write_text(json.dumps(r,ensure_ascii=False)); '
              'partial.write_text("unique preexisting partial") if kind=="existing_partial" else None; '
              'os.execv(str(b),[str(b),str(source)])')
    for kind in ['temporary_request_collision', 'existing_partial']:
        result = subprocess.run([sys.executable, '-B', '-c', helper, str(args.binary),
            str(args.output), kind, json.dumps(request)], capture_output=True, text=True, timeout=30)
        assert result.returncode == 1 and 'Could not create timing audit temporary file' in result.stderr, result
        partials = list(args.output.glob('.'+kind+'.yaml.*.data'))
        assert len(partials) == 1 and not (args.output/(kind+'.yaml')).exists()
        if kind == 'temporary_request_collision':
            expected_request = dict(request, timing_output=str(args.output/(kind+'.yaml')))
            assert partials[0].read_text() == json.dumps(expected_request, ensure_ascii=False)
        else:
            assert partials[0].read_text() == 'unique preexisting partial'
        records.append(dict(name=kind, status='passed', preserved_sha256=digest(partials[0])))

    race_target = args.output/'racing.yaml'
    source = args.output/'racing.json'
    source.write_text(json.dumps(dict(request, timing_output=str(race_target)), ensure_ascii=False))
    processes = [subprocess.Popen([str(args.binary), str(source)], stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True) for _ in range(4)]
    outcomes = [(p.communicate(timeout=30), p.returncode) for p in processes]
    assert sum(code == 0 for _, code in outcomes) == 1 and all(code in [0, 1] for _, code in outcomes), outcomes
    assert all(code == 0 or 'already exists' in stderr or 'without replacement' in stderr
               for (_, stderr), code in outcomes), outcomes
    assert yaml.safe_load(race_target.read_text())['schema'] == 'native_scene_timing_v1'
    assert len(list(args.output.glob('.racing.yaml.*.data'))) == int(race_target.is_symlink())
    records.append(dict(name='concurrent_publish', status='passed', successful_writers=1,
                        rejected_writers=3, final_sha256=digest(race_target)))

    source = args.output/'stdout_failure.json'
    sidecar = args.output/'stdout_failure.yaml'
    source.write_text(json.dumps(dict(request, timing_output=str(sidecar)), ensure_ascii=False))
    # The sidecar must remain unrestricted while only stdout is unavailable.
    read_fd, write_fd = os.pipe(); os.close(read_fd)
    try:
        result = subprocess.run([str(args.binary), str(source)], stdout=write_fd,
                                stderr=subprocess.PIPE, timeout=30)
    finally:
        os.close(write_fd)
    assert result.returncode != 0, result
    assert yaml.safe_load(sidecar.read_text())['schema'] == 'native_scene_timing_v1'
    records.append(dict(name='stdout_failure', status='passed', exit_code=result.returncode,
                        completed_sidecar_sha256=digest(sidecar), mechanism='Pipe reader closed'))
    receipt = dict(schema='native_scene_timing_io_v1', status='passed', passed=len(records),
        cases=records, binary=str(args.binary), binary_sha256=digest(args.binary),
        test_sha256=digest(Path(__file__)), image_sha256=digest(image),
        scope='Timing publication only. Scene scoring formulas and selection policies unchanged.',
        archive_scope='If a final timing file is a symlink, its hidden .data backing is permanent log data. Copy with dereference or preserve both link and data; do not remove the backing as a temporary file.',
        command=[sys.executable, '-B', str(Path(__file__).resolve()), '--binary', str(args.binary),
                 '--output', str(args.output)])
    if args.baseline:
        receipt['command'] += ['--baseline', str(args.baseline)]
    (args.output/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
    print(f'{len(records)} scene timing IO contracts passed')


if __name__ == '__main__':
    main()
