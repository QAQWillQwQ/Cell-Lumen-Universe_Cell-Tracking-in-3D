#!/usr/bin/env python3
"""Posthoc tolerance for extras intersecting explicit abnormal GT in the same frame.

Normal center assignments are frozen before overlap exemptions. Predictions,
reference labels and inference are never edited by this evaluation.
"""
import argparse
from collections import defaultdict
import copy
import csv
import json
from pathlib import Path

import numpy as np

import evaluate_hayes_demo as evaluator
from evaluate_joint_lineage import _is_abnormal
from hayes_tracking.ellipsoid_contact import ellipsoid_contact


def extra_overlaps(predictions, gt, extras, explicit_abnormal, *, same_frame=True):
    """Only caller-supplied unmatched extras can be exempted."""
    result = []
    for key in sorted(extras):
        left = predictions[key]
        witnesses = []
        for ref in sorted(explicit_abnormal):
            if same_frame and ref[0] != key[0]:
                continue
            right = gt[ref]
            delta = np.abs(left['center'] - right['center'])
            if np.any(delta > np.sqrt(left['tensor'].diagonal()) + np.sqrt(right['tensor'].diagonal())):
                continue
            contact = ellipsoid_contact(*[
                dict(center_xyz=r['center'], shape_matrix=r['tensor']) for r in (left, right)])
            if contact['relation'] == 'intersecting':
                witnesses.append(dict(gt=evaluator.point_dict(ref), contact=contact))
        if witnesses:
            result.append(dict(prediction=evaluator.point_dict(key), abnormal_intersections=witnesses))
    return result


def key(point):
    return point['frame'], point['cell_id']


def compact(lineage):
    return dict(edges=lineage['all_edges'],
                divisions={k: lineage['divisions'][k] for k in ('tp','fp','fn')},
                ignored_edges=len(lineage['ignored_edges']),
                unscorable_edges=len(lineage['unscorable_edges']))


def evaluate_one(row, *, same_frame=True):
    prediction_path, gt_path = Path(row['lineage']), Path(row['ground_truth']['path'])
    eval_path = Path(row['evaluation'])
    paths = [prediction_path, gt_path, eval_path]
    before_hashes = {str(p): evaluator.sha256(p) for p in paths}
    assert before_hashes[str(prediction_path)] == row['lineage_sha256']
    assert before_hashes[str(gt_path)] == row['ground_truth']['sha256']
    assert before_hashes[str(eval_path)] == row['evaluation_sha256']
    payload, frames, predictions, edges = evaluator.read_predictions(prediction_path)
    gt, _ = evaluator.read_gt(gt_path, frames)
    with gt_path.open(encoding='utf-8-sig', newline='') as stream:
        source_rows = list(csv.DictReader(stream))
    explicit = {k for k, r in gt.items() if _is_abnormal(source_rows[r['row_1based']-2])}
    for k in explicit:
        gt[k]['unknown'] = True
    flagged = {(fr['frame'], c['cell_id']) for fr in payload['frames'] for c in fr['cells'] if _is_abnormal(c)}
    predictions = {k:r for k,r in predictions.items() if k not in flagged}
    edges = {e for e in edges if e[0] not in flagged and e[1] not in flagged}
    gt_edges, _ = evaluator.gt_graph(gt)
    spacing = np.asarray(payload['coordinate_system']['spacing_xyz'], dtype=float)
    spacing /= np.mean(spacing[:2])
    baseline = evaluator.evaluate(predictions, gt, frames, edges, gt_edges, spacing_xyz=spacing)['gt_ellipsoid']
    saved = json.loads(eval_path.read_text())
    assert baseline['totals'] == saved['normal']['gt_ellipsoid']['centers']
    assert baseline['lineage'] == saved['normal_lineage']
    mapping = {key(pair['prediction']):key(pair['gt']) for fr in baseline['frames'] for pair in fr['pairs']}
    old_ignored = {key(p) for fr in baseline['frames'] for p in fr['ignored_predictions']}
    extras = {key(p) for fr in baseline['frames'] for p in fr['extra_predictions']}
    witnesses = extra_overlaps(predictions, gt, extras, explicit, same_frame=same_frame)
    newly_ignored = {key(r['prediction']) for r in witnesses}
    assert not (newly_ignored & set(mapping))
    after = copy.deepcopy(baseline['totals'])
    after['extra'] -= len(newly_ignored)
    after['ignored_prediction_count'] += len(newly_ignored)
    after_graph = evaluator.evaluate_graph(edges, gt_edges, gt, mapping, old_ignored | newly_ignored)
    assert after_graph['all_edges']['tp'] == baseline['lineage']['all_edges']['tp']
    assert after_graph['all_edges']['fn'] == baseline['lineage']['all_edges']['fn']
    assert after['matched'] == baseline['totals']['matched']
    assert after['missing'] == baseline['totals']['missing']
    assert before_hashes == {str(p): evaluator.sha256(p) for p in paths}
    remaining = []
    for k in sorted(extras - newly_ignored):
        nearby = []
        for ref in sorted(explicit):
            if not same_frame or ref[0] == k[0]:
                contact = ellipsoid_contact(*[dict(center_xyz=r['center'], shape_matrix=r['tensor']) for r in (predictions[k],gt[ref])])
                nearby.append(dict(gt=evaluator.point_dict(ref), contact_value=contact['contact_value'], relation=contact['relation']))
        remaining.append(dict(prediction=evaluator.point_dict(k), center_xyz=predictions[k]['center'].tolist(),
            explicit_abnormal_in_frame=nearby))
    return dict(position=row['position'], frame_range=row['frame_range'], input_hashes=before_hashes,
        abnormal_scope='same_frame' if same_frame else 'observed_space_across_evaluated_frames',
        prediction_and_gt_unchanged=True, normal_matching_unchanged=True,
        before=dict(centers=baseline['totals'], **compact(baseline['lineage'])),
        after=dict(centers=after, **compact(after_graph)), newly_ignored=witnesses,
        remaining_extras=remaining, lineage_after=after_graph,
        predicted_intersections=row['intersections'])


