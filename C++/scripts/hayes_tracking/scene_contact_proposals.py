"""Historical body proposals inside one coarse detector observation.

One detection is counted once in the assignment ledger. Its fluorescence may
support two already established identities; it is not evidence of a new split.
These candidates are never accepted here. Shared-scene image support, history,
identity competition and whole-frame feasibility are checked by the caller.
"""
from copy import deepcopy
import numpy as np
from hayes_tracking.ellipsoid_contact import ellipsoid_contact
from hayes_tracking.run_timing import span


def shared_observation_supported(parents, candidates, merge, death):
    if (merge['parent_index'] is None or len(merge['cells']) != 1
            or len(merge['source_indices']) != 1 or death['kind'] != 'disappearance'
            or death['parent_index'] == merge['parent_index']):
        return False
    detection = candidates[merge['source_indices'][0]]
    # Physical overlap only proposes a joint review. It cannot certify a cell.
    return all(ellipsoid_contact(parents[i], detection)['relation'] != 'separated'
               for i in (merge['parent_index'], death['parent_index']))


def shared_observation_hypotheses(rt, volume, parents, candidates, merge, death,
                                 settings, spacing, trace, frame):
    if not shared_observation_supported(parents, candidates, merge, death):
        return []
    indices = [merge['parent_index'], death['parent_index']]
    ci = merge['source_indices'][0]
    pair = [parents[i] for i in indices]
    group = 'shared_f%04d_%s_%s_%d' % (frame, pair[0]['cell_id'], pair[1]['cell_id'], ci)
    shared = dict(group_id=group, parent_indices=indices, source_indices=[ci],
                  meaning='One coarse observation jointly supports two existing identities; ledger token consumed once')
    mass = np.array([np.sqrt(np.linalg.det(p['shape_matrix'])) for p in pair])
    centroid = np.average(np.asarray([p['center_xyz'] for p in pair]), axis=0, weights=mass)
    shift = np.asarray(candidates[ci]['center_xyz']) - centroid
    # A weighted sum may leave roundoff even for an exactly centered detector.
    # Do not turn that into a second, numerically identical identity plan.
    scale = np.maximum(1., np.maximum(np.abs(centroid), np.abs(candidates[ci]['center_xyz'])))
    shift[np.abs(shift) <= np.finfo(float).eps * len(pair) * scale] = 0.
    hypotheses = []
    with span('contact_candidate_fit', frame=frame):
        for index, pi in enumerate(indices):
            parent = parents[pi]
            seeds = [rt.geometry(parent['cell_id'], parent['center_xyz'], parent['shape_matrix'])]
            moved = rt.geometry(parent['cell_id'], np.asarray(parent['center_xyz'])+shift, parent['shape_matrix'])
            if not np.array_equal(moved['center_xyz'], seeds[0]['center_xyz']):
                seeds.append(moved)
            domain = rt.Domain(volume, parent, [candidates[ci]] + pair + seeds, settings, spacing)
            for si, seed in enumerate(seeds):
                hid = group + '_%d_%d_continuation' % (index, si)
                if not domain.valid([seed]):
                    trace.emit(frame=frame, cell_id=parent['cell_id'], hypothesis_id=hid,
                        kind='contact_proposal', previous=[parent], proposed=[seed], accepted=[],
                        cost_before=None, cost_after=None, terms={}, decision='rejected',
                        reason='Historical shape is outside valid image support', shared_observation=shared)
                    continue
                fitted, terms = rt.pull(domain, [seed], trace, frame, parent, hid, settings)
                hypotheses.append(dict(parent_index=pi, source_indices=[ci] if index==0 else [],
                    cells=fitted, kind='continuation', hypothesis_id=hid, terms=terms,
                    shared_observation=deepcopy(shared)))
                # An isolated one-body fit can be attracted to the brighter
                # neighbor. Keep its motion prediction available to the later
                # joint two-body image fit, even when isolated pulling lowers
                # the one-body residual. This is a proposal, never a forced
                # identity or geometry; all scene checks still apply.
                if not (np.array_equal(fitted[0]['center_xyz'], seed['center_xyz'])
                        and np.array_equal(fitted[0]['shape_matrix'], seed['shape_matrix'])):
                    seed_terms = domain.score([seed], exact=True)
                    seed_hid = hid + '_motion_seed'
                    trace.emit(frame=frame, cell_id=parent['cell_id'], hypothesis_id=seed_hid,
                        kind='contact_proposal', previous=[parent], proposed=[seed], accepted=[seed],
                        cost_before=None, cost_after=seed_terms['total'], terms=seed_terms,
                        decision='evaluated', shared_observation=shared,
                        reason='Unmodified motion prediction retained for joint scene comparison; isolated one-body improvement cannot remove it',
                        roi=domain.description)
                    hypotheses.append(dict(parent_index=pi, source_indices=[ci] if index==0 else [],
                        cells=[deepcopy(seed)], kind='continuation', hypothesis_id=seed_hid,
                        terms=seed_terms, shared_observation=deepcopy(shared)))
    return hypotheses
