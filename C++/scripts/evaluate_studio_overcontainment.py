#!/usr/bin/env python3
"""Audit a completed Studio prediction CSV against reviewed 3D ellipsoids."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re

import numpy as np

import evaluate_hayes_demo as geometry
from evaluate_joint_lineage import _iou, _is_abnormal, _sphere_samples


def load_csv(path, frames, *, reference):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not {'file', 'x', 'y', 'z', 'aRadius', 'bRadius', 'cRadius'} <= set(reader.fieldnames or ()):
            raise ValueError(f'Missing Studio geometry columns in {path}')
        records = list(reader)
    present, occupied = set(), set()
    trash = 0
    for record in records:
        match = re.search(r'(?:^|[_-])t(\d+)', record['file'], re.I)
        if not match:
            raise ValueError(f"Cannot read frame from {record['file']!r}")
        frame = int(match[1])
        if frame in frames:
            present.add(frame)
            if str(record.get('isTrash', '')).lower() in {'true', 'yes', '1'}:
                trash += 1
            else:
                occupied.add(frame)
    if reference and present != set(frames):
        raise ValueError(f'Reference CSV lacks frame(s) {sorted(set(frames) - present)}')
    rows, _ = geometry.read_gt(path, occupied)
    by_frame = {frame: {} for frame in frames}
    for key, row in rows.items():
        source = records[row['row_1based'] - 2]
        row['category'] = ('unknown' if row['unknown'] else
                           'explicit_abnormal' if _is_abnormal(source) else 'unlabeled_other')
        row['spacing'] = np.array([float(source['voxel_size_' + axis]) for axis in 'xyz'])
        by_frame[key[0]][key] = row
    return by_frame, trash


def enclosed_centers(bodies, references):
    if len(references) < 2:
        return []
    keys = list(references)
    centers = np.array([references[key]['center'] for key in keys])
    result = []
    for (frame, identity), body in bodies.items():
        delta = centers - body['center']
        squared_radii = np.einsum('ni,ij,nj->n', delta, np.linalg.inv(body['tensor']), delta)
        inside = np.flatnonzero(squared_radii <= 1. + 1e-7)
        if len(inside) >= 2:
            result.append(dict(frame=frame, body_id=identity, contained=[
                dict(gt_id=keys[i][1], category=references[keys[i]]['category'],
                     normalized_radius=round(float(np.sqrt(max(0., squared_radii[i]))), 5))
                for i in inside]))
    return result


def audit(prediction, gt, reviewed_through, start, end):
    if reviewed_through < 0 or not reviewed_through < start <= end:
        raise ValueError('Scored frames must follow the declared reviewed prefix and be in order')
    frames = range(start, end + 1)
    prediction_hash = geometry.sha256(prediction)
    preds, pred_trash = load_csv(prediction, frames, reference=False)
    gt_hash = geometry.sha256(gt)
    refs, gt_trash = load_csv(gt, frames, reference=True)
    samples = _sphere_samples()
    categories, matched_categories = Counter(), Counter()
    totals = {mode: Counter() for mode in geometry.MODES}
    multiple, gt_multiple, shapes = [], [], []
    for frame in frames:
        bodies, annotated = preds[frame], refs[frame]
        known = {key: row for key, row in annotated.items() if not row['unknown']}
        categories.update(row['category'] for row in annotated.values())
        multiple.extend(enclosed_centers(bodies, known))
        gt_multiple.extend(enclosed_centers(known, known))
        frame_spacings = [row['spacing'] for row in annotated.values()]
        spacing = frame_spacings[0] if frame_spacings else np.ones(3)
        if frame_spacings and not np.allclose(frame_spacings, spacing):
            raise ValueError(f'Mixed GT voxel calibration in frame {frame}')
        for mode in geometry.MODES:
            result, mapping, _ = geometry.match_frame(
                bodies, annotated, mode, spacing_xyz=spacing / np.mean(spacing[:2]))
            totals[mode].update({key: value for key, value in result.items() if isinstance(value, int)})
            if mode == 'gt_ellipsoid':
                for pair in result['pairs']:
                    pred_key = (frame, pair['prediction']['cell_id'])
                    gt_key = mapping[pred_key]
                    gt_row = known[gt_key]
                    matched_categories[gt_row['category']] += 1
                    shapes.append(dict(frame=frame, prediction_id=pred_key[1], gt_id=gt_key[1],
                                       category=gt_row['category'], volume_ratio=pair['ellipsoid_volume_ratio'],
                                       estimated_iou=_iou(bodies[pred_key], gt_row, samples)))
    if prediction_hash != geometry.sha256(prediction) or gt_hash != geometry.sha256(gt):
        raise RuntimeError('A source CSV changed during evaluation')
    ious = [row['estimated_iou'] for row in shapes]
    return dict(
        schema='studio_overcontainment_v1',
        prediction=dict(file=prediction.name, sha256=prediction_hash, excluded_trash=pred_trash,
                        distinct_ids=len({key[1] for rows in preds.values() for key in rows})),
        ground_truth=dict(file=gt.name, sha256=gt_hash, excluded_trash=gt_trash,
                          distinct_ids=len({key[1] for rows in refs.values() for key in rows})),
        reviewed_through=reviewed_through, scored_frames=[start, end],
        scope='Scored CSV rows only. Reviewed prefix is declared by caller. GT Unknown rows excluded. '
              'Abnormal labels apply per frame. Missing prediction frames count as zero detections.',
        gt_categories=dict(categories), gt_center_matches_by_category=dict(matched_categories),
        center_matches=totals,
        shape=dict(matched_records=len(shapes), median_iou=float(np.median(ious)) if ious else None,
                   p10_iou=float(np.quantile(ious, .1)) if ious else None,
                   largest_volume_ratio=max(shapes, key=lambda row: row['volume_ratio'], default=None),
                   method='4096 fixed Sobol samples in the smaller ellipsoid, GT-ellipsoid center matched pairs'),
        containment_rule='One oriented ellipsoid includes at least two known reference centers (squared normalized radius <= 1 + 1e-7).',
        prediction_multi_center=multiple, reference_multi_center=gt_multiple)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prediction', type=Path, required=True)
    parser.add_argument('--gt', type=Path, required=True)
    parser.add_argument('--reviewed-through', type=int, required=True, help='Last initialization frame (0 for none)')
    parser.add_argument('--start', type=int, required=True)
    parser.add_argument('--end', type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.prediction, args.gt, args.reviewed_through, args.start, args.end),
                     indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
