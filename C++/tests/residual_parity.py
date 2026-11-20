"""Serial Python fixture to native CLI comparison; discrete choices are exact."""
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
    p.add_argument('--fixtures', type=Path, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--atol', type=float, default=3e-12)
    p.add_argument('--rtol', type=float, default=3e-12)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1',
               VECLIB_MAXIMUM_THREADS='1', TMPDIR=str(a.output))
    cases, worst = [], dict(absolute_error=0., path=None, case=None)
    started = time.monotonic()

    for folder in a.fixtures:
        manifest = json.loads((folder / 'receipt.json').read_text())
        for fixture in manifest['fixtures']:
            name = fixture['name']
            request, expected_path = Path(fixture['request']), Path(fixture['expected'])
            artifact_name = folder.name + '__' + name
            output = a.output / (artifact_name + '.yaml')
            stderr = a.output / (artifact_name + '.stderr.log')
            with output.open('w') as out, stderr.open('w') as err:
                result = subprocess.run([str(a.binary), str(request)], stdout=out, stderr=err,
                                        env=env, timeout=60)
            expected = json.loads(expected_path.read_text())
            native = yaml.safe_load(output.read_text())
            differences = []

            def compare(x, y, path=''):
                if isinstance(x, dict):
                    if not isinstance(y, dict) or set(x) != set(y):
                        differences.append(dict(path=path, reason='map keys', expected=list(x), actual=list(y) if isinstance(y, dict) else y)); return
                    for key in x: compare(x[key], y[key], path + '/' + str(key))
                elif isinstance(x, list):
                    if not isinstance(y, list) or len(x) != len(y):
                        differences.append(dict(path=path, reason='list length', expected=len(x), actual=len(y) if isinstance(y, list) else y)); return
                    for i, (left, right) in enumerate(zip(x, y)): compare(left, right, path + '/' + str(i))
                elif isinstance(x, bool) or x is None or isinstance(x, str):
                    if type(x) is not type(y) or x != y:
                        differences.append(dict(path=path, reason='exact scalar', expected=x, actual=y))
                elif isinstance(x, int):
                    if type(y) is not int or x != y:
                        differences.append(dict(path=path, reason='integer count', expected=x, actual=y))
                elif isinstance(x, float):
                    if isinstance(y, bool) or not isinstance(y, (int, float)) or not math.isfinite(y):
                        differences.append(dict(path=path, reason='numeric type', expected=x, actual=y)); return
                    delta = abs(x - y)
                    if delta > worst['absolute_error']:
                        worst.update(absolute_error=delta, path=path, case=name, expected=x, actual=y)
                    if not math.isclose(x, y, abs_tol=a.atol, rel_tol=a.rtol):
                        differences.append(dict(path=path, reason='numeric tolerance', expected=x, actual=y, absolute_error=delta))
                else:
                    raise TypeError(type(x))
            compare(expected, native)
            decisions = []
            fixture_receipt = request.parent / 'fixture.json'
            if fixture_receipt.exists() and isinstance(native, dict) and native.get('status') == 'scored':
                probes = json.loads(fixture_receipt.read_text()).get('comparisons', [])
                py = {e['name']: e['terms']['total'] for e in expected['evaluations']}
                cpp = {e['name']: e['terms']['total'] for e in native['evaluations']}
                for probe in probes:
                    if probe['kind'] == 'screen_accept':
                        decision = lambda scores: scores[probe['after']] < scores[probe['before']] - probe['threshold']
                    else:
                        decision = lambda scores: scores[probe['fitted']] > scores[probe['seed']] + probe['threshold']
                    left, right = decision(py), decision(cpp)
                    decisions.append(dict(probe=probe, python=left, native=right))
                    if left != right:
                        differences.append(dict(path='/comparison_probes', reason='decision mismatch', expected=left, actual=right, probe=probe))
            if result.returncode != 0:
                differences.append(dict(path='/', reason='nonzero CLI exit', actual=result.returncode))
            row = dict(name=name, fixture_group=folder.name, passed=not differences, differences=differences[:40],
                       difference_count=len(differences), decision_probes=decisions,
                       request_sha256=sha(request), reference_sha256=sha(expected_path),
                       output=str(output), output_sha256=sha(output), stderr_bytes=stderr.stat().st_size)
            cases.append(row)
            print(json.dumps(dict(name=name, passed=row['passed'], differences=row['difference_count'],
                                 first=differences[:1])), flush=True)
    receipt = dict(status='passed' if all(c['passed'] for c in cases) else 'failed',
                   binary=str(a.binary), binary_sha256=sha(a.binary),
                   passed=sum(c['passed'] for c in cases), total=len(cases),
                   numerical_tolerance=dict(absolute=a.atol, relative=a.rtol),
                   discrete_contract='Integer occupancy and voxel counts, bool valid, event ordering, decision strings, metadata and threshold decision probes must match exactly.',
                   largest_absolute_error=worst, elapsed_seconds=time.monotonic() - started,
                   fixture_receipts=[dict(path=str(f / 'receipt.json'), sha256=sha(f / 'receipt.json')) for f in a.fixtures],
                   cases=cases)
    (a.output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({k: receipt[k] for k in ('status', 'passed', 'total', 'largest_absolute_error')}))
    return 0 if receipt['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
