"""Verify native ancestral traversal using actual TIFF pixels and failure paths."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import resource
import signal
import subprocess
import sys

import numpy as np
import tifffile


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compare(actual, expected, path='root'):
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), path
        for key in expected:compare(actual[key], expected[key], path+'.'+key)
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), path
        for i, (a, b) in enumerate(zip(actual, expected)):compare(a, b, path+f'[{i}]')
    elif isinstance(expected, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), path
        assert np.isclose(actual, expected, rtol=2e-12, atol=1e-14), (path, actual, expected)
        if path.endswith('.saddle'):assert (actual > 0) == (expected > 0), path
    else:assert type(actual) is type(expected) and actual == expected, (path, actual, expected)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--scripts', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args();a.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(a.scripts))
    from hayes_tracking.scene_ancestry import ancestral_basin_separation
    z, y, x = np.indices((17, 21, 31))
    separated = np.rint(5000*(np.exp(-((x-7)**2+(y-10)**2+(z-8)**2)/8)
                            +np.exp(-((x-24)**2+(y-10)**2+(z-8)**2)/8))).astype(np.uint16)
    flat = np.full_like(separated, 100)
    for name, image in [('separated', separated), ('flat', flat)]:
        tifffile.imwrite(a.output/f'{name}.tif', image, photometric='minisblack', metadata={'axes': 'ZYX'})
    def body(name, cx, parent=None):
        return dict(cell_id=name, center_xyz=[cx, 10., 8.], shape_matrix=np.diag([4., 4., 4.]).tolist(), parent_id=parent)
    early = [body('A', 7.), body('P', 24.)]
    current = [body('A', 7.), body('B', 22., 'P'), body('C', 26., 'P')]
    lineage = dict(frames=[dict(frame=1, cells=deepcopy(early)), dict(frame=2, cells=deepcopy(early)),
                           dict(frame=3, cells=current)], edges=[])
    for f, from_id, to_id, kind in [(1, 'A', 'A', 'continuation'), (1, 'P', 'P', 'continuation'),
                                   (2, 'A', 'A', 'continuation'), (2, 'P', 'B', 'division'),
                                   (2, 'P', 'C', 'division')]:
        lineage['edges'].append(dict(from_frame=f, from_cell_id=from_id, to_frame=f+1, to_cell_id=to_id, kind=kind))
    base = dict(operation='ancestry', lineage=lineage, frame=4, parents=current, indices=[0, 1],
        spacing=[1., 1., 1.], images={'1': {'tiff': 'separated.tif'}, '2': {'tiff': 'flat.tif'},
                                   '3': {'tiff': 'must_not_read_current.tif'}, '999': {'tiff': 'must_not_read_future.tif'}})
    initial_binary = sha(a.binary);records = []

    def invoke(name, request):
        source = a.output/f'{name}.json';source.write_text(json.dumps(request, ensure_ascii=True))
        digest = sha(source)
        result = subprocess.run([str(a.binary), str(source)], cwd=a.output.parent,
                                text=True, capture_output=True, timeout=30)
        assert sha(source) == digest
        out = a.output/f'{name}.stdout.json';out.write_text(result.stdout)
        err = a.output/f'{name}.stderr.txt';err.write_text(result.stderr)
        return result, json.loads(result.stdout), dict(name=name, request_sha256=digest,
            stdout=str(out), stdout_sha256=sha(out), stderr_sha256=sha(err))

    for name, plan in [('older_positive', {1: separated, 2: flat}),
                       ('all_zero', {1: flat, 2: flat}), ('first_positive', {2: separated})]:
        request = deepcopy(base)
        for frame, image in plan.items():request['images'][str(frame)]['tiff'] = 'flat.tif' if image is flat else 'separated.tif'
        if name == 'first_positive':request['images']['1']['tiff'] = 'must_not_read_older.tif'
        calls = []
        def loader(f):calls.append(f);return plan[f].astype(float)
        expected = ancestral_basin_separation(lineage, 4, current, [0, 1], [1., 1., 1.], loader)
        result, actual, row = invoke(name, request)
        assert result.returncode == 0, actual
        compare(actual, dict(status='evaluated', value=expected))
        assert calls == ([2] if name == 'first_positive' else [2, 1])
        row.update(status='passed', ancestral_frames=calls);records.append(row)

    request = dict(base, indices=[1, 2], images={})
    expected = ancestral_basin_separation(lineage, 4, current, [1, 2], [1., 1., 1.],
        lambda f: (_ for _ in ()).throw(AssertionError('Common mother must not read image')))
    result, actual, row = invoke('common_mother_reads_nothing', request)
    assert result.returncode == 0;compare(actual, dict(status='evaluated', value=expected))
    row.update(status='passed', ancestral_frames=[]);records.append(row)

    for name, changed, status in [
        ('missing_ancestor_image', dict(images={'1': base['images']['1']}), 'invalid_input'),
        ('missing_tiff', dict(images={'2': {'tiff': 'absent.tif'}}), 'invalid_input'),
        ('too_small_image_budget', dict(image_input_limit_bytes=4096), 'resource_limit')]:
        result, actual, row = invoke(name, dict(base, **changed))
        assert result.returncode == 1 and actual['status'] == status and actual.get('reason'), actual
        assert 'value' not in actual
        row.update(status='passed');records.append(row)

    def fail_stdout():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
    with (a.output/'limited_stdout').open('wb') as stream:
        result = subprocess.run([str(a.binary), str(a.output/'older_positive.json')], stdout=stream,
            stderr=subprocess.PIPE, preexec_fn=fail_stdout, timeout=30)
    assert result.returncode == 1 and b'Could not write complete history report' in result.stderr
    records.append(dict(name='stdout_failure', status='passed', mechanism='Child RLIMIT_FSIZE=1'))
    assert sha(a.binary) == initial_binary
    receipt = dict(schema='native_ancestry_cli_contract_v1', status='passed', passed=len(records), cases=records,
        binary=str(a.binary), binary_sha256=initial_binary, test_sha256=sha(__file__),
        reference_source_sha256=sha(a.scripts/'hayes_tracking/scene_ancestry.py'),
        image_hashes={name: sha(a.output/f'{name}.tif') for name in ['separated', 'flat']},
        scope='Small synthetic TIFFs, actual production image loader and BasinEvidence; no injected numeric evidence in CLI. Structural decisions exact; saddle rtol=2e-12/atol=1e-14 and strict sign identical.')
    (a.output/'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(dict(status='passed', passed=len(records))))


if __name__ == '__main__':main()
