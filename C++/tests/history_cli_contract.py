#!/usr/bin/env python3
"""Actual TIFF to native history traversal, plus explicit transport failures."""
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
import tifffile


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compare(actual, expected, path='root'):
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), path
        for key in expected:
            compare(actual[key], expected[key], f'{path}.{key}')
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), path
        for index, (left, right) in enumerate(zip(actual, expected)):
            compare(left, right, f'{path}[{index}]')
    elif isinstance(expected, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), path
        assert np.isclose(actual, expected, rtol=2e-12, atol=1e-14), (path, actual, expected)
        if path.endswith('.saddle'):
            assert (actual > 0) == (expected > 0), path
    else:
        assert type(actual) is type(expected) and actual == expected, (path, actual, expected)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--scripts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.scripts))
    from hayes_tracking.scene_persistence import historical_basin_separation
    z, y, x = np.indices((17, 21, 31))
    separated = np.rint(5000 * (np.exp(-((x-7)**2+(y-10)**2+(z-8)**2)/8)
                               + np.exp(-((x-24)**2+(y-10)**2+(z-8)**2)/8))).astype(np.uint16)
    flat = np.full_like(separated, 100)
    for name, image in [('separated', separated), ('flat', flat)]:
        tifffile.imwrite(args.output/f'{name}.tif', image, photometric='minisblack', metadata={'axes': 'ZYX'})
    cells = [dict(cell_id=name, center_xyz=[cx, 10., 8.], shape_matrix=np.diag([4., 4., 4.]).tolist(),
                  initialization='human_reviewed_boundary') for name, cx in [('a', 7.), ('b', 24.)]]
    frame2 = copy.deepcopy(cells)
    for cell in frame2:
        cell.pop('initialization')
    lineage = dict(frames=[dict(frame=1, cells=cells), dict(frame=2, cells=frame2)],
                   edges=[dict(from_frame=1, from_cell_id=cell['cell_id'], to_frame=2,
                               to_cell_id=cell['cell_id'], kind='continuation') for cell in cells])
    base = dict(operation='history', lineage=lineage, frame=3, parents=frame2, indices=[0, 1],
                spacing=[1., 1., 1.], images={'1': {'tiff': 'separated.tif'}, '2': {'tiff': 'flat.tif'},
                                             '999': {'tiff': 'must_not_be_read.tif'}})
    records = []

    def invoke(name, request):
        source = args.output/f'{name}.json'
        source.write_text(json.dumps(request, ensure_ascii=False))
        before = sha(source)
        run = subprocess.run([str(args.binary), str(source)], cwd=args.output.parent,
                             capture_output=True, text=True, timeout=30)
        assert sha(source) == before
        (args.output/f'{name}.stdout.json').write_text(run.stdout)
        (args.output/f'{name}.stderr.txt').write_text(run.stderr)
        report = json.loads(run.stdout)
        return run, report, source

    for name, image in [('historical_walk', separated), ('reviewed_contact', flat)]:
        request = copy.deepcopy(base)
        if name == 'reviewed_contact':
            request['images']['1']['tiff'] = 'flat.tif'
        expected = historical_basin_separation(lineage, 3, frame2, [0, 1], [1., 1., 1.],
            lambda frame: flat.astype(float) if frame == 2 else image.astype(float))
        run, report, source = invoke(name, request)
        assert run.returncode == 0, report
        compare(report, dict(status='evaluated', value=expected))
        assert [record['frame'] for record in report['value']['frames']] == [2, 1]
        records.append(dict(name=name, status='passed', request_sha256=sha(source),
                            frames_read=[2, 1], unused_frame_path_not_read=True))

    for value in [-1, 0, 1.5, '1000', True]:
        name = f'invalid_limit_{type(value).__name__}_{value}'
        request = dict(base, image_input_limit_bytes=value)
        run, report, source = invoke(name, request)
        assert run.returncode == 1 and report['status'] == 'invalid_input' and report.get('reason'), report
        assert 'value' not in report
        records.append(dict(name=name, status='passed', request_sha256=sha(source)))
    run, report, source = invoke('too_small_limit', dict(base, image_input_limit_bytes=4096))
    assert run.returncode == 1 and report['status'] == 'resource_limit' and report.get('reason'), report
    assert 'value' not in report
    records.append(dict(name='too_small_limit', status='passed', request_sha256=sha(source)))
    for name, images in [('missing_frame', {'1': base['images']['1']}),
                         ('missing_tiff', {'2': {'tiff': 'does_not_exist.tif'}})]:
        run, report, source = invoke(name, dict(base, images=images))
        assert run.returncode == 1 and report['status'] == 'invalid_input' and report.get('reason'), report
        assert 'value' not in report
        records.append(dict(name=name, status='passed', request_sha256=sha(source)))

    run, report, source = invoke('explicit_boolean_only', dict(base, observed_division_endpoints='true'))
    assert run.returncode == 1 and report['status'] == 'invalid_input', report
    assert 'explicit boolean' in report['reason'] and 'value' not in report, report
    records.append(dict(name='explicit_boolean_only', status='passed', request_sha256=sha(source)))
    from hayes_tracking.scene_contact import _positive_bodies
    request = dict(operation='positive_bodies', weights=[1.], bodies=2147483647, perbody=2)
    run, report, source = invoke('coefficient_count_no_overflow', request)
    assert run.returncode == 0, report
    compare(report, dict(status='evaluated', value=_positive_bodies([1.], 2147483647, 2)))
    records.append(dict(name='coefficient_count_no_overflow', status='passed', request_sha256=sha(source)))
    from hayes_tracking.scene_component import _support
    evidence = dict(status='needs_review', model_reports=[
        dict(status='scored', background=background, template=template,
             plans={'a': dict(body_count=2, target_weights=[1., 1.],
                              cv_fits=[dict(body_weights=[1., 1.]), dict(body_weights=[1., 1.])])})
        for background in ['constant', 'affine', 'quadratic'] for template in ['mask', 'smooth']])
    run, report, source = invoke('fold_count_no_overflow', dict(operation='body_support', evidence=evidence,
                                                              name='a', count=2147483647))
    assert run.returncode == 0, report
    compare(report, dict(status='evaluated', value=_support(evidence, 'a', 2147483647)))
    records.append(dict(name='fold_count_no_overflow', status='passed', request_sha256=sha(source)))
    for bodies, perbody in [(0, 1), (-1, -1)]:
        name = f'invalid_dimensions_{bodies}_{perbody}'
        run, report, source = invoke(name, dict(operation='positive_bodies', weights=[], bodies=bodies, perbody=perbody))
        assert run.returncode == 1 and report['status'] == 'invalid_input' and report.get('reason'), report
        assert 'value' not in report
        records.append(dict(name=name, status='passed', request_sha256=sha(source)))

    def limited_output():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
    with (args.output/'limited_stdout').open('wb') as stream:
        run = subprocess.run([str(args.binary), str(args.output/'historical_walk.json')],
            stdout=stream, stderr=subprocess.PIPE, preexec_fn=limited_output, timeout=30)
    assert run.returncode == 1 and b'Could not write complete history report' in run.stderr, run
    records.append(dict(name='stdout_write_failure', status='passed', mechanism='Child RLIMIT_FSIZE=1'))
    receipt = dict(schema='native_history_cli_contract_v1', status='passed', passed=len(records),
        cases=records, binary=str(args.binary), binary_sha256=sha(args.binary), test_sha256=sha(__file__),
        image_sha256={name: sha(args.output/f'{name}.tif') for name in ['separated', 'flat']},
        python_sources={name: sha(args.scripts/name) for name in ['hayes_tracking/scene_persistence.py',
                                                               'hayes_joint/physical_evidence.py']},
        scope='Real TIFF decoding and original history traversal plus basin scoring. No injected basin callbacks in native production CLI.',
        input_budget_scope='Single decoded TIFF and loader workspace; basin workspace and process RSS are separate.',
        command=[sys.executable, '-B', str(Path(__file__).resolve()), '--binary', str(args.binary),
                 '--scripts', str(args.scripts), '--output', str(args.output)])
    (args.output/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
    print(f'{len(records)} history TIFF and CLI contracts passed')


if __name__ == '__main__':
    main()
