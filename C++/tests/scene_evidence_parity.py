"""Compare the native scene scorer against the unchanged Python implementation.

Run BINARY SCRIPTS OUTPUT [--prepare-only] [--filter TEXT] [--real REQUEST.yaml]
[--timing]. Fixtures, raw arrays,
Python reports, native reports and differences are kept in OUTPUT on T9.
No main pipeline, GT or ongoing experiment is modified.
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import warnings

import numpy as np
import yaml


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def body(name, center, radii):
    return dict(cell_id=name, center_xyz=list(center),
                shape_matrix=np.diag(np.square(radii)).tolist())


def make_cases(evidence):
    z, y, x = np.indices((17, 36, 48))
    xyz = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
    a = body('a', [14.3, 16.7, 7.8], [5.5, 5., 2.8])
    b = body('b', [32.1, 17.4, 8.2], [5., 4.7, 2.9])
    union = body('union', [23.2, 17., 8.], [15., 6., 3.3])
    one = body('one', [23.1, 17.1, 8.], [7.8, 5.7, 3.])
    inner = [body('inner_a', [19.2, 17., 8.], [5.1, 5.7, 3.]),
             body('inner_b', [27., 17.2, 8.], [5.1, 5.7, 3.])]
    neighbor = body('neighbor', [39.2, 29.1, 10.2], [3.1, 3.3, 2.])
    noise = np.random.default_rng(19112026).normal(0., .4, z.shape)
    background = 20 + .02 * x + .03 * y + .01 * z + noise

    def peak(c):
        return evidence._columns(xyz, c, 'smooth')[:, 1].reshape(z.shape)

    two_image = background + 120 * peak(a) + 100 * peak(b)
    one_image = background + 120 * peak(one)
    plans = {'one': [union], 'two': [a, b]}
    spacing = [1., 1., 2.]
    cases = []

    def add(name, image=two_image, scene=plans, neighbors=(), physical=spacing,
            operation='compare', options=None):
        cases.append(dict(name=name, image=np.asarray(image),
                          request=dict(operation=operation, plans=copy.deepcopy(scene),
                                       neighbors=copy.deepcopy(list(neighbors)),
                                       spacing=copy.deepcopy(physical), options=options or {})))

    add('separated_compare', options={'selected_name': 'one'})
    add('single_internal_peaks', one_image, {'one': [one], 'two': inner},
        options={'selected_name': 'one'})
    add('background_ambiguous', background, options={'selected_name': 'one'})
    for bg, template in evidence.MODELS:
        add(f'score_{bg}_{template}', operation='score',
            options=dict(background=bg, template=template))
        add(f'small_chunks_{bg}_{template}', neighbors=[neighbor], operation='score',
            physical=[.7, 1.3, 3.4],
            options=dict(background=bg, template=template, extent=1.4, chunk_voxels=257))
    add('intensity_scale_offset', 3.5 * two_image - 27,
        {'two': [b, a], 'one': [union]}, options={'selected_name': 'one'})
    add('neighbor_signal', two_image + 60 * peak(neighbor), neighbors=[neighbor],
        options={'selected_name': 'one'})
    alias = copy.deepcopy(one)
    alias['cell_id'] = 'other_identity'
    alias['shape_matrix'][0][1] = -0.
    same = {'left': [one], 'right': [alias]}
    add('same_geometry_no_prior', one_image, same, options={'selected_name': 'right'})
    add('same_geometry_unique_prior', one_image, same,
        options={'selected_name': 'right', 'motion_priors': {'left': .1, 'right': .2}})
    add('same_geometry_tied_prior', one_image, same,
        options={'selected_name': 'right', 'motion_priors': {'left': .2, 'right': .2}})
    add('same_geometry_required_rejected', one_image, same,
        options={'required_dominance': ['left', 'right']})
    for required in (['one', 'two'], ['two', 'one']):
        add('required_' + '_'.join(required), options={'selected_name': 'one',
                                                     'required_dominance': required})
    add('same_geometry_different_counts', two_image, {'single': [a], 'duplicate': [a, a]},
        neighbors=[a], options={'selected_name': 'single'})
    add('absent_scene', two_image, {'absent': [], 'present': [a]},
        neighbors=[b], options={'selected_name': 'present'})
    add('single_plan', two_image, {'only': [a, b]}, options={'selected_name': 'only'})
    add('extreme_spacing', physical=[5e307, 5e307, 1e308], operation='score')
    add('flat', np.ones_like(two_image), operation='score')
    add('flat_compare', np.ones_like(two_image), options={'selected_name': 'one'})
    add('outside', scene={'far': [body('far', [1e100] * 3, [2.] * 3)]}, operation='score')
    add('outside_compare', scene={'far': [body('far', [1e100] * 3, [2.] * 3)]},
        options={'selected_name': 'far'})
    add('few_blocks', np.arange(8.).reshape(2, 2, 2),
        {'tiny': [body('tiny', [1.] * 3, [1.] * 3)]}, physical=[1.] * 3, operation='score')
    zz, yy, xx = np.indices((1, 31, 35))
    thin_image = 10 + .01 * xx + .02 * yy + 2 * np.exp(-((xx-12)**2 + (yy-15)**2) / 20)
    thin_a = body('thin_a', [12.2, 15.4, 0.], [5., 5., .7])
    thin_b = body('thin_b', [22.3, 18.1, 0.], [4., 4., .8])
    for template in ('mask', 'smooth'):
        add('rank_deficient_' + template, thin_image, {'one': [thin_a], 'two': [thin_a, thin_b]},
            physical=[1.] * 3, operation='score',
            options=dict(background='quadratic', template=template, chunk_voxels=31, extent=1.7))
    add('budget_rejection', operation='score', options={'memory_budget_bytes': 1})
    add('budget_rejection_compare', options={'selected_name': 'one', 'memory_budget_bytes': 1})
    exact_budget = evidence.score_scenes(two_image, plans, [], spacing)['estimated_peak_bytes']
    add('budget_one_byte_below_estimate', operation='score',
        options={'memory_budget_bytes': exact_budget - 1})
    add('budget_equal_to_estimate', operation='score', options={'memory_budget_bytes': exact_budget})
    for i, bad in enumerate((0, -1, 1.5, True)):
        add('invalid_budget_' + str(i), operation='score', options={'memory_budget_bytes': bad})
        add('invalid_chunk_' + str(i), operation='score', options={'chunk_voxels': bad})
    add('invalid_spacing', physical=[1., 0., 2.], operation='score')
    add('invalid_selected', options={'selected_name': 'unknown'})
    add('invalid_required', options={'required_dominance': ['one', 'unknown']})
    add('invalid_prior', options={'motion_priors': {'one': 1.}})
    add('invalid_extent', operation='score', options={'extent': 0.})
    add('invalid_model', operation='score', options={'background': 'cubic'})
    add('invalid_no_plans', scene={}, operation='score')
    add('invalid_empty_bodies', scene={'empty': []}, operation='score')
    add('invalid_empty_image', np.zeros((0, 1, 1)), operation='score')
    nonfinite = two_image.copy()
    nonfinite[8, 17, 23] = np.nan
    add('invalid_nonfinite_image', nonfinite, operation='score')
    add('overflow_variance', np.full_like(two_image, 1e308), operation='score')
    invalid_geometry = copy.deepcopy(plans)
    invalid_geometry['one'][0]['shape_matrix'][0][0] = -1.
    add('invalid_geometry', scene=invalid_geometry, operation='score')
    add('quoted_scene_names', scene={'123': [a], '1e6': [b], 'yes': [union], '2026-11-19': [a, b]},
        neighbors=[dict(neighbor, cell_id='123')], operation='score')
    # Keep every name a string across the YAML request and report. Generate the
    # image here, so this interface regression never relies on an old run's cache.
    interface_names = ('true', 'false', 'null', '~', '0', '1.5', '1e6',
                       '2026-11-19', 'a:b', ' with space ', '\u4e2d\u6587')
    interface_neighbors = []
    for shift, name in enumerate(('true', 'null', '2026-11-19'), 1):
        item = copy.deepcopy(a)
        item['cell_id'] = name
        item['center_xyz'][0] += shift
        interface_neighbors.append(item)
    add('string_interface_roundtrip', scene={name: [a] for name in interface_names},
        neighbors=interface_neighbors, options={'selected_name': 'null'})
    add('invalid_numeric_scene_name', scene={123: [a]}, operation='score')
    add('invalid_boolean_scene_name', scene={True: [a]}, operation='score')
    add('invalid_date_scene_name', scene={datetime.date(2026, 11, 19): [a]}, operation='score')
    add('invalid_empty_scene_name', scene={'': [a]}, operation='score')
    asymmetric = copy.deepcopy(plans)
    asymmetric['one'][0]['shape_matrix'][0][1] = .2
    add('invalid_asymmetric_shape', scene=asymmetric, operation='score')
    add('invalid_spacing_length', physical=[1., 2.], operation='score')
    add('invalid_spacing_nonfinite', physical=[1., 1., float('inf')], operation='score')
    add('boolean_extent_allowed', operation='score', options={'extent': True})
    add('string_extent_rejected', operation='score', options={'extent': '2.0'})
    numeric_name_scene = {'123': [union], 'two': [a, b]}
    add('numeric_selected_not_string_name', scene=numeric_name_scene, options={'selected_name': 123})
    add('numeric_required_not_string_name', scene=numeric_name_scene,
        options={'required_dominance': [123, 'two']})
    add('quoted_required_string_name', scene=numeric_name_scene,
        options={'required_dominance': ['123', 'two']})
    add('boolean_motion_prior_allowed', one_image, same,
        options={'selected_name': 'left', 'motion_priors': {'left': True, 'right': False}})
    add('numeric_motion_key_not_string_name', scene=numeric_name_scene,
        options={'motion_priors': {123: .1, 'two': .2}})
    add('nonfinite_motion_prior_rejected', options={'motion_priors': {'one': float('inf'), 'two': 0.}})
    for kind, value in [('string', '3'), ('integral_float', 3.)]:
        add('invalid_budget_type_' + kind, operation='score', options={'memory_budget_bytes': value})
        add('invalid_chunk_type_' + kind, operation='score', options={'chunk_voxels': value})
    # These low-contrast alternatives exercise scores near the decision boundary.
    # They are not tuned to a desired answer: Python is the fixed reference.
    for amplitude in (0., .25, .5, 1., 2., 4., 8., 16.):
        add('weak_second_peak_' + str(amplitude), background + 120 * peak(a) + amplitude * peak(b),
            {'one': [a], 'two': [a, b]}, options={'selected_name': 'one'})
    # Fixed synthetic intensities bracketing Python's all-model decision gate.
    # These values only define test images; they are never inference parameters.
    for name, amplitude in [('below', 15.172370910644531), ('above', 15.172378540039062)]:
        add('decision_boundary_' + name, background + 120 * peak(a) + amplitude * peak(b),
            {'one': [a], 'two': [a, b]}, options={'selected_name': 'one'})
    return cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('binary', type=Path)
    parser.add_argument('scripts', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--filter', default='')
    parser.add_argument('--real', type=Path, action='append', default=[])
    parser.add_argument('--timing', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    # Other developers may rebuild the candidate while this suite is running.
    # Bind every case to one immutable binary copy instead of mixing versions.
    binary = args.output / 'native_under_test'
    binary_hash = None
    if not args.prepare_only:
        shutil.copy2(args.binary, binary)
        binary_hash = digest(binary)
    sys.path.insert(0, str(args.scripts))
    from hayes_tracking import scene_evidence as evidence
    cases = make_cases(evidence)
    for real_path in args.real:
        request = yaml.safe_load(real_path.read_text())
        if 'tiff' in request['image']:
            import tifffile
            image = tifffile.imread(request['image']['tiff'])
            preserve_transport = True
        else:
            image = np.fromfile(request['image']['raw_f64'], dtype='<f8').reshape(request['image']['shape_zyx'])
            preserve_transport = False
        cases.append(dict(name='real_' + real_path.stem, image=image, request=request,
                          preserve_transport=preserve_transport))
    cases = [c for c in cases if args.filter in c['name']]
    records = []
    numerical = dict(count=0, maximum_absolute=0., maximum_relative=0.)
    ignored_messages = []

    def compare(expected, actual, path='', error_context=False):
        if isinstance(expected, dict):
            if not isinstance(actual, dict) or set(expected) != set(actual):
                raise AssertionError((path, 'keys', sorted(expected, key=repr),
                                      sorted(actual, key=repr) if isinstance(actual, dict) else actual))
            error_context = error_context or expected.get('status') in ('invalid_input', 'fit_failed')
            for key in expected:
                if key == 'reason' and error_context:
                    if not isinstance(actual[key], str) or not actual[key]:
                        raise AssertionError((path + '/' + key, 'missing diagnostic'))
                    if expected[key] != actual[key]:
                        ignored_messages.append(dict(case=name, path=path + '/reason',
                                                     python=expected[key], native=actual[key]))
                    continue
                compare(expected[key], actual[key], path + '/' + key, error_context)
        elif isinstance(expected, (tuple, list)):
            if not isinstance(actual, (tuple, list)) or len(expected) != len(actual):
                raise AssertionError((path, 'list length', len(expected), actual))
            for i, (left, right) in enumerate(zip(expected, actual)):
                compare(left, right, path + '/' + str(i), error_context)
        elif isinstance(expected, bool):
            if not isinstance(actual, bool) or expected != actual:
                raise AssertionError((path, 'boolean', expected, actual))
        elif isinstance(expected, (int, np.integer)):
            if isinstance(actual, bool) or not isinstance(actual, int) or expected != actual:
                raise AssertionError((path, 'integer', expected, actual))
        elif isinstance(expected, (float, np.floating)):
            if isinstance(actual, bool) or not isinstance(actual, (int, float)):
                raise AssertionError((path, 'numeric type', expected, actual))
            absolute = abs(float(expected) - actual)
            relative = absolute / max(abs(float(expected)), abs(actual), 1e-300)
            numerical['count'] += 1
            for metric, value in [('maximum_absolute', absolute), ('maximum_relative', relative)]:
                if value > numerical[metric]:
                    numerical[metric] = value
                    numerical[metric + '_location'] = dict(case=name, path=path, python=float(expected), native=actual)
            if not np.isclose(expected, actual, rtol=5e-9, atol=5e-10, equal_nan=False):
                raise AssertionError((path, 'numeric difference', float(expected), actual))
        elif expected != actual:
            raise AssertionError((path, 'value', expected, actual))

    for case in cases:
        name = case['name']
        image = np.asarray(case['image']) if case.get('preserve_transport') else np.asarray(case['image'], dtype='<f8', order='C')
        request = copy.deepcopy(case['request'])
        case_dir = args.output / name
        case_dir.mkdir(exist_ok=True)
        if case.get('preserve_transport'):
            raw_path = Path(request['image']['tiff'])
        else:
            raw_path = case_dir / 'image.f64'
            image.tofile(raw_path)
            request['image'] = dict(shape_zyx=list(image.shape), raw_f64=str(raw_path))
        if args.timing:
            request['timing_output'] = str(case_dir / 'timing.yaml')
        request_path = case_dir / 'request.yaml'
        request_path.write_text(yaml.safe_dump(request, sort_keys=False))
        row = dict(name=name, operation=request['operation'],
                   request_sha256=digest(request_path), image_sha256=digest(raw_path))
        if args.prepare_only:
            row['status'] = 'prepared'
            records.append(row)
            continue
        tick = time.monotonic()
        opts = request['options']
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            if request['operation'] == 'score':
                expected = evidence._score_scenes_chunked(image, request['plans'], request['neighbors'],
                                                         request['spacing'], **opts)
            else:
                expected = evidence.compare_scenes(image, request['plans'], request['neighbors'],
                                                    request['spacing'], **opts)
        row['python_seconds'] = time.monotonic() - tick
        (case_dir / 'python.json').write_text(json.dumps(expected, indent=2, allow_nan=False))
        tick = time.monotonic()
        result = subprocess.run([str(binary), str(request_path)], capture_output=True, text=True,
                                timeout=180, env=dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                                                     VECLIB_MAXIMUM_THREADS='1', MKL_NUM_THREADS='1'))
        row['native_seconds'] = time.monotonic() - tick
        (case_dir / 'native.yaml').write_text(result.stdout)
        if result.stderr:
            (case_dir / 'native.stderr').write_text(result.stderr)
        try:
            # Failure reports remain fully comparable, but must also signal
            # failure to a caller so it cannot publish incomplete computation.
            expected_exit = 1 if expected.get('status') in (
                'invalid_input', 'fit_failed', 'resource_limit') else 0
            if result.returncode != expected_exit:
                raise AssertionError(('exit', result.returncode, 'expected',
                                      expected_exit, result.stderr))
            row['returncode'] = result.returncode
            actual = yaml.safe_load(result.stdout)
            if isinstance(actual, dict):
                row.update(native_result_status=actual.get('status'),
                           native_selected_name=actual.get('selected_name'),
                           native_changed=actual.get('changed'))
            compare(expected, actual)
            if args.timing:
                timing_path = Path(request['timing_output'])
                timing = yaml.safe_load(timing_path.read_text())
                assert timing['status'] == expected['status'], 'Timing status differs from report'
                assert all(np.isfinite(timing[key]) and timing[key] >= 0 for key in
                           ('image_read_seconds', 'algorithm_seconds', 'elapsed_before_output_seconds'))
                model_times = timing['models']
                if request['operation'] == 'compare':
                    reports = expected.get('model_reports', [])
                    assert [(m['background'], m['template'], m['status']) for m in model_times] == [
                        (m['background'], m['template'], m['status']) for m in reports], 'Timing model ledger mismatch'
                assert all(np.isfinite(m['seconds']) and m['seconds'] >= 0 for m in model_times)
                assert sum(m['seconds'] for m in model_times) <= timing['algorithm_seconds'], 'Model times exceed algorithm time'
                assert timing['image_read_seconds'] + timing['algorithm_seconds'] <= timing['elapsed_before_output_seconds'], 'Stage times exceed elapsed time'
                row['timing_verified'] = True
                row['timing_sha256'] = digest(timing_path)
            row.update(status='passed', result_status=expected['status'],
                       selected_name=expected.get('selected_name'), changed=expected.get('changed'))
        except (AssertionError, yaml.YAMLError) as exc:
            row.update(status='failed', difference=str(exc), result_status=expected.get('status'))
            print(json.dumps(row, ensure_ascii=False), flush=True)
        records.append(row)
    receipt = dict(schema='native_scene_parity_v1', passed=sum(r['status'] == 'passed' for r in records),
                   failed=sum(r['status'] == 'failed' for r in records), prepared=args.prepare_only,
                   cases=records, numerical=numerical, tolerance=dict(rtol=5e-9, atol=5e-10),
                   exact_fields='All keys, selected names, statuses, booleans, integers, strings except diagnostic wording of invalid_input or fit_failed',
                   diagnostic_wording_differences=ignored_messages,
                   binary=str(binary), source_binary=str(args.binary), binary_sha256=binary_hash,
                   reference=dict(path=str(Path(evidence.__file__)), sha256=digest(evidence.__file__)),
                   scope='Module equivalence only; does not validate full tracking, segmentation, lineage or biological accuracy.')
    (args.output / 'parity_receipt.json').write_text(json.dumps(receipt, indent=2, allow_nan=False))
    if not args.prepare_only and digest(binary) != binary_hash:
        raise RuntimeError('Frozen native test binary changed during suite')
    print(json.dumps({k: receipt[k] for k in ('passed', 'failed', 'prepared', 'numerical')}, indent=2), flush=True)
    return bool(receipt['failed'])


if __name__ == '__main__':
    raise SystemExit(main())
