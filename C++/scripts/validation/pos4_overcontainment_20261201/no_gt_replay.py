"""Replay one new scene review on sealed historical baseline choices, then score GT.

Each transition starts from its archived parents. This is neither continuous
inference nor an evaluation of the eight subsequent processing stages. No files
are written. Run with the shared Studio Python and -B; JSON goes to stdout.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from functools import lru_cache
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys

import numpy as np
import tifffile

SCRIPTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SCRIPTS))
import hayes_hierarchy_runtime as rt
from hayes_tracking.scene_evidence import compare_scenes
from hayes_tracking.scene_completion import require_completed_scene_evidence

ARCHIVE = Path('/Volumes/T9/🦠Cell Universe/🟣Output/1️⃣🧪Experiment🔬')
EARLY = ARCHIVE / 'goal_20261119/reviewed_boundary_runs_20261119.2117/Pos4/baseline'
LATE = ARCHIVE / 'studio_pos4_gt30_to60_20261121.211632/transitions'
GT = (SCRIPTS.parent / "config/Cell_Datasets_Ground_Truth/Dr.Pavac's Datasets/Pos4"
      / '1~38✅39-60⚠️Pos4_11292026.1532.csv')


def checked_bytes(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f'Archived bytes changed at {path}')
    return raw


@lru_cache(maxsize=1)
def load_run(base):
    seal = json.loads((base / 'prediction_seal.json').read_bytes())
    if seal['status'] != 'complete' or seal['future_gt_reads'] != 0:
        raise ValueError(f'Expected complete prospective predictions at {base}')
    manifest = json.loads(checked_bytes(base / 'manifest.json', seal['manifest_sha256']))
    lineage = json.loads(checked_bytes(base / 'lineage.json', seal['lineage_sha256']))
    return seal, manifest, lineage


@lru_cache(maxsize=2)
def read_image(path, digest):
    return tifffile.imread(io.BytesIO(checked_bytes(Path(path), digest)))


def archived_inputs(base, frame):
    seal, manifest, lineage = load_run(base)
    key = f'f{frame:04}'
    scene = json.loads(checked_bytes(base / 'scene_reviews' / (key + '.json'),
                                    seal['scene_review_hashes'][key + '.json']))
    decisions = next(d for d in lineage['decisions'] if d['frame'] == frame)
    wanted = set(decisions['chosen_hypotheses'])
    alternatives = decisions['solver']['alternatives']
    selected = {a['hypothesis_id']: a for a in alternatives if a['selected']}
    if wanted != set(selected) or wanted != set(scene['selected']):
        raise ValueError(f'Selected hypotheses disagree at {key}')

    frames = {row['frame']: row['cells'] for row in lineage['frames']}
    selected_cells = defaultdict(list)
    for body in frames[frame]:
        selected_cells[body['hypothesis_id']].append(body)
    # Source tokens and parent indices come from the sealed solver options. The
    # accepted decision trace provides the actual scored terms and fitted cells.
    checkpoint = json.loads((base / 'checkpoints' / (key + '.json')).read_bytes())
    packed = checked_bytes(base / 'trace' / (key + '.jsonl.gz'), checkpoint['events_sha256'])
    chosen = []
    digest = hashlib.sha256()
    with gzip.open(io.BytesIO(packed), 'rb') as lines:
        for raw in lines:
            digest.update(raw)
            if b'"decision": "accepted"' not in raw:
                continue
            row = json.loads(raw)
            hid = row.get('hypothesis_id')
            if hid not in wanted or row['kind'] not in ('birth', 'decision'):
                continue
            option = selected[hid]
            expected_cells = selected_cells[hid]
            if (row['decision_kind'] != option['kind'] or row['accepted'] != expected_cells
                    or row['terms']['total'] != option['cost']):
                raise ValueError(f'Trace and sealed solver disagree on {hid}')
            parsed = dict(hypothesis_id=hid, kind=option['kind'], parent_index=option['parent_index'],
                          source_indices=option['source_indices'], cells=row['proposed'], terms=row['terms'])
            if row.get('shared_observation'):
                parsed['shared_observation'] = row['shared_observation']
            chosen.append(parsed)
    if (digest.hexdigest() != checkpoint['events_uncompressed_sha256']
            or {o['hypothesis_id'] for o in chosen} != wanted or len(chosen) != len(wanted)):
        raise ValueError(f'Incomplete archived decisions for {key}')
    protected = set(scene['division_review']['protected_hypotheses'])
    for section in ('division_review', 'shared_fixed_identity_review'):
        for row in scene[section]['reviews']:
            if row['changed']:
                ids = row['selected_after']
                protected.update([ids] if isinstance(ids, str) else ids)

    files = {r['frame']: r for r in manifest['frames']}
    record = files[frame]
    candidates = json.loads(checked_bytes(base / record['detections_path'], record['detection_sha256']))['cells']
    if files[frame-1].get('image_sha256') is None:
        raise ValueError(f'Missing previous TIFF binding at {base}')
    return (frames[frame-1], candidates, chosen, protected, selected_cells,
            manifest, files, seal)


def observations(choices, parents, archived):
    """Use historic output IDs where available. New births have local replay IDs."""
    cells, links = [], []
    for opt in choices:
        hid = opt['hypothesis_id']
        pi = opt['parent_index']
        for j, body in enumerate(opt['cells']):
            if hid in archived and archived[hid]:
                cid = archived[hid][j]['cell_id']
            elif pi is not None and len(opt['cells']) == 1:
                cid = parents[pi]['cell_id']
            else:
                cid = f'{hid}_body_{j}'
            cells.append(dict(body, cell_id=cid, replay_hypothesis_id=hid))
            if pi is not None:
                links.append((parents[pi]['cell_id'], cid,
                              'division' if len(opt['cells']) == 2 else 'continuation'))
    if len({c['cell_id'] for c in cells}) != len(cells):
        raise ValueError('Duplicate reconstructed identity')
    return cells, links


def replay(base, frame):
    from hayes_tracking.scene_source_review import review_source_basins
    parents, candidates, chosen, protected, archive, manifest, files, seal = archived_inputs(base, frame)
    settings = dict(manifest['settings'], merge_source_review='persistent_image_basins')
    spacing = np.array(manifest['coordinate_system']['spacing_xyz'])
    def load(f):
        return read_image(files[f]['image_path'], files[f]['image_sha256'])
    image = load(frame)
    # The archived candidate pool records the source indices used by every
    # parent, including alternatives introduced during earlier scene review.
    allowed = defaultdict(set)
    decision = next(d for d in load_run(base)[2]['decisions'] if d['frame'] == frame)
    for a in decision['solver']['alternatives']:
        allowed[a['parent_index']].update(a['source_indices'])
    def score(pi, indices, bodies):
        nearby = [candidates[i] for i in sorted(allowed[pi])]
        domain = rt.Domain(image, parents[pi], nearby + bodies, settings, spacing)
        if not domain.valid(bodies):
            raise ValueError('Proposed geometry outside image support')
        return domain.score(bodies, exact=True), domain.description
    def compare(*args, **kwargs):
        value = compare_scenes(*args, **kwargs)
        require_completed_scene_evidence(value)
        return value
    old = observations(chosen, parents, archive)
    prior_selection = deepcopy(chosen)
    updated, _, audit = review_source_basins(image, parents, candidates, chosen, settings, spacing,
        compare, score, lambda: load(frame-1), protected_hypotheses=protected)
    if chosen != prior_selection:
        raise ValueError('Replay changed the original choice objects in place')
    if Counter(o['parent_index'] for o in updated if o['parent_index'] is not None) != Counter(range(len(parents))):
        raise ValueError('Replay lost or duplicated a previous identity')
    if Counter(i for o in updated for i in o['source_indices']) != Counter(range(len(candidates))):
        raise ValueError('Replay lost or duplicated a native source')
    new = observations(updated, parents, archive)
    changes = [dict(before=r['selected_before'], after=r['selected_after'], reason=r['reason'],
                    method=r.get('method'), owners=r.get('owners'))
               for r in audit['reviews'] if r['changed']]
    return dict(frame=frame, parents=parents, old=old, new=new, changes=changes,
                reviewed=len(audit['reviews']), abstentions=dict(Counter(
                    row['reason'] for row in audit['reviews'] if not row['changed'])),
                lineage_sha256=seal['lineage_sha256'])


def evaluate(trials, gt_path):
    # No GT coordinates, IDs or categories are visible to replay().
    from evaluate_hayes_demo import gt_graph, match_frame
    from evaluate_studio_overcontainment import load_csv
    from evaluate_joint_lineage import _iou, _sphere_samples
    frames = sorted({t['frame']+i for t in trials for i in (-1, 0)})
    groups, _ = load_csv(gt_path, frames, reference=True)
    truth = {key: row for group in groups.values() for key, row in group.items()}
    samples = _sphere_samples()
    truth_links, _ = gt_graph(truth)
    def metrics(cells, f):
        p = {(f, c['cell_id']): dict(center=np.array(c['center_xyz']), tensor=np.array(c['shape_matrix']))
             for c in cells}
        g = {k:v for k,v in truth.items() if k[0] == f}
        matched, mapping, _ = match_frame(p, g, 'gt_ellipsoid')
        multi = []
        for k, b in p.items():
            swallowed = []
            for gt_id, ref in g.items():
                delta = ref['center'] - b['center']
                if not ref['unknown'] and delta @ np.linalg.solve(b['tensor'], delta) <= 1. + 1e-7:
                    swallowed.append(gt_id[1])
            if len(swallowed) > 1:
                multi.append(dict(prediction=k[1], gt=swallowed))
        return dict(matched=matched['matched'], missing=matched['missing'], extra=matched['extra'],
                    multi_count=len(multi), multi=multi), mapping
    results = []
    abstentions = Counter()
    totals = {m:Counter() for m in ('old','new')}
    for trial in trials:
        f = trial['frame']
        abstentions.update(trial['abstentions'])
        _, previous = metrics(trial['parents'], f-1)
        row = {k:trial[k] for k in ('frame','changes','reviewed','lineage_sha256')}
        for m in totals:
            bodies, edges = trial[m]
            scores, current = metrics(bodies, f)
            gt_edges = {e for e in truth_links if e[1][0] == f}
            predicted = [(previous.get((f-1,a)), current.get((f,b)), kind) for a,b,kind in edges]
            right = sum(edge in gt_edges for edge in predicted)
            scores.update(annotated_edges_matched=right, predicted_edges_without_exact_gt=len(edges)-right,
                          annotated_edges_missed=len(gt_edges)-right)
            totals[m].update({k:v for k,v in scores.items() if k!='multi'})
            row[m] = scores
            if m == 'new' and trial['changes']:
                old_cells = {b['replay_hypothesis_id']: b for b in trial['old'][0]}
                incoming = {target: source for source, target, _ in edges}
                affected = []
                for change in trial['changes']:
                    merged = old_cells[change['before']]
                    for body in bodies:
                        if body['replay_hypothesis_id'] not in change['after']:
                            continue
                        cid = body['cell_id']
                        key = current.get((f, cid))
                        parent = incoming.get(cid)
                        rec = dict(local_id=cid, parent_local_id=parent, center_xyz=body['center_xyz'],
                                   matched_gt=key[1] if key else None, old_merge_id=merged['cell_id'])
                        if key:
                            ref = truth[key]
                            def iou(b):
                                return _iou(dict(center=np.array(b['center_xyz']),
                                                 tensor=np.array(b['shape_matrix'])), ref, samples)
                            pgt = previous.get((f - 1, parent))
                            rec.update(gt_category=ref['category'], parent_matched_gt=pgt[1] if pgt else None,
                                       old_merge_iou=iou(merged), new_body_iou=iou(body))
                        affected.append(rec)
                row['changed_bodies'] = affected
        # An untouched frame needs only one copy of the verified geometry scores.
        if row['old'] == row['new']:
            row['both'] = row.pop('old')
            del row['new']
        results.append(row)
    return dict(schema='pos4_local_scene_replay_v1', scope='Independent baseline transitions with archived previous records and native detections. GT used only after all predictions. No downstream passes or propagation. Edge comparison uses explicit adjacent GT identity links only.',
                iou_method='Estimated continuous ellipsoid IoU using 4096 deterministic Sobol samples in the smaller solid with full 3D orientation.',
                gt_sha256=rt.sha(gt_path), evaluated_gt_records=sum(not g['unknown'] and f in {t['frame'] for t in trials} for (f,_),g in truth.items()),
                totals=totals, abstentions=abstentions, frames=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--first', type=int, default=2)
    parser.add_argument('--last', type=int, default=37)
    parser.add_argument('--early', type=Path, default=EARLY)
    parser.add_argument('--late', type=Path, default=LATE)
    parser.add_argument('--gt', type=Path, default=GT)
    args = parser.parse_args()
    if not 2 <= args.first <= args.last <= 37:
        parser.error('The prediction intervals cover f2–37')
    sources = [Path(__file__), SCRIPTS / 'hayes_tracking/scene_source_basins.py',
               SCRIPTS / 'hayes_tracking/scene_whole_basins.py',
               SCRIPTS / 'hayes_tracking/scene_source_review.py', SCRIPTS / 'hayes_tracking/scene_evidence.py',
               SCRIPTS / 'hayes_tracking/temporal_registration.py', SCRIPTS / 'evaluate_hayes_demo.py',
               SCRIPTS / 'evaluate_studio_overcontainment.py', SCRIPTS / 'evaluate_joint_lineage.py']
    versions = {str(p.relative_to(SCRIPTS)): rt.sha(p) for p in sources}
    trials = []
    for f in range(args.first, args.last+1):
        base = args.early if f <= 30 else args.late / f'f{f:04}' / 'Pos4/baseline'
        trials.append(replay(base, f))
        print(f'Finished local scene replay f{f}, changed {len(trials[-1]["changes"])}', file=sys.stderr, flush=True)
    receipt = evaluate(trials, args.gt)
    if any(rt.sha(p) != versions[str(p.relative_to(SCRIPTS))] for p in sources):
        raise RuntimeError('Replay implementation changed during evaluation; rerun with fixed sources')
    receipt['source_sha256'] = versions
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
