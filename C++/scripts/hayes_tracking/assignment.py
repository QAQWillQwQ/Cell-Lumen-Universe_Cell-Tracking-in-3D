"""Joint assignment with exact center containment exclusions.

No GT. Ellipsoid centers and tensors use the same coordinate frame. This is a
user-requested geometric exclusion, not proof that biological cells cannot
overlap in projection or that approximate ellipsoids have exact boundaries.
"""
import time
from collections import Counter
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix, vstack


def containment(a, b):
    """Squared ellipsoid distance of a's center in b, plus reverse."""
    delta = np.asarray(a['center_xyz'], dtype=float) - np.asarray(b['center_xyz'], dtype=float)
    qa = float(delta @ np.linalg.solve(np.asarray(a['shape_matrix'], dtype=float), delta))
    qb = float(delta @ np.linalg.solve(np.asarray(b['shape_matrix'], dtype=float), delta))
    return qa, qb


def body_conflict(a, b):
    qa, qb = containment(a, b)
    return qa <= 1. or qb <= 1.


def selected_conflicts(options, chosen):
    internal, external = set(), set()
    details = []
    for k, i in enumerate(chosen):
        bodies = options[i]['cells']
        for a in range(len(bodies)):
            for b in range(a + 1, len(bodies)):
                qa, qb = containment(bodies[a], bodies[b])
                if min(qa, qb) <= 1.:
                    internal.add(i)
                    details.append(dict(left_option=i, right_option=i, left_body=a, right_body=b,
                                        squared_distances=[qa, qb], internal=True))
        for j in chosen[k + 1:]:
            for a, left in enumerate(bodies):
                for b, right in enumerate(options[j]['cells']):
                    qa, qb = containment(left, right)
                    if min(qa, qb) <= 1.:
                        external.add((min(i,j), max(i,j)))
                        details.append(dict(left_option=i, right_option=j, left_body=a, right_body=b,
                                            squared_distances=[qa, qb], internal=False))
    return internal, external, details


def solve_options(parents, candidates, options, seconds=120.):
    """Solve fixed options; lazily exclude every selected spatial conflict.

    The original equality constraints stay unchanged. Every lazy solve is
    optimal with zero MIP gap; a feasible conflict-free optimum of the relaxed
    problem is therefore also an optimum of the full conflict problem. No
    scene-count cutoff. The wall-clock deadline covers all iterations; timeout
    or infeasibility raises instead of silently returning a partial solution.
    """
    started = time.monotonic()
    n = len(options)
    if not n:
        if parents or candidates:
            raise ValueError('No options for nonempty inputs')
        return [], dict(objective=0., status='empty', iterations=[])
    rows, cols = [], []
    costs = np.asarray([o.get('cost', o['terms']['total']) for o in options], dtype=float)
    if not np.all(np.isfinite(costs)):
        raise ValueError('Nonfinite costs')
    ids = [o['hypothesis_id'] for o in options]
    if len(set(ids)) != n:
        raise ValueError('Duplicate hypothesis IDs')
    for j, option in enumerate(options):
        pi = option['parent_index']
        if pi is not None:
            assert 0 <= pi < len(parents)
            rows.append(pi); cols.append(j)
        sources = option['source_indices']
        assert len(sources) == len(set(sources))
        for ci in sources:
            assert 0 <= ci < len(candidates)
            rows.append(len(parents) + ci); cols.append(j)
        for body in option['cells']:
            c = np.asarray(body['center_xyz']); t = np.asarray(body['shape_matrix'])
            assert c.shape == (3,) and t.shape == (3,3)
            assert np.all(np.isfinite(c)) and np.all(np.isfinite(t))
            assert np.allclose(t,t.T) and np.linalg.eigvalsh(t).min() > 0
    count = len(parents) + len(candidates)
    base = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(count,n)).tocsc()
    blocked, pairs, iterations = set(), set(), []
    while True:
        remaining = float(seconds) - (time.monotonic() - started)
        if remaining <= 0:
            raise RuntimeError(f'Spatial solver total deadline exceeded after {len(iterations)} iterations')
        cr, cc = [], []
        for k, (i,j) in enumerate(sorted(pairs)):
            cr.extend([k,k]); cc.extend([i,j])
        cuts = coo_matrix((np.ones(len(cr)), (cr,cc)), shape=(len(pairs),n)).tocsc()
        matrix = vstack([base,cuts], format='csc')
        lower = np.r_[np.ones(count), np.full(len(pairs), -np.inf)]
        upper = np.ones(count + len(pairs))
        bounds_high = np.ones(n)
        if blocked:
            bounds_high[list(blocked)] = 0.
        result = milp(costs, integrality=np.ones(n), bounds=Bounds(np.zeros(n),bounds_high),
                      constraints=LinearConstraint(matrix, lower, upper),
                      options={'time_limit':remaining,'mip_rel_gap':0.})
        if not result.success or result.x is None:
            raise RuntimeError(f'Spatial assignment failed after {len(iterations)} iterations: {result.message}')
        chosen = [int(i) for i in np.flatnonzero(result.x > .5)]
        assert Counter(options[i]['parent_index'] for i in chosen if options[i]['parent_index'] is not None) == Counter(range(len(parents)))
        assert Counter(ci for i in chosen for ci in options[i]['source_indices']) == Counter(range(len(candidates)))
        internal, external, details = selected_conflicts(options, chosen)
        new_internal, new_external = internal - blocked, external - pairs
        iterations.append(dict(objective=float(result.fun), selected=[ids[i] for i in chosen],
                               conflicts=details, added_internal=len(new_internal), added_external=len(new_external),
                               elapsed_seconds=time.monotonic()-started))
        if not internal and not external:
            assert time.monotonic()-started <= seconds, 'Final checks exceeded total deadline'
            return [options[i] for i in chosen], dict(objective=float(result.fun),
                status=result.message, mip_gap=float(result.mip_gap), iterations=iterations,
                seconds=time.monotonic()-started, internal_options_excluded=len(blocked),
                pair_constraints_added=len(pairs), every_parent_once=True, every_candidate_once=True,
                selected_centers_outside_other_ellipsoids=True, deadline_seconds=seconds,
                geometric_rule='Either center lies inside or on the other ellipsoid: exclude coexistence; internal two-body conflict excludes entire option.')
        if not new_internal and not new_external:
            raise RuntimeError('Previously excluded conflicts selected again')
        blocked.update(new_internal); pairs.update(new_external)


def solve_assignment(parents, candidates, hypotheses, birth_cost, disappearance_cost, seconds=120.):
    """Drop-in runtime entry point; original implicit options preserved."""
    options=list(hypotheses)
    options.extend(dict(parent_index=i, source_indices=[], cells=[], kind='disappearance',
                        hypothesis_id=f'{p["cell_id"]}_disappearance', terms=dict(total=disappearance_cost))
                   for i,p in enumerate(parents))
    options.extend(dict(parent_index=None, source_indices=[i], cells=[c], kind='birth',
                        hypothesis_id=f'{c["cell_id"]}_birth', terms=dict(total=birth_cost))
                   for i,c in enumerate(candidates))
    chosen, report=solve_options(parents,candidates,options,seconds)
    chosen_ids={o['hypothesis_id'] for o in chosen}
    report.update(options=len(options),constraints=len(parents)+len(candidates),
                  alternatives=[dict(hypothesis_id=o['hypothesis_id'],parent_index=o['parent_index'],
                                     source_indices=o['source_indices'],kind=o['kind'],
                                     cost=float(o.get('cost',o['terms']['total'])),
                                     selected=o['hypothesis_id'] in chosen_ids) for o in options])
    return chosen,report
