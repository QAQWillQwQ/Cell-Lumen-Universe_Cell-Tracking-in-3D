#!/usr/bin/env python3
"""Opt-in temporal ownership review after final supported centers.

Reuses a sealed baseline and final automatic predictions. A fresh sequence can
be requested with --input-dir, --start and --end. This experimental stage uses
both adjacent predicted frames, recorded alternatives and original costs. It
does not use GT, classify objects or claim a passing stable release.
"""
from copy import deepcopy
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys

import yaml

from hayes_hierarchy_runtime import resolve_resource
from hayes_temporal_runtime import (
    Volumes, canonical, digest_bytes, read_json, retry_io, sha, validate_baseline, write_json,
)
from hayes_joint_runtime import affinity, sources
from hayes_joint.continuation import continuation_support
from hayes_joint.temporal_ownership import correct_final_frame, final_conflicts, witnesses
from hayes_tracking.temporal_linkage import link_sequence

SCRIPTS = Path(__file__).resolve().parent


def profile_parent(profile):
    document = yaml.safe_load(profile.read_text())
    if document.get('schema') != 'cell_lumen_temporal_ownership_review_v1':
        raise ValueError('Expected an experimental temporal ownership profile')
    binding = document['upstream']
    parent = resolve_resource(binding['path'], SCRIPTS.parent)
    if sha(parent) != binding['sha256']:
        raise ValueError('Upstream supported center profile changed')
    return parent


def recorded_options(baseline, manifest, hierarchy, targets):
    """Read actual saved proposals; do not synthesize a missing perturbation."""
    decisions = {d['frame']: d for d in hierarchy['decisions'] if d['frame'] in targets}
    if set(decisions) != set(targets):
        raise ValueError('A witnessed conflict has no recorded baseline decision')
    wanted = {f: {o['hypothesis_id'] for o in d['solver']['alternatives']} for f, d in decisions.items()}
    events = {f: {} for f in targets}
    event_path = baseline/manifest['events_file']
    if sha(event_path) != manifest['events_sha256']:
        raise ValueError('Recorded hypothesis trace hash mismatch')
    opener = gzip.open if event_path.suffix == '.gz' else open
    with opener(event_path, 'rt') as stream:
        for line in stream:
            event = json.loads(line)
            f, hid = event.get('frame'), event.get('hypothesis_id')
            if f in wanted and event.get('kind') == 'hypothesis' and hid in wanted[f]:
                events[f][hid] = event
    if sha(event_path) != manifest['events_sha256']:
        raise ValueError('Recorded hypothesis trace changed while reading')
    records = {r['frame']: r for r in manifest['frames']}
    frames = {f['frame']: f['cells'] for f in hierarchy['frames']}
    result = {}
    for f, decision in decisions.items():
        record = records[f]
        path = baseline/record['detections_path']
        if sha(path) != record['detection_sha256']:
            raise ValueError(f'Native candidates changed at f{f}')
        native = read_json(path)['cells']
        options = []
        for item in decision['solver']['alternatives']:
            event = events[f].get(item['hypothesis_id'])
            if event:
                cells = event['proposed']
            elif item['kind'] == 'disappearance':
                cells = []
            elif item['kind'] == 'birth':
                cells = [native[item['source_indices'][0]]]
            else:
                raise ValueError(f"Missing recorded hypothesis: {item['hypothesis_id']}")
            options.append(dict(**item, cells=cells))
        result[f] = dict(frame=f, options=options, parents=frames[f-1], native_candidates=native,
                         original_choice=decision['chosen_hypotheses'])
    return result


