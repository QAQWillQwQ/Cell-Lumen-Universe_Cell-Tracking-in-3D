"""Compare native assignment contracts without allowing clock noise to hide choices."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import time

import yaml


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--operations', nargs='*', help='Optional limited initial check, e.g. digest constraints containment')
    p.add_argument('--atol', type=float, default=3e-12)
    p.add_argument('--rtol', type=float, default=3e-12)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1',
               VECLIB_MAXIMUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(a.output))
    manifest = json.loads((a.fixtures / 'receipt.json').read_text())
    binary_hash = sha(a.binary)
    rows = []; worst = dict(absolute_error=0., case=None, path=None)
    started = time.monotonic()
    for fixture in manifest['fixtures']:
        request = Path(fixture['request']); expected_path = Path(fixture['expected'])
        assert sha(request) == fixture['request_sha256']
        assert sha(expected_path) == fixture['expected_sha256']
        request_content=request.read_text()
        parsed_request = json.loads(request_content) if request_content.lstrip().startswith('{') else yaml.safe_load(request_content)
        operation = parsed_request['operation']
        if a.operations and operation not in a.operations:
            continue
        name = fixture['name']; output = a.output / (name + '.yaml'); error = a.output / (name + '.stderr.log')
        with output.open('w') as out, error.open('w') as err:
            result = subprocess.run([str(a.binary), str(request)], stdout=out, stderr=err,
                                    env=env, timeout=60)
        expected = json.loads(expected_path.read_text()); differences = []
        try:
            output_content=output.read_text()
            native = json.loads(output_content) if output_content.lstrip().startswith('{') else yaml.safe_load(output_content)
        except (yaml.YAMLError,json.JSONDecodeError) as exc:
            native = None; differences.append(dict(path='/', reason='Invalid CLI YAML', actual=str(exc)))
        if expected['status'] == 'error':
            desired = 'solver_failed' if expected['python_exception'] == 'RuntimeError' else 'invalid_input'
            if result.returncode != 1 or not isinstance(native, dict) or native.get('status') != desired or not native.get('reason'):
                differences.append(dict(path='/', reason='Expected handled rejection',
                    expected=desired, actual=native, returncode=result.returncode))
        else:
            def compare(left, right, path=''):
                if isinstance(left, dict):
                    if not isinstance(right, dict) or set(left) != set(right):
                        differences.append(dict(path=path, reason='Map keys', expected=list(left),
                                                actual=list(right) if isinstance(right, dict) else right)); return
                    for key in left:
                        if key == 'elapsed_seconds' or (key == 'seconds' and path == '/report'):
                            value = right[key]
                            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0.:
                                differences.append(dict(path=path+'/'+key, reason='Clock must be finite and nonnegative', actual=value))
                            continue
                        compare(left[key], right[key], path+'/'+str(key))
                elif isinstance(left, list):
                    if not isinstance(right, list) or len(left) != len(right):
                        differences.append(dict(path=path, reason='List length', expected=len(left),
                                                actual=len(right) if isinstance(right, list) else right)); return
                    for i, (l, r) in enumerate(zip(left, right)):
                        compare(l, r, path+'/'+str(i))
                elif isinstance(left, bool) or left is None or isinstance(left, str):
                    if type(left) is not type(right) or left != right:
                        differences.append(dict(path=path, reason='Exact scalar', expected=left, actual=right))
                elif isinstance(left, int):
                    if type(right) is not int or left != right:
                        differences.append(dict(path=path, reason='Exact integer', expected=left, actual=right))
                elif isinstance(left, float):
                    if isinstance(right, bool) or not isinstance(right, (int, float)) or not math.isfinite(right):
                        differences.append(dict(path=path, reason='Expected finite number', expected=left, actual=right)); return
                    delta = abs(left-right)
                    if delta > worst['absolute_error']:
                        worst.update(absolute_error=delta, case=name, path=path, expected=left, actual=right)
                    exact_matrix = path.startswith('/base_csc/')
                    if (exact_matrix and left != right) or (not exact_matrix and not math.isclose(left, right, abs_tol=a.atol, rel_tol=a.rtol)):
                        differences.append(dict(path=path, reason='Numerical tolerance', expected=left, actual=right, absolute_error=delta))
                else:
                    raise TypeError(type(left))
            compare(expected, native)
            if result.returncode != 0:
                differences.append(dict(path='/', reason='Nonzero successful CLI exit', actual=result.returncode))
            if operation == 'containment' and isinstance(native, dict) and native.get('status') == 'contained':
                # A close floating number is not enough at an exclusion boundary.
                for key in ('qa', 'qb'):
                    if (expected[key] <= 1.) != (native[key] <= 1.):
                        differences.append(dict(path='/'+key, reason='Containment decision differs',
                                                expected=expected[key] <= 1., actual=native[key] <= 1.))
            if isinstance(native, dict) and native.get('status') == 'solved':
                for group, events in [('progress', native['progress']),
                                      ('iterations', native['report']['iterations'])]:
                    times = [e['elapsed_seconds'] for e in events]
                    if any(y < x for x, y in zip(times, times[1:])):
                        differences.append(dict(path='/'+group, reason='Clock events must be monotonic'))
        row = dict(name=name, operation=operation, passed=not differences,
                   differences=differences[:30], difference_count=len(differences),
                   request_sha256=sha(request), expected_sha256=sha(expected_path),
                   output=str(output), output_sha256=sha(output), stderr_bytes=error.stat().st_size)
        rows.append(row)
        print(json.dumps(dict(name=name, passed=row['passed'], differences=len(differences), first=differences[:1])), flush=True)
    assert sha(a.binary) == binary_hash, 'Binary changed during validation'
    receipt = dict(status='passed' if all(r['passed'] for r in rows) else 'failed',
        binary=str(a.binary), binary_sha256=binary_hash, cases=rows,
        passed=sum(r['passed'] for r in rows), total=len(rows), operations_filter=a.operations,
        numerical_tolerance=dict(absolute=a.atol, relative=a.rtol), largest_absolute_error=worst,
        elapsed_seconds=time.monotonic()-started,
        fixture_receipt=dict(path=str(a.fixtures/'receipt.json'),sha256=sha(a.fixtures/'receipt.json')),
        comparison_policy='Exact CSC structure and values; chosen IDs, complete option metadata, iterations, cuts, group audits, digest, statuses, integer counts and progress order are exact. Other computed floats use recorded tolerance. Clock fields are finite, nonnegative and monotonic. Containment boundary decisions are exact.',
        limitations='Component differential only; independent injected-solver tests cover timeout, cancellation, IO and checkpoint recovery.')
    (a.output/'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','passed','total','largest_absolute_error')}))
    return 0 if receipt['status']=='passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
