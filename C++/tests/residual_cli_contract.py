#!/usr/bin/env python3
"""Small process-boundary tests; no experiment or large image is run."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import resource
import signal
import subprocess
import sys

import numpy as np
import yaml


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('binary', type=Path)
    parser.add_argument('request', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    base = yaml.safe_load(args.request.read_text())
    image = Path(base['image']['raw_f64'])
    if not image.is_absolute():
        image = args.request.parent / image
    base['image']['raw_f64'] = str(image.resolve())
    records = []

    def run(name, request, expected):
        path = args.output / (name + '.yaml')
        path.write_text(yaml.safe_dump(request))
        result = subprocess.run([str(args.binary), str(path)], capture_output=True, text=True, timeout=30)
        (args.output / (name + '.out.yaml')).write_text(result.stdout)
        report = yaml.safe_load(result.stdout)
        assert result.returncode == 1, (name, result.returncode, result.stdout[:300], result.stderr)
        assert report['status'] == expected and report.get('reason'), (name, report)
        assert '.nan' not in result.stdout.lower() and '.inf' not in result.stdout.lower(), (name, report)
        records.append(dict(name=name, status='passed', exit_code=result.returncode, result_status=report['status']))

    for name, values in [('normalization_overflow', np.full((2, 2, 2), 1e308)),
                         ('contrast_overflow', np.resize(np.array([-1e308, 1e308]), tuple(base['image']['shape_zyx'])) )]:
        raw = args.output / (name + '.raw')
        values.astype('<f8').tofile(raw)
        request = copy.deepcopy(base)
        request['image']['raw_f64'] = str(raw.resolve())
        if name == 'normalization_overflow':
            request['image']['shape_zyx'] = list(values.shape)
            request['parent']['center_xyz'] = [0, 0, 0]
            request['parent']['shape_matrix'] = np.diag([100., 100., 100.]).tolist()
            request['candidates'] = []
        run(name, request, 'invalid_input')

    request = copy.deepcopy(base)
    request['memory_budget_bytes'] = 1
    run('roi_memory_limit', request, 'resource_limit')

    for name,value in [('fraction_string', '3.5'), ('exponent_string', '1e3')]:
        request = copy.deepcopy(base)
        request['settings']['screen_voxels'] = value
        run('screen_' + name, request, 'invalid_input')

    request = copy.deepcopy(base)
    request['operation'] = 'pull'
    request['seed'] = [request['parent']]
    request['settings']['step_fractions'] = [0.2]
    request['trace_memory_limit_bytes'] = 1
    run('trace_memory_limit', request, 'resource_limit')

    request = dict(operation='perturb', spacing_xyz=base['spacing_xyz'], evaluations=[
        dict(name='overflow', cell=base['parent'], operation='axis_scale', axis=0, amount=1e308)])
    run('perturb_overflow', request, 'invalid_input')

    request = args.output / 'closed_output.yaml'
    request.write_text(yaml.safe_dump(base))
    def limit_output():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
    with (args.output / 'limited_stdout').open('wb') as output:
        result = subprocess.run([str(args.binary), str(request)], stdout=output, stderr=subprocess.PIPE,
                                preexec_fn=limit_output, timeout=30)
    assert result.returncode != 0 and b'Could not write complete residual report' in result.stderr, result
    records.append(dict(name='output_write_failure', status='passed', exit_code=result.returncode))
    receipt = dict(schema='native_residual_cli_contract_v1', status='passed', cases=records,
                   binary=str(args.binary.resolve()), binary_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest(),
                   test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                   command=[sys.executable, '-B', str(Path(__file__).resolve()), str(args.binary), str(args.request), str(args.output)])
    (args.output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(f'{len(records)}/{len(records)} residual CLI contracts passed')


if __name__ == '__main__':
    main()