def refine(profile, tracked, baseline, output, end=None):
    parent = profile_parent(profile)
    manifest, hierarchy, base = validate_baseline(baseline)
    tracked_seal = read_json(tracked/'prediction_seal.json')
    if (tracked_seal.get('status') != 'complete' or tracked_seal.get('gt_access') is not False
            or tracked_seal['stamp']['profile_sha256'] != sha(parent)
            or tracked_seal['stamp']['baseline_manifest_sha256'] != base['manifest_sha256']
            or tracked_seal['lineage_sha256'] != sha(tracked/'lineage.json')):
        raise ValueError('Final bodies and native candidates must come from the same sealed run')
    if output.resolve() in (tracked.resolve(), baseline.resolve()):
        raise ValueError('Output must not replace source predictions')

    def stamp():
        return dict(profile_sha256=sha(profile), tracked_seal_sha256=sha(tracked/'prediction_seal.json'),
                    tracked_lineage_sha256=sha(tracked/'lineage.json'),
                    baseline_manifest_sha256=sha(baseline/'manifest.json'),
                    baseline_lineage_sha256=sha(baseline/'lineage.json'),
                    end=end, runtime_sha256=sha(Path(__file__)), source_hashes=sources())

    inputs = stamp()
    original = read_json(tracked/'lineage.json')
    available = [f['frame'] for f in original['frames']]
    if end is not None and end not in available:
        raise ValueError('Requested last frame is absent from final predictions')
    last = end if end is not None else available[-1]
    original['frames'] = [f for f in original['frames'] if f['frame'] <= last]
    original['edges'] = [e for e in original['edges'] if e['to_frame'] <= last]
    geometry = deepcopy(original)
    frames = {f['frame']: f['cells'] for f in original['frames']}
    if list(frames) != list(range(min(frames), last+1)):
        raise ValueError('Temporal ownership requires consecutive frames')
    records = {r['frame']: r for r in manifest['frames']}
    audit, native_by_frame = [], {}
    for f, cells in frames.items():
        if f-1 not in frames or f+1 not in frames:
            continue
        r = records[f]
        raw = retry_io((baseline/r['detections_path']).read_bytes)
        if digest_bytes(raw) != r['detection_sha256']:
            raise ValueError(f'Native candidates changed at f{f}')
        native = json.loads(raw)['cells']
        protected = witnesses(native, frames[f-1], frames[f+1])
        conflicts = final_conflicts(native, cells, protected)
        if conflicts:
            audit.append(dict(frame=f, conflicts=conflicts))
            native_by_frame[f] = native
    options = recorded_options(baseline, manifest, hierarchy, set(native_by_frame)) if audit else {}
    reports, changed = [], []
    for frame in geometry['frames']:
        f = frame['frame']
        if f not in options:
            continue
        cells, report = correct_final_frame(options[f], frame['cells'], frames[f-1], frames[f+1])
        reports.append(dict(frame=f, **report))
        if report['status'] == 'corrected':
            frame['cells'] = cells
            changed.append(f)
        print(json.dumps(dict(stage='temporal_ownership', frame=f, status=report['status'])), flush=True)
    evidence = dict(audit=audit, corrections=reports, changed_frames=changed, gt_access=False)
    if changed:
        for frame in geometry['frames']:
            for cell in frame['cells']:
                cell.pop('geometry_source_id', None)
        bodies = {(f['frame'], c['cell_id']): c for f in geometry['frames'] for c in f['cells']}
        volumes = Volumes(manifest)

        def get_volume(f):
            print(json.dumps(dict(stage='ownership_texture', frame=f, last=last)), flush=True)
            return volumes.get(f)

        affinities = affinity(geometry['frames'], manifest['coordinate_system']['spacing_xyz'], get_volume)
        hierarchy['frames'] = [f for f in hierarchy['frames'] if f['frame'] <= last]
        hierarchy['edges'] = [e for e in hierarchy['edges'] if e['to_frame'] <= last]

        def progress(f, *_):
            print(json.dumps(dict(stage='ownership_lineage', frame=f, last=last)), flush=True)

        result = link_sequence(geometry, manifest, affinities, on_frame=progress,
                               division_model='predictive_separation',
                               continuation_evidence=continuation_support(geometry['frames'], hierarchy))
        seen = set()
        for frame in result['frames']:
            for cell in frame['cells']:
                source_id = cell.get('geometry_source_id', cell['cell_id'])
                key = frame['frame'], source_id
                if key in seen or key not in bodies:
                    raise ValueError('Relinking lost unique observation provenance')
                seen.add(key)
                body = bodies[key]
                if any(body[k] != cell[k] for k in ('center_xyz', 'shape_matrix')):
                    raise ValueError('Linker changed a corrected body')
                cell.update({k: deepcopy(v) for k, v in body.items() if k not in
                             ('cell_id', 'parent_id', 'event', 'hypothesis_id', 'geometry_source_id')})
                cell['final_geometry_source_id'] = source_id
        if seen != set(bodies):
            raise ValueError('Relinking removed an observation')
        evidence.update(affinities=affinities, decisions=result.pop('decisions'))
    else:
        result = original
    result['review_status'] = 'experimental_predictions_not_reviewed'
    result['ownership_refinement'] = dict(
        method='bidirectional_unique_body_witness', changed_frames=changed, gt_access=False,
        limitation='Frozen adjacent predicted bodies can be wrong; not a calibrated biological test.')
    if inputs != stamp():
        raise ValueError('Sources changed during temporal ownership review')
    output.mkdir(parents=True, exist_ok=True)
    raw = canonical(evidence)
    evidence_path = output/'ownership_evidence.json.gz'
    evidence_path.write_bytes(gzip.compress(raw, mtime=0))
    if gzip.decompress(evidence_path.read_bytes()) != raw:
        raise ValueError('Compressed evidence failed readback')
    write_json(output/'lineage.json', result)
    write_json(output/'prediction_seal.json', dict(
        status='complete', gt_access=False, stamp=inputs,
        lineage_sha256=sha(output/'lineage.json'), evidence_sha256=sha(evidence_path),
        evidence_decompressed_sha256=digest_bytes(raw), changed_frames=changed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('config', 'tracked', 'baseline', 'output', 'input-dir'):
        parser.add_argument('--'+name, type=Path, required=name in ('config', 'output'))
    parser.add_argument('--start', type=int)
    parser.add_argument('--end', type=int)
    args = parser.parse_args()
    parent = profile_parent(args.config)
    if args.input_dir:
        if args.tracked or args.baseline or args.start is None or args.end is None or args.start >= args.end:
            parser.error('A fresh run needs input directory, start and end only')
        args.tracked = args.output/'upstream'
        subprocess.run([sys.executable, str(SCRIPTS/'hayes_supported_center_runtime.py'),
                        '--config', str(parent), '--input-dir', str(args.input_dir),
                        '--start', str(args.start), '--end', str(args.end),
                        '--output', str(args.tracked)], check=True)
        args.baseline = args.tracked/'upstream/family/upstream_texture/upstream/baseline'
    elif not args.tracked or not args.baseline or args.start is not None:
        parser.error('Supply sealed tracked and baseline folders, with optional end')
    refine(args.config, args.tracked, args.baseline, args.output, args.end)


if __name__ == '__main__':
    main()