def self_test():
    def body(x,y=0,z=0,r=1,unknown=False):
        return dict(center=np.array([x,y,z],dtype=float),tensor=np.eye(3)*r*r,unknown=unknown,row_1based=2)
    p = {(1,'p'):body(0)}
    assert extra_overlaps(p,{(1,'a'):body(1.5)},set(p),{(1,'a')})
    assert not extra_overlaps(p,{(1,'a'):body(2)},set(p),{(1,'a')})
    assert not extra_overlaps(p,{(1,'a'):body(0,z=3)},set(p),{(1,'a')})
    assert not extra_overlaps(p,{(2,'a'):body(0)},set(p),{(2,'a')})
    assert extra_overlaps(p,{(2,'a'):body(0)},set(p),{(2,'a')},same_frame=False)
    assert not extra_overlaps(p,{(1,'a'):body(0,unknown=True)},set(p),set())
    gt={(1,'normal'):body(0),(1,'a'):body(.5,unknown=True)}
    matched,_,_=evaluator.match_frame(p,gt,'gt_ellipsoid')
    assert matched['matched']==1
    assert not extra_overlaps(p,gt,{key(v) for v in matched['extra_predictions']},{(1,'a')})
    return dict(passed=7, cases=['positive volume overlap','tangency not exempt','XY overlap but Z separated',
        'different frame not exempt in strict scope','different frame allowed only in observed spatial union scope',
        'Unknown without explicit abnormal not exempt','normal match keeps priority'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-summary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--abnormal-scope',choices=('same_frame','observed_space'),default='same_frame')
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    checks=self_test()
    source=json.loads(args.source_summary.read_text())
    results=[]
    for row in source['results']:
        result=evaluate_one(row,same_frame=args.abnormal_scope=='same_frame')
        (args.output/f"Pos{row['position']}_evaluation.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
        results.append(result)
        print(json.dumps({k:result[k] for k in ('position','before','after')},ensure_ascii=False),flush=True)
    summary=dict(schema='explicit_abnormal_volume_overlap_review_v1',
        abnormal_scope=args.abnormal_scope,
        rule='After fixed normal GT center matching, exempt only extra predictions whose 3D interiors intersect an explicit Abnormal Spheroid GT volume. Scope is either same frame or union of actually annotated abnormal volumes across evaluated frames. No distance dilation, interpolation, or label propagation. Original Unknown center exemption unchanged.',
        interpretation='Evaluation tolerance only, not inference correction or learned abnormal recognition.',
        tests=checks,source_summary=str(args.source_summary),source_sha256=evaluator.sha256(args.source_summary),
        results=[{k:r[k] for k in ('position','frame_range','before','after','input_hashes','prediction_and_gt_unchanged','normal_matching_unchanged','predicted_intersections')} | dict(newly_ignored_count=len(r['newly_ignored'])) for r in results])
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    with (args.output/'excluded_and_remaining_extras.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.writer(stream)
        writer.writerow(['position','frame','prediction_id','evaluation_status','intersecting_abnormal_gt_ids'])
        for r in results:
            for v in r['newly_ignored']:
                writer.writerow([r['position'],*key(v['prediction']),'ignored_explicit_abnormal_overlap',';'.join(w['gt']['cell_id'] for w in v['abnormal_intersections'])])
            for v in r['remaining_extras']:
                writer.writerow([r['position'],*key(v['prediction']),'still_extra',''])


if __name__=='__main__':
    main()
