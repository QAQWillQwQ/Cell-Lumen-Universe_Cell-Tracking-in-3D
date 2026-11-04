#!/usr/bin/env python3
"""Export retained lineage decisions, never reconstruct missing optimizer trials.

The source lineage is copied byte for byte. Events are an audit projection of
its recorded final geometry, incoming links and (when present) chosen costs.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def export(lineage_path, input_manifest, output, image_directory=None):
    lineage_path, input_manifest, output = map(Path, (lineage_path, input_manifest, output))
    raw = lineage_path.read_bytes()
    lineage = json.loads(raw)
    source = json.loads(input_manifest.read_text())
    coordinate = lineage.get('coordinate_system', {})
    if coordinate.get('units') != 'raw_voxel' or coordinate.get('order') != 'xyz':
        raise ValueError('Explicit raw_voxel xyz geometry is required')
    if coordinate.get('spacing_xyz') != source.get('coordinate_system', {}).get('spacing_xyz'):
        raise ValueError('Lineage and image manifest voxel spacing differ')
    frames = lineage['frames']
    numbers = [int(f['frame']) for f in frames]
    if not numbers or numbers != sorted(set(numbers)) or any(b != a + 1 for a, b in zip(numbers, numbers[1:])):
        raise ValueError('Lineage frames must be unique, ordered and consecutive')
    if output.exists() and any(output.iterdir()):
        raise ValueError('Output must be empty; existing evidence will not be overwritten')
    input_rows = {int(f['frame']): f for f in source['frames']}
    image_directory = Path(image_directory or source['input_directory'])
    frame_rows = []
    for number in numbers:
        row = dict(input_rows.get(number, {'frame': number}))
        if number not in input_rows:
            matches = [p for p in image_directory.glob('*.tif*')
                       if re.search(r'(?:_t|t)(\d+)\.(?:tif|tiff)$', p.name, re.I)
                       and int(re.search(r'(?:_t|t)(\d+)\.', p.name, re.I)[1]) == number]
            if len(matches) != 1:
                raise ValueError(f'Need exactly one TIFF for frame {number}, found {len(matches)}')
            row['image_path'] = str(matches[0].resolve())
            row['image_sha256'] = sha(matches[0])
        for key in ('detections_path', 'native_csv', 'native_log'):
            if row.get(key):
                path = Path(row[key])
                path = path if path.is_absolute() else input_manifest.parent / path
                row[key] = str(path.resolve())
                hash_key = {'detections_path': 'detection_sha256', 'native_csv': 'native_csv_sha256', 'native_log': 'native_log_sha256'}[key]
                if not path.is_file() or (row.get(hash_key) and sha(path) != row[hash_key]):
                    raise ValueError(f'Missing or changed recorded input: {path}')
        if not Path(row['image_path']).is_file():
            raise ValueError(f"Missing TIFF: {row['image_path']}")
        frame_rows.append(row)
    cell_map = {(int(f['frame']), str(c['cell_id'])): c for f in frames for c in f['cells']}
    incoming = defaultdict(list)
    for edge in lineage.get('edges', []):
        incoming[(int(edge['to_frame']), str(edge['to_cell_id']))].append((int(edge['from_frame']), str(edge['from_cell_id'])))
    decisions = {int(d['frame']): d for d in lineage.get('decisions', [])}
    events = []
    for f in frames:
        number = int(f['frame'])
        chosen = {str(h.get('hypothesis_id')): h for h in decisions.get(number, {}).get('chosen', [])}
        groups = defaultdict(list)
        for cell in f['cells']:
            groups[str(cell.get('hypothesis_id') or 'retained_' + str(cell['cell_id']))].append(cell)
        for hypothesis, cells in groups.items():
            previous_keys = sorted({k for c in cells for k in incoming[(number, str(c['cell_id']))]})
            terms = chosen.get(hypothesis, {}).get('terms', {})
            value = terms.get('total')
            value = value if isinstance(value, (int, float)) and math.isfinite(value) else None
            events.append(dict(seq=len(events), frame=number, cell_id=cells[0]['cell_id'],
                kind='initialization' if number == numbers[0] else 'decision', hypothesis_id=hypothesis,
                previous=[cell_map[k] for k in previous_keys], proposed=[], accepted=cells,
                decision='accepted', cost_before=None, cost_after=value, terms=terms,
                reason='Recorded final output. Original perturbation history is unavailable for this pipeline. Accepted does not mean GT verified.',
                replay_scope='recorded_final_decisions_only', source_decision_recorded=hypothesis in chosen))
    output.mkdir(parents=True, exist_ok=True)
    (output/'lineage.json').write_bytes(raw)
    with (output/'events.jsonl').open('w') as stream:
        for event in events:
            stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + '\n')
    manifest = dict(schema='celluniverse_hayes_demo_v1', status='complete',
        method='Recorded final lineage decisions; no reconstructed perturbation trials',
        replay_scope='recorded_final_decisions_only', coordinate_system=coordinate,
        events_file='events.jsonl', lineage_file='lineage.json', frames=frame_rows,
        input_directory=str(image_directory), start=numbers[0], end=numbers[-1], event_count=len(events),
        events_sha256=sha(output/'events.jsonl'), lineage_sha256=sha(output/'lineage.json'),
        source_lineage={'path':str(lineage_path.resolve()), 'sha256':sha(lineage_path)},
        source_input_manifest={'path':str(input_manifest.resolve()), 'sha256':sha(input_manifest)},
        source_experiment_status=lineage.get('experiment_status'),
        gt_reads=0, nn_training=False,
        limitations=['Final decisions only. Missing perturbations, rejected alternatives and before costs are not invented.',
                      'Input detections are the recorded source candidates where available; they may precede later candidate augmentation.',
                      'Replay export does not certify accuracy. Evaluate against independent annotations separately.'])
    write(output/'manifest.json', manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lineage', required=True)
    parser.add_argument('--input-manifest', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--image-directory')
    args = parser.parse_args()
    result = export(args.lineage, args.input_manifest, args.output, args.image_directory)
    print(json.dumps({'manifest': str(Path(args.output)/'manifest.json'), 'start': result['start'], 'end': result['end'], 'events': result['event_count'], 'scope': result['replay_scope']}))


if __name__ == '__main__':
    main()
