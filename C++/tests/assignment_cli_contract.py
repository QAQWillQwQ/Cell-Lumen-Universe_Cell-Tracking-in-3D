#!/usr/bin/env python3
"""Request preservation and failed-output checks using only a tiny MILP."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('binary', type=Path)
    parser.add_argument('request', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    original = json.loads(args.request.read_text())
    records = []
    for kind in ['same_path', 'symlink', 'hardlink']:
        case = args.output / kind
        case.mkdir()
        source = case / 'request.json'
        target = source if kind == 'same_path' else case / 'checkpoint.json'
        request = dict(original, checkpoint_path=str(target.resolve()))
        source.write_text(json.dumps(request, ensure_ascii=False))
        if kind == 'symlink':
            target.symlink_to(source.name)
            assert target.is_symlink() and os.readlink(target) == source.name
        elif kind == 'hardlink':
            try:
                os.link(source, target)
            except OSError as error:
                if error.errno not in {errno.ENOTSUP, errno.EOPNOTSUPP}:
                    raise
                records.append(dict(name=kind, status='unsupported_filesystem', reason=str(error)))
                continue
        before = digest(source)
        result = subprocess.run([str(args.binary), str(source)], capture_output=True, text=True, timeout=30)
        report = json.loads(result.stdout)
        assert result.returncode == 1 and report['status'] == 'invalid_input', (kind, result.returncode, report)
        assert 'must not overwrite its input request' in report['reason'], (kind, report)
        assert digest(source) == before and digest(target) == before, kind
        records.append(dict(name=kind, status='passed', input_sha256=before,
                            is_symlink=target.is_symlink(),
                            link_target=os.readlink(target) if target.is_symlink() else None))

    source = args.output / 'stdout_failure.json'
    source.write_text(json.dumps(original))
    def limited_output():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
    with (args.output / 'limited_stdout').open('wb') as output:
        result = subprocess.run([str(args.binary), str(source)], stdout=output, stderr=subprocess.PIPE,
                                preexec_fn=limited_output, timeout=30)
    assert result.returncode == 1 and b'Could not write complete assignment report' in result.stderr, result
    records.append(dict(name='stdout_write_failure', status='passed', exit_code=result.returncode,
                        mechanism='Child-only RLIMIT_FSIZE=1, SIGXFSZ ignored; output remains on configured experiment disk'))
    receipt = dict(schema='assignment_cli_contract_v1', status='passed', cases=records,
                   binary=str(args.binary), binary_sha256=digest(args.binary), test_sha256=digest(Path(__file__)),
                   command=[sys.executable, '-B', str(Path(__file__).resolve()), str(args.binary), str(args.request), str(args.output)])
    (args.output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    passed = sum(row['status'] == 'passed' for row in records)
    print(f'{passed} assignment CLI contracts passed; {len(records) - passed} unsupported by filesystem')


if __name__ == '__main__':
    main()
