"""Failure-only file publication contracts on the chosen external filesystem.

The size limit applies only to child processes and never fills the disk. Successful
score output is captured in a pipe; the limit therefore targets file writes only.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import resource
import signal
import subprocess
import sys

import yaml


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def limited_file_size():
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--residual-binary', required=True, type=Path)
    p.add_argument('--assignment-binary', required=True, type=Path)
    p.add_argument('--assignment-request', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args()
    a.output = a.output.resolve()
    a.output.mkdir(parents=True, exist_ok=False)
    residual = {'operation': 'perturb', 'spacing_xyz': [1., 1., 1.], 'evaluations': []}
    assignment = json.loads(a.assignment_request.read_text())
    records = []
    failures = []

    def run(name, binary, request, target, limited, expected, preserved=None):
        source = a.output / (name + '.json')
        source.write_text(json.dumps(request, ensure_ascii=False))
        result = subprocess.run([str(binary.resolve()), str(source)], capture_output=True,
                                preexec_fn=limited_file_size if limited else None, timeout=30)
        (a.output / (name + '.stdout')).write_bytes(result.stdout)
        (a.output / (name + '.stderr')).write_bytes(result.stderr)
        partials = list(a.output.glob(target.name + '.*.partial'))
        owned_cleaned = not partials
        protected = preserved() if preserved else not target.exists()
        rejected = result.returncode == 1 and expected in result.stderr + result.stdout
        passed = owned_cleaned and protected and rejected
        row = dict(name=name, passed=passed, exit_code=result.returncode,
                   owned_partial_cleaned=owned_cleaned, destination_preserved=protected,
                   explicitly_rejected=rejected,
                   leftovers=[dict(path=str(p), size=p.stat().st_size, sha256=sha(p)) for p in partials])
        records.append(row)
        if not passed:
            failures.append(name)

    target = a.output / 'residual-limited.yaml'
    sentinel = b'previous complete timing evidence\n'
    target.write_bytes(sentinel)
    request = dict(residual, timing_output=str(target))
    run('residual_failed_write', a.residual_binary, request, target, True,
        b'Could not write native timing audit', lambda: target.read_bytes() == sentinel)

    target = a.output / 'assignment-limited.json'
    request = copy.deepcopy(assignment)
    request['checkpoint_path'] = str(target)
    run('assignment_failed_write', a.assignment_binary, request, target, True,
        b'Could not write complete spatial checkpoint')

    target = a.output / 'residual-publication-directory'
    target.mkdir()
    (target / 'unrelated').write_bytes(sentinel)
    request = dict(residual, timing_output=str(target))
    run('residual_failed_rename', a.residual_binary, request, target, False,
        b'rename', lambda: target.is_dir() and (target / 'unrelated').read_bytes() == sentinel)

    receipt = dict(schema='native_owned_temp_cleanup_v1', status='failed' if failures else 'passed',
                   cases=records, failures=failures,
                   binaries=[dict(path=str(p.resolve()), sha256=sha(p))
                             for p in [a.residual_binary, a.assignment_binary]],
                   request=dict(path=str(a.assignment_request.resolve()), sha256=sha(a.assignment_request)),
                   test_sha256=sha(Path(__file__)),
                   scope='Child-only RLIMIT_FSIZE=1 write rejection and post-fsync failed publication. No dataset run or real disk exhaustion.',
                   command=[sys.executable, '-B', str(Path(__file__).resolve()), *sys.argv[1:]])
    (a.output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(dict(status=receipt['status'], passed=sum(r['passed'] for r in records), total=len(records))))
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
