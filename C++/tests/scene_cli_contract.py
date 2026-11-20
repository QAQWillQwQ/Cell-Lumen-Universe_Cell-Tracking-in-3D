"""Fail-closed CLI transport checks; all evidence stays in the given directory.

Usage: python -B scene_cli_contract.py BINARY SMALL_REQUEST.yaml EVIDENCE_DIR
The file-size limit is set only in a child process to simulate rejected output
writes. This never fills the real disk or changes limits in the parent process.
"""
import copy
import hashlib
import json
from pathlib import Path
import resource
import signal
import struct
import subprocess
import sys

import yaml

binary, fixture, out = map(Path, sys.argv[1:4])
out.mkdir(parents=True, exist_ok=True)
base = yaml.safe_load(fixture.read_text())
base.pop('timing_output', None)
base['operation'] = 'score'
for transport in ('raw_f64', 'tiff'):
    if transport in base['image']:
        path = Path(base['image'][transport])
        base['image'][transport] = str(path if path.is_absolute() else fixture.parent / path)

cases = []


def run(name, request, expected_code, expected_status=None, stderr_text=None):
    path = out / (name + '.yaml')
    path.write_text(yaml.safe_dump(request, sort_keys=False))
    completed = subprocess.run([str(binary), str(path)], capture_output=True, text=True)
    (out / (name + '.stdout')).write_text(completed.stdout)
    (out / (name + '.stderr')).write_text(completed.stderr)
    assert completed.returncode == expected_code, (name, completed.returncode, completed.stderr, completed.stdout)
    if expected_status is None:
        assert not completed.stdout, (name, 'Invalid transport policy emitted a result')
    else:
        result = yaml.safe_load(completed.stdout)
        assert result['status'] == expected_status, (name, result)
    if stderr_text:
        assert stderr_text in completed.stderr, (name, completed.stderr)
    cases.append(dict(name=name, returncode=completed.returncode, status=expected_status, passed=True))


normal = copy.deepcopy(base)
normal.pop('image_input_limit_bytes', None)
run('missing_input_limit_uses_default', normal, 0, 'scored')

limited = copy.deepcopy(base)
limited['options']['memory_budget_bytes'] = 1
run('scorer_resource_limit_is_failure', limited, 1, 'resource_limit')

invalid = copy.deepcopy(base)
invalid['options']['background'] = 'unknown_model'
run('invalid_model_is_failure', invalid, 1, 'invalid_input')

input_limit = copy.deepcopy(base)
input_limit['image_input_limit_bytes'] = 1
run('image_input_limit_is_failure', input_limit, 1, 'resource_limit')

for index, value in enumerate([0, -1, 1.5, '1024', 'invalid', True, None]):
    request = copy.deepcopy(base)
    request['image_input_limit_bytes'] = value
    request['image'] = dict(shape_zyx=[1, 1, 1], raw_f64=str(out / 'must_not_read_missing_input'))
    run('invalid_input_limit_' + str(index), request, 1, stderr_text='Image input limit')

overflow = copy.deepcopy(base)
shape = overflow['image']['shape_zyx']
count = 1
for n in shape:
    count *= n
huge = out / 'finite_variance_overflow.f64'
huge.write_bytes(struct.pack('<d', 1e308) * count)
overflow['image'] = dict(shape_zyx=shape, raw_f64=str(huge))
run('fit_failure_is_failure', overflow, 1, 'fit_failed')


def deny_regular_file_output():
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))


# The process can calculate a valid report, but stdout's regular-file writes
# fail with EFBIG. Before the CLI flush check, this incorrectly returned zero.
for name, request in [('output_write_failure', normal), ('error_report_write_failure', input_limit)]:
    path = out / (name + '.yaml')
    path.write_text(yaml.safe_dump(request, sort_keys=False))
    with (out / (name + '.truncated')).open('wb') as target:
        completed = subprocess.run([str(binary), str(path)], stdout=target, stderr=subprocess.PIPE,
                                   text=True, preexec_fn=deny_regular_file_output)
    (out / (name + '.stderr')).write_text(completed.stderr)
    assert completed.returncode == 1, (name, completed.returncode, completed.stderr)
    assert 'Could not write complete scene report' in completed.stderr, (name, completed.stderr)
    assert (out / (name + '.truncated')).stat().st_size <= 1
    cases.append(dict(name=name, returncode=completed.returncode, passed=True))

receipt = dict(schema='native_scene_cli_contract_v1', passed=len(cases), failed=0,
               binary=str(binary), binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
               fixture=str(fixture), fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),
               command=[sys.executable, '-B', str(Path(__file__)), str(binary), str(fixture), str(out)],
               test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), cases=cases,
               output_failure_simulation='Child-only RLIMIT_FSIZE=1 with SIGXFSZ ignored; no real disk filling')
(out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(dict(passed=len(cases), failed=0, receipt=str(out / 'receipt.json'))))
