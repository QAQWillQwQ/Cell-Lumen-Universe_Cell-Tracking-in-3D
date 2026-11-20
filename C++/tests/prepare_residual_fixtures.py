"""Build small, reproducible Domain score fixtures without running tracking."""
import argparse
import copy
import gzip
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import scipy
import tifffile


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False, ensure_ascii=False) + '\n')


def geometry(name, center, tensor):
    return dict(cell_id=name, center_xyz=np.asarray(center, dtype=float).tolist(),
                shape_matrix=np.asarray(tensor, dtype=float).tolist())


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--python-source', type=Path, required=True)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('reference_hayes_residual', a.python_source)
    rt = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rt
    spec.loader.exec_module(rt)
    settings = dict(roi_extent_multiplier=1.5, screen_voxels=17,
                    extra_body_penalty=.03, motion_weight=.01,
                    volume_weight=.01, minimum_axis=.5)
    records = []

    def emit(name, image, parent, candidates, evaluations, overrides=None,
             spacing=(1., 1., 4.), provenance=None, comparisons=None):
        folder = a.output / name
        folder.mkdir(exist_ok=True)
        image = np.asarray(image, dtype='<f8')
        raw = folder / 'image.f64'
        image.tofile(raw)
        s = dict(settings, **(overrides or {}))
        request = dict(image=dict(shape_zyx=list(image.shape), raw_f64=str(raw)),
                       parent=parent, candidates=candidates, settings=s,
                       spacing_xyz=list(spacing), evaluations=evaluations)
        domain = rt.Domain(image, parent, candidates, s, np.asarray(spacing))
        expected = dict(status='scored', roi=domain.description,
                        evaluations=[dict(name=e['name'], terms=domain.score(e['cells'], exact=e['exact']),
                                          valid=domain.valid(e['cells'])) for e in evaluations])
        dump(folder / 'request.json', request)
        dump(folder / 'expected.json', expected)
        receipt = dict(name=name, image_sha256=digest(raw),
                       request_sha256=digest(folder / 'request.json'),
                       expected_sha256=digest(folder / 'expected.json'),
                       screen_indices=domain.ids.tolist(), provenance=provenance,
                       comparisons=comparisons or [])
        dump(folder / 'fixture.json', receipt)
        records.append(dict(name=name, evaluations=len(evaluations), image_bytes=raw.stat().st_size,
                            request=str(folder / 'request.json'), expected=str(folder / 'expected.json')))
        return domain, expected

    shape = (5, 7, 9)
    parent = geometry('parent', [4, 3, 2], np.diag([4., 2.25, 1.]))
    duplicate = copy.deepcopy(parent)
    duplicate['cell_id'] = 'duplicate'
    left = geometry('left', [2.5, 3, 2], np.diag([1., 1., .25]))
    right = geometry('right', [5.5, 3, 2], np.diag([2.25, 1., .25]))
    all_mask = geometry('all', [4, 3, 2], np.eye(3) * 1e5)
    outside = geometry('outside', [200, 3, 2], np.eye(3))
    bodies = [('empty', []), ('one', [parent]), ('duplicate', [parent, duplicate]),
              ('two', [left, right]), ('two_reversed', [right, left]),
              ('all_mask_score_despite_invalid', [all_mask]), ('no_mask_score_despite_invalid', [outside])]
    evals = [dict(name=name + ('_full' if exact else '_screen'), cells=cells, exact=exact)
             for name, cells in bodies for exact in (False, True)]
    xyz = np.indices(shape)[::-1].transpose(1, 2, 3, 0)
    mask = np.sum((xyz - np.array([4, 3, 2])) ** 2 / np.array([4, 2.25, 1]), axis=-1) <= 1
    volumes = {
        'gradient': np.arange(np.prod(shape), dtype=float).reshape(shape),
        'constant': np.full(shape, 7.),
        'bright_foreground': np.where(mask, 20., 3.),
        'dark_foreground': np.where(mask, 1., 10.),
        'variance_floor': 7. + np.arange(np.prod(shape)).reshape(shape) * 1e-8,
        'negative_values': np.linspace(-50., 2., np.prod(shape)).reshape(shape),
    }
    for name, volume in volumes.items():
        emit(name, volume, parent, [left, right], evals)
    for count in (1, 2, 3, 7, np.prod(shape), np.prod(shape) + 17):
        emit('screen_count_' + str(count), volumes['gradient'], parent, [], evals[:8],
             overrides=dict(screen_voxels=int(count)))

    # Rho includes the exact surface, with one-ULP tensor changes on either side.
    boundary = []
    for label, value in [('below', np.nextafter(4., 0.)), ('equal', 4.),
                         ('above', np.nextafter(4., np.inf))]:
        cell = geometry(label, [4, 3, 2], np.diag([value, 1., 1.]))
        boundary.append(dict(name='rho_' + label, cells=[cell], exact=True))
    # Minimum physical eigenvalue equals minimum_axis**2; strict less rejects.
    for label, value in [('below', np.nextafter(.015625, 0.)), ('equal', .015625),
                         ('above', np.nextafter(.015625, np.inf))]:
        cell = geometry(label, [4, 3, 2], np.diag([4., 2.25, value]))
        boundary.append(dict(name='minimum_axis_' + label, cells=[cell], exact=True))
    emit('surface_and_axis_boundaries', volumes['gradient'], parent, [], boundary)

    clipped = geometry('clipped_parent', [.2, 6.7, 1.], np.diag([4., 2., 1.]))
    clipped_evals = []
    for name, x in [('negative', np.nextafter(0., -np.inf)), ('zero', 0.),
                    ('below_high', np.nextafter(9., 0.)), ('equal_high', 9.)]:
        cell = geometry(name, [x, 3., 2.], np.diag([.25, .25, .25]))
        clipped_evals.append(dict(name=name, cells=[cell], exact=True))
    emit('image_boundaries_and_clipped_roi', volumes['gradient'], clipped, [], clipped_evals)
    fixed_parent = geometry('fixed_parent', [11, 10, 4], np.eye(3))
    support_evals = []
    for name, x in [('below', np.nextafter(8., 0.)), ('equal', 8.), ('above', np.nextafter(8., np.inf))]:
        cell = geometry(name, [x, 10, 4], np.diag([4., 1., 1.]))
        support_evals.append(dict(name='roi_lo_minus_one_' + name, cells=[cell], exact=True))
    emit('fixed_roi_bounds', np.arange(9 * 21 * 23).reshape(9, 21, 23), fixed_parent, [], support_evals)

    # These are real score margins at pull's strict 1e-12 decision boundaries.
    shifted = geometry('shifted', [6, 3, 2], np.diag([4., 2.25, 1.]))
    for label, weight in [('below', np.nextafter(1e-12, 0.)), ('equal', 1e-12),
                          ('above', np.nextafter(1e-12, np.inf))]:
        pairs = [dict(name='prior_before', cells=[shifted], exact=False),
                 dict(name='prior_trial', cells=[parent], exact=False),
                 dict(name='seed_full', cells=[parent], exact=True),
                 dict(name='fitted_full', cells=[shifted], exact=True)]
        emit('pull_threshold_' + label, volumes['constant'], parent, [shifted], pairs,
             overrides=dict(motion_weight=float(weight), volume_weight=0., extra_body_penalty=0.),
             comparisons=[dict(kind='screen_accept', before='prior_before', after='prior_trial', threshold=1e-12),
                          dict(kind='exact_fallback', seed='seed_full', fitted='fitted_full', threshold=1e-12)])

    # Stream only the first two parents from the compressed original trace.
    baseline_manifest = json.loads((a.baseline / 'manifest.json').read_text())
    record = next(x for x in baseline_manifest['frames'] if x['frame'] == 95)
    detections = json.loads((a.baseline / record['detections_path']).read_text())['cells']
    by_id = {c['cell_id']: c for c in detections}
    searches, selected, groups = {}, {}, {}
    trace = a.baseline / 'trace/f0095.jsonl.gz'
    with gzip.open(trace, 'rt') as stream:
        for line_no, line in enumerate(stream, 1):
            event = json.loads(line)
            pid = event.get('cell_id')
            if event.get('kind') == 'candidate_search':
                if pid not in searches and len(searches) == 2:
                    break
                searches[pid] = event
                groups[pid] = {}
            if event.get('kind') != 'hypothesis' or pid not in searches or not event.get('roi'):
                continue
            if event['roi']['full_voxels'] > 200000:
                continue
            hid = event['hypothesis_id']
            category = ('merge' if hid.endswith('merge_correction') else
                        'two_bodies' if len(event['proposed']) == 2 else 'one_body')
            if category not in groups[pid]:
                groups[pid][category] = hid
            if groups[pid][category] != hid:
                continue
            if not (event['reason'].startswith('Seed ') or event['reason'].startswith('Finalist ')):
                continue
            selected.setdefault(pid, []).append(dict(trace_line=line_no, event=event))
    raw_tiff = Path(record['image_path'])
    assert digest(raw_tiff) == record['image_sha256'], 'Original TIFF differs from sealed experiment'
    actual_cases = []
    for pid, samples in selected.items():
        roi = samples[0]['event']['roi']
        lo, hi = np.asarray(roi['low_xyz']), np.asarray(roi['high_xyz_exclusive'])
        with tifffile.TiffFile(raw_tiff) as tf:
            crop = np.stack([tf.pages[int(z)].asarray()[lo[1]:hi[1], lo[0]:hi[0]]
                             for z in range(lo[2], hi[2])])
        def shifted_body(c):
            c = copy.deepcopy(c)
            c['center_xyz'] = (np.asarray(c['center_xyz']) - lo).tolist()
            return c
        parent_raw = samples[0]['event']['previous'][0]
        nearby = [by_id[c['cell_id']] for c in searches[pid]['search']['candidates'] if c['included']]
        real_evals = [dict(name='trace_line_' + str(s['trace_line']),
                           cells=[shifted_body(c) for c in s['event']['proposed']],
                           exact=s['event']['terms']['exact_full_roi']) for s in samples]
        requested_settings = {key: baseline_manifest['settings'][key] for key in settings}
        provenance = dict(dataset='Pos3', frame=95, source_tiff=str(raw_tiff),
                          source_tiff_sha256=record['image_sha256'], source_trace=str(trace),
                          source_volume_shape_zyx=record['shape_zyx'],
                          original_parent=parent_raw, original_candidates=nearby,
                          original_roi=roi, origin_xyz=lo.tolist(),
                          transform='Only integer ROI origin subtracted from every center; source voxel bytes unchanged',
                          scope='Only these recorded candidate evaluations. Cropped image boundaries are not claimed equivalent for arbitrary perturbation trials.',
                          original_events=samples)
        domain, expected = emit('real_pos3_f95_' + pid, crop, shifted_body(parent_raw),
                                [shifted_body(c) for c in nearby], real_evals,
                                overrides=requested_settings,
                                spacing=baseline_manifest['coordinate_system']['spacing_xyz'],
                                provenance=provenance)
        assert domain.description['full_voxels'] == roi['full_voxels']
        assert domain.background == roi['background'] and domain.amplitude == roi['intensity_scale']
        original_domain = copy.copy(domain)
        original_domain.lo, original_domain.hi = lo, hi
        original_domain.volume_shape = np.asarray(record['shape_zyx'][::-1])
        bounds_proof = []
        max_diff = 0.
        for sample, result in zip(samples, expected['evaluations']):
            original_bodies = sample['event']['proposed']
            original_valid = original_domain.valid(original_bodies)
            center_bounds_clear = all(np.all(np.asarray(c['center_xyz']) >= lo) and
                                      np.all(np.asarray(c['center_xyz']) < hi) for c in original_bodies)
            assert original_valid == result['valid'] and center_bounds_clear
            bounds_proof.append(dict(trace_line=sample['trace_line'],
                original_image_valid=original_valid, cropped_image_valid=result['valid'],
                centers_inside_both_image_bounds=True))
            logged = sample['event']['terms']
            for key, val in result['terms'].items():
                if type(val) in (bool, int):
                    assert val == logged[key], (pid, key, val, logged[key])
                else:
                    delta = abs(val - logged[key]); max_diff = max(max_diff, delta)
                    assert delta <= 3e-12 * (1 + abs(logged[key])), (pid, key, delta)
        fixture_path = a.output / ('real_pos3_f95_' + pid) / 'fixture.json'
        fixture = json.loads(fixture_path.read_text())
        fixture['provenance']['selected_candidates_image_bounds_proof'] = bounds_proof
        dump(fixture_path, fixture)
        actual_cases.append(dict(parent_id=pid, full_voxels=roi['full_voxels'],
                                 evaluations=len(samples), crop_vs_original_max_absolute_error=max_diff))
    receipt = dict(schema='celluniverse_residual_fixture_v1',
                   reference_source=str(a.python_source), reference_source_sha256=digest(a.python_source),
                   numpy=np.__version__, scipy=scipy.__version__,
                   source_trace_sha256=digest(trace), real_cases=actual_cases,
                   fixtures=records, total_evaluations=sum(r['evaluations'] for r in records),
                   total_image_bytes=sum(r['image_bytes'] for r in records),
                   status='reference_fixtures_ready_native_not_run',
                   limitations='Subset validates Domain initialization, score and valid, not complete perturbation search or tracking. Integer crop origin is independently checked against original recorded scores.')
    dump(a.output / 'receipt.json', receipt)
    print(json.dumps({k: receipt[k] for k in ('status', 'real_cases', 'total_evaluations', 'total_image_bytes')}))


if __name__ == '__main__':
    main()
