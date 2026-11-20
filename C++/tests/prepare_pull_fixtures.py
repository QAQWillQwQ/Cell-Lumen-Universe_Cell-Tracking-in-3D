"""Small full perturbation traces, using the original Python implementation."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
from prepare_residual_fixtures import digest, dump, geometry


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--python-source', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('pull_reference', a.python_source)
    rt = importlib.util.module_from_spec(spec); sys.modules[spec.name] = rt
    spec.loader.exec_module(rt)
    settings = dict(roi_extent_multiplier=1.5, screen_voxels=4096,
                    extra_body_penalty=.03, motion_weight=.01, volume_weight=.01,
                    minimum_axis=.5, step_fractions=[.2, .08])
    parent = geometry('parent', [4., 3., 2.], np.diag([4., 2.25, 1.]))
    seed = dict(parent, source_candidate_ids=['detector_A'], note='retain only when original seed remains',
                custom_payload=dict(sequence=[1, 2], truth='false', number='0012'))
    xyz = np.indices((5, 7, 9))[::-1].transpose(1, 2, 3, 0)
    image = 3. + 20. * np.exp(-np.sum((xyz - np.array([5.3, 3.2, 2.])) ** 2 / [4, 2.25, 1], axis=-1))
    cases = []

    class Trace:
        def __init__(self): self.events = []
        def emit(self, **event): self.events.append(copy.deepcopy(event))

    def reference(volume, previous, initial, s, spacing):
        domain = rt.Domain(volume, previous, initial, s, np.asarray(spacing))
        trace = Trace()
        cells, score = rt.pull(domain, initial, trace, 4, previous, 'fixture_hypothesis', s)
        trials = [e for e in trace.events if e['kind'] == 'perturb']
        fallback = any(e['reason'] == 'Sampled pulling worsened full ROI objective; exact seed restored' for e in trace.events)
        expected = dict(status='pulled', roi=domain.description, cells=cells, score=score,
                        events=trace.events, stats=dict(attempted=len(trials),
                        evaluated=sum(e['evaluated'] for e in trials),
                        accepted=sum(e['decision'] == 'accepted' for e in trials),
                        trace_events=len(trace.events), seed_restored=fallback))
        assert len(trials) == 18 * len(initial) * len(s['step_fractions'])
        assert all(e['cost_after'] is None and not e['terms'] for e in trials if not e['evaluated'])
        return expected

    def save(name, volume, previous, initial, changes=None, spacing=(1., 1., 4.), expected=None, evidence=None):
        folder = a.output / name; folder.mkdir(exist_ok=True)
        s = dict(settings, **(changes or {}))
        raw = folder / 'image.f64'; np.asarray(volume, dtype='<f8').tofile(raw)
        request = dict(operation='pull', image=dict(shape_zyx=list(volume.shape), raw_f64=str(raw)),
                       parent=previous, candidates=initial, seed=initial, settings=s,
                       spacing_xyz=list(spacing), frame=4, hypothesis_id='fixture_hypothesis')
        expected = expected or reference(volume, previous, initial, s, spacing)
        dump(folder / 'request.json', request); dump(folder / 'expected.json', expected)
        record = dict(name=name, request=str(folder / 'request.json'), expected=str(folder / 'expected.json'),
                      request_sha256=digest(folder / 'request.json'),
                      expected_sha256=digest(folder / 'expected.json'), raw_sha256=digest(raw),
                      stats=expected['stats'], evidence=evidence)
        cases.append(record)
        return expected

    save('no_steps_keeps_metadata', image, parent, [seed], dict(step_fractions=[]))
    zero = save('zero_steps_no_accept_keeps_metadata', image, parent, [seed], dict(step_fractions=[0.]))
    assert zero['stats']['accepted'] == 0 and zero['cells'] == [seed]
    fitted = save('normal_improvement', image, parent, [seed])
    assert fitted['stats']['accepted'] > 0 and not fitted['stats']['seed_restored']
    assert set(fitted['cells'][0]) == {'cell_id', 'center_xyz', 'shape_matrix'}
    left = dict(geometry('left', [2.8, 3., 2.], np.diag([1., 1., .5])), note='left_metadata')
    right = dict(geometry('right', [5.4, 3., 2.], np.diag([1., 1., .5])), note='right_metadata')
    save('two_bodies_trace_order', image, parent, [left, right])
    edge = dict(geometry('edge', [1., 3., 2.], np.diag([2.25, 1., .5])), note='edge')
    invalid = save('invalid_trials_do_not_score', image, edge, [edge], dict(step_fractions=[.8]))
    assert invalid['stats']['evaluated'] < invalid['stats']['attempted']
    save('empty_seed', image, parent, [])
    # A true full-pull decision straddles the strict 1e-12 acceptance boundary.
    # The first x translation changes squared normalized displacement by .16.
    threshold_parent = geometry('threshold_parent', [6., 5., 4.], np.eye(3) * 4.)
    threshold_seed = dict(geometry('threshold_seed', [7., 5., 4.], np.eye(3) * 4.),
                          note='metadata survives only when no trial is accepted')
    for name, improvement, first_decision in (
            ('below', 1e-12 - 1e-15, 'rejected'),
            ('above', 1e-12 + 1e-15, 'accepted')):
        outcome = save('pull_threshold_' + name, np.full((9, 11, 13), 2.),
                       threshold_parent, [threshold_seed],
                       dict(motion_weight=improvement / .16, volume_weight=0.,
                            extra_body_penalty=0., step_fractions=[.2]),
                       spacing=(1., 1., 1.), evidence=dict(
                           intended_first_improvement=improvement,
                           acceptance_threshold=1e-12, expected_first_decision=first_decision))
        first = next(e for e in outcome['events'] if e['kind'] == 'perturb')
        assert first['operation'] == 'translation' and first['axis'] == 0
        assert first['decision'] == first_decision
    # Bounded deterministic search only on 315 voxels; record the selected RNG
    # seed, then save one actual sampled-search/full-ROI disagreement.
    for rng_seed in range(24):
        volume = np.random.default_rng(rng_seed).normal(10., 3., image.shape)
        changes = dict(screen_voxels=31, motion_weight=0., volume_weight=0., step_fractions=[.4, .2])
        s = dict(settings, **changes)
        outcome = reference(volume, parent, [seed], s, (1., 1., 4.))
        if outcome['stats']['seed_restored']:
            assert outcome['cells'] == [seed]
            save('exact_seed_fallback', volume, parent, [seed], changes,
                 expected=outcome, evidence=dict(rng_seed=rng_seed, voxels=int(volume.size)))
            break
    else:
        raise RuntimeError('Small bounded search did not produce a true exact fallback fixture')

    perturb_cases = []
    tensors = [('distinct', np.diag([4., 2.25, 1.])),
               ('repeated', np.diag([4., 4., 1.])),
               ('off_diagonal', np.array([[4., .7, .2], [.7, 2.25, .1], [.2, .1, 1.]]))]
    for label, tensor in tensors:
        cell = dict(geometry(label, [4., 3., 2.], tensor), extra='strip_me')
        for op in ('translation', 'axis_scale', 'rotation'):
            for axis in range(3):
                for amount in (-.2, 0., .2, 1e-12):
                    perturb_cases.append(dict(name=f'{label}_{op}_{axis}_{amount}', cell=cell,
                                              operation=op, axis=axis, amount=amount))
    request = dict(operation='perturb', spacing_xyz=[1., 1., 4.], evaluations=perturb_cases)
    expected = dict(status='perturbed', evaluations=[dict(name=e['name'], cell=rt.perturb(
        e['cell'], e['operation'], e['axis'], e['amount'], np.array([1., 1., 4.]))) for e in perturb_cases])
    folder = a.output / 'perturb_geometry'; folder.mkdir(exist_ok=True)
    dump(folder / 'request.json', request); dump(folder / 'expected.json', expected)
    cases.append(dict(name='perturb_geometry', request=str(folder / 'request.json'),
                      expected=str(folder / 'expected.json'),
                      request_sha256=digest(folder / 'request.json'), expected_sha256=digest(folder / 'expected.json')))
    receipt = dict(status='reference_fixtures_ready_native_not_run', reference_source=str(a.python_source),
                   reference_source_sha256=digest(a.python_source), fixtures=cases,
                   pull_cases=9, perturb_cases=len(perturb_cases),
                   limitations='Cancellation and trace callback IO failures require native library contract tests; these fixtures exercise successful completion and expected biological-independent search decisions only.')
    dump(a.output / 'receipt.json', receipt)
    print(json.dumps(dict(status=receipt['status'], pull_cases=9,
                         perturb_cases=len(perturb_cases),
                         total_pull_trials=sum(c.get('stats', {}).get('attempted', 0) for c in cases))))


if __name__ == '__main__':
    main()
