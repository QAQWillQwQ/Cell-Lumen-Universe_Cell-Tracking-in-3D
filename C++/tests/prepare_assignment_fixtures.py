"""Small ordered assignment problems and original recorded alternatives.

No frame tracking is rerun and no GT file is read. Every native request is
paired with the Python reference's result, matrix, or expected rejection.
"""
import argparse
import copy
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
from scipy.sparse import coo_matrix, vstack
import yaml


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + '\n')


def body(x, name='body', radius=1.):
    return dict(cell_id=name, center_xyz=[float(x), 0., 0.],
                shape_matrix=(np.eye(3) * radius ** 2).tolist())


def option(name, parent, sources, cost, x=None, group=None, cells=None):
    cells = cells if cells is not None else ([] if x is None else [body(x, name)])
    o = dict(hypothesis_id=name, parent_index=parent, source_indices=sources,
             terms=dict(total=cost), cells=cells,
             kind='disappearance' if not cells else 'division' if len(cells) == 2 else 'continuation')
    if group is not None:
        o['shared_observation'] = dict(group_id=group, parent_indices=[0, 1], source_indices=[0])
    return o


def matrix_reference(rt, parents, candidates, options):
    rows, cols = [], []
    for j, o in enumerate(options):
        if o['parent_index'] is not None:
            rows.append(o['parent_index']); cols.append(j)
        for c in o['source_indices']:
            rows.append(len(parents) + c); cols.append(j)
    count = len(parents) + len(candidates)
    coverage = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(count, len(options))).tocsc()
    coupled, groups = rt.shared_constraints(parents, candidates, options)
    a = vstack([coverage, coupled], format='csc')
    bounds = np.r_[np.ones(count), np.zeros(coupled.shape[0])].tolist()
    return dict(status='constraints', base_csc=dict(shape=list(a.shape),
        indptr=a.indptr.tolist(), indices=a.indices.tolist(), data=a.data.tolist(),
        lower=bounds, upper=bounds,
        costs=[float(o.get('cost', o.get('terms', {}).get('total'))) for o in options]),
        shared_observation_groups=groups)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--python-source', type=Path, required=True)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('reference_assignment', a.python_source)
    rt = importlib.util.module_from_spec(spec); sys.modules[spec.name] = rt
    spec.loader.exec_module(rt)
    fixtures = []

    def save(name, request, expected, scope=None, provenance=None):
        f = a.output / name; f.mkdir(exist_ok=True)
        # YAML is required only for explicitly invalid nonfinite values, since
        # JSON has no representation for them.
        nonfinite = 'nonfinite' in name
        rp = f / ('request.yaml' if nonfinite else 'request.json')
        if nonfinite:
            rp.write_text(yaml.safe_dump(request, sort_keys=False))
        else:
            dump(rp, request)
        dump(f / 'expected.json', expected)
        fixtures.append(dict(name=name, request=str(rp), expected=str(f / 'expected.json'),
            request_sha256=sha(rp), expected_sha256=sha(f / 'expected.json'),
            scope=scope, provenance=provenance))

    def problem(name, parents, candidates, options, *, add_constraints=True, provenance=None):
        request = dict(operation='solve_options', parents=parents, candidates=candidates,
                       options=options, seconds=10.)
        events, calls = [], []
        original = rt.milp
        def observed(*args, **kwargs):
            m = kwargs['constraints'].A
            calls.append(dict(shape=list(m.shape), indptr=m.indptr.tolist(),
                              indices=m.indices.tolist(), data=m.data.tolist()))
            return original(*args, **kwargs)
        try:
            with patch.object(rt, 'milp', side_effect=observed):
                chosen, report = rt.solve_options(parents, candidates, options,
                    seconds=10., on_progress=lambda event: events.append(copy.deepcopy(event)))
            expected = dict(status='solved', chosen=chosen, report=report, progress=events)
        except (ValueError, RuntimeError, AssertionError) as error:
            expected = dict(status='error', python_exception=type(error).__name__, message=str(error))
        save(name, request, expected, provenance=provenance)
        if add_constraints and options and expected['status'] == 'solved':
            matrix = matrix_reference(rt, parents, candidates, options)
            for key in ('shape', 'indptr', 'indices', 'data'):
                assert matrix['base_csc'][key] == calls[0][key], (name, key)
            save(name + '_csc', dict(request, operation='constraints'), matrix,
                 scope='Exact ordered CSC construction, checked against first real SciPy MILP invocation')
        return expected

    p2 = [body(0, 'parent_a'), body(5, 'parent_b')]
    c2 = [body(0, 'source_a'), body(5, 'source_b')]
    problem('empty', [], [], [])
    problem('empty_options_nonempty', p2[:1], [], [], add_constraints=False)
    problem('surface_overlap_centers_outside', p2, c2,
            [option('a', 0, [0], 1., 0), option('b', 1, [1], 1., 1.5)])
    conflict = [option('a', 0, [0], 1., 0), option('bad', 1, [1], .1, .5),
                option('safe', 1, [1], 2., 3.)]
    problem('external_conflict_cuts', p2, c2, conflict)
    problem('internal_conflict_blocks_option', p2[:1], c2,
            [option('bad_pair', 0, [0, 1], .1, cells=[body(0), body(.5)]),
             option('single', 0, [0, 1], 3., 0)])
    problem('infeasible_after_spatial_cut', p2, c2, conflict[:2], add_constraints=False)
    problem('source_ownership_unique', p2, c2,
            [option('a', 0, [0], .1, 0), option('b', 1, [0], .1, 4),
             option('c', 1, [1], 2., 4), option('d', 0, [1], 4., 0)])
    problem('equal_cost_tie', p2[:1], c2[:1],
            [option('first', 0, [0], .4, 0), option('second', 0, [0], .4, 0)])
    normal = [option('ordinary', 0, [0], 1., 0), option('death', 1, [], 1.)]
    shared = [option('shared_a', 0, [0], .1, 0, 'g'), option('shared_b', 1, [], .1, 5, 'g')]
    problem('shared_complete', p2, c2[:1], normal + shared)
    problem('shared_incomplete_unavailable', p2, c2[:1], normal + shared[1:])
    problem('shared_spatial_conflict', p2, c2[:1], normal + [shared[0], option('shared_b', 1, [], .1, .5, 'g')])
    problem('shared_no_token_theft', p2, c2[:1], normal + [option('empty_a', 0, [], 0., 0, 'g'),
        option('empty_b', 1, [], 0., 5, 'g'), option('unrelated_birth', None, [0], 0., 2.5)])
    problem('shared_groups_cannot_mix', p2, c2[:1], normal + [option('ga', 0, [0], 0., 0, 'g'),
        option('gb', 1, [], 9., 5, 'g'), option('ha', 0, [0], 9., 0, 'h'), option('hb', 1, [], 0., 5, 'h')])
    invalid = copy.deepcopy(shared); invalid[1]['shared_observation']['parent_indices'] = [0, 0]
    problem('invalid_shared_members', p2, c2[:1], normal + invalid, add_constraints=False)
    duplicate = copy.deepcopy(conflict); duplicate[1]['hypothesis_id'] = 'a'
    problem('duplicate_ids', p2, c2, duplicate, add_constraints=False)
    nonfinite = copy.deepcopy(conflict); nonfinite[0]['terms']['total'] = float('nan')
    problem('nonfinite_cost', p2, c2, nonfinite, add_constraints=False)
    nonfinite = copy.deepcopy(conflict); nonfinite[0]['cells'][0]['center_xyz'][0] = float('inf')
    problem('nonfinite_geometry', p2, c2, nonfinite, add_constraints=False)
    for name, x in [('below', np.nextafter(1., 0.)), ('exact', 1.), ('above', np.nextafter(1., np.inf))]:
        left, right = body(0), body(float(x))
        qa, qb = rt.containment(left, right)
        save('containment_' + name, dict(operation='containment', left=left, right=right),
             dict(status='contained', qa=qa, qb=qb), scope='Strict <= 1 geometric decision boundary')
        problem('center_boundary_' + name, p2, c2,
                [option('a', 0, [0], 1., 0), option('b', 1, [1], .1, float(x)),
                 option('safe', 1, [1], 2., 3.)], add_constraints=False)
    theta = .7
    rot = np.array([[np.cos(theta), -np.sin(theta), 0.], [np.sin(theta), np.cos(theta), 0.], [0., 0., 1.]])
    left = dict(body(0), shape_matrix=(rot @ np.diag([16., 1., .25]) @ rot.T).tolist())
    right = dict(body(0), center_xyz=(rot @ np.array([3., 0., 0.])).tolist())
    qa, qb = rt.containment(left, right)
    save('containment_rotated', dict(operation='containment', left=left, right=right), dict(status='contained', qa=qa, qb=qb))
    finite_boundaries = [-0., 0., np.nextafter(0., -1.), np.nextafter(0., 1.)]
    for boundary in (np.finfo(float).tiny, 1e-4, 1e16, float(2**53)):
        finite_boundaries.extend([np.nextafter(boundary, 0.), boundary, np.nextafter(boundary, np.inf)])
    finite_boundaries.extend([-np.finfo(float).max, np.finfo(float).max])
    for name, extra in [('ordinary', {}), ('unicode_metadata', {'cell_id':'细胞🦠', 'truth':'false', 'number':'0012',
                        'controls':'\x00\b\f\n\r\t\x1f\x7f'}),
                        ('float_rendering', {'values':[-0., 1e20, 1e-7, 5e-324, 1.2345678901234567]}),
                        ('float_boundaries', {'values':[float(v) for v in finite_boundaries]})]:
        parents = [dict(body(0), **extra)]; options = [option('hypothesis🧪', 0, [0], .4, 0)]
        expected = rt._input_digest(parents, c2[:1], options, np.array([.4]))
        save('digest_' + name, dict(operation='digest', parents=parents, candidates=c2[:1], options=options),
             dict(status='digested', input_sha256=expected))
    request = dict(operation='solve_assignment', parents=[dict(cell_id='parent')],
                   candidates=[body(4, 'candidate')], hypotheses=[], birth_cost=2., disappearance_cost=3., seconds=10.)
    events = []
    chosen, report = rt.solve_assignment(request['parents'], request['candidates'], [], 2., 3., seconds=10.,
                                        on_progress=lambda e: events.append(copy.deepcopy(e)))
    save('implicit_birth_death', request, dict(status='solved', chosen=chosen, report=report, progress=events))

    # A limited real component: first parent with exactly one source token,
    # first three recorded continuation proposals, native birth, disappearance.
    # Selection is based on original input order, never on GT or desired winner.
    cp = a.baseline / 'checkpoints/f0092.json'; checkpoint = json.loads(cp.read_text())
    alternatives = checkpoint['decision']['solver']['alternatives']
    selected = [o for o in alternatives if o['parent_index'] == 0 and o['kind'] == 'continuation'][:3]
    assert len(selected) == 3 and all(len(o['source_indices']) == 1 for o in selected)
    source = selected[0]['source_indices'][0]
    assert all(o['source_indices'] == [source] for o in selected)
    wanted = {o['hypothesis_id'] for o in selected}; events = {}
    trace = a.baseline / 'trace/f0092.jsonl.gz'
    with gzip.open(trace, 'rt') as stream:
        for line_no, line in enumerate(stream, 1):
            e = json.loads(line)
            if e.get('hypothesis_id') in wanted and e.get('reason', '').startswith('Finalist recomputed'):
                events[e['hypothesis_id']] = dict(line=line_no, event=e)
                if len(events) == len(wanted): break
    assert set(events) == wanted
    detection_path = a.baseline / checkpoint['frame_record']['detections_path']
    assert sha(detection_path) == checkpoint['frame_record']['detection_sha256']
    detections = json.loads(detection_path.read_text())
    if isinstance(detections, dict): detections = detections['cells']
    previous = events[selected[0]['hypothesis_id']]['event']['previous'][0]
    real_options = []
    for o in selected:
        e = events[o['hypothesis_id']]['event']
        assert e['terms']['total'] == o['cost']
        real_options.append(dict(hypothesis_id=o['hypothesis_id'], parent_index=0,
            source_indices=[0], cells=e['proposed'], terms=e['terms'], kind=o['kind']))
    death = next(o for o in alternatives if o['parent_index'] == 0 and o['kind'] == 'disappearance')
    birth = next(o for o in alternatives if o['parent_index'] is None and o['source_indices'] == [source] and o['kind'] == 'birth')
    real_options += [dict(hypothesis_id=death['hypothesis_id'], parent_index=0, source_indices=[],
                         cells=[], terms=dict(total=death['cost']), kind='disappearance'),
                     dict(hypothesis_id=birth['hypothesis_id'], parent_index=None, source_indices=[0],
                         cells=[detections[source]], terms=dict(total=birth['cost']), kind='birth')]
    provenance = dict(source_checkpoint=str(cp), checkpoint_sha256=sha(cp), source_trace=str(trace),
        trace_sha256=sha(trace), detection_path=str(detection_path), detection_sha256=sha(detection_path),
        original_parent_index=0, original_source_index=source, remapped_source_index=0,
        original_alternatives=selected+[death,birth], trace_records=events,
        scope='One extracted candidate ownership component; does not reproduce full frame assignment.')
    problem('real_pos3_f92_first_parent', [previous], [detections[source]], real_options, provenance=provenance)
    receipt = dict(status='reference_ready_native_not_run', reference_source=str(a.python_source),
        reference_source_sha256=sha(a.python_source), fixtures=fixtures, requests=len(fixtures),
        scope='Finite representative tests only. Timeout incumbent rejection, checkpoint resume and tampering, cancellation and IO errors require native injected-solver contract tests.',
        no_gt_files_read=True, no_tracking_frames_rerun=True)
    dump(a.output / 'receipt.json', receipt)
    print(json.dumps(dict(status=receipt['status'], requests=len(fixtures), real_options=len(real_options))))


if __name__ == '__main__':
    main()
