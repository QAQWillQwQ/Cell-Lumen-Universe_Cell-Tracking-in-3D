"""Opt-in development run of hierarchy tracking with common-scene review.

This wrapper preserves the pinned historical runtime and presets. Resume is
allowed only for an unchanged wrapper and scorer, with one supplied algorithm
checkpoint or reviewed seed. All later observations are inferred from TIFF.
"""
from pathlib import Path
import argparse
from copy import deepcopy
import json
import math
import tifffile
import signal

from hayes_tracking.run_timing import Recorder, activate, span, observe_runtime_io
from hayes_tracking.perturb_audit import observe_pull, summarize_selection

import hayes_hierarchy_runtime as rt
import hayes_reviewed_baseline_runtime as seeded
from hayes_tracking.scene_assignment import review_assignment
from hayes_tracking.scene_evidence import compare_scenes
from hayes_tracking.scene_tracking import track_frame as coverage_track_frame
from hayes_tracking.assignment import solve_assignment as budgeted_assignment
import hayes_temporal_runtime


def timed_sha(path):
    with span('hashing', events=False):
        return rt.sha(path)


def input_stamp(args):
    """Fingerprint inputs before any tracking; external evidence is never GT."""
    scripts = Path(__file__).resolve().parent
    source_paths = [Path(__file__), Path(rt.__file__), Path(seeded.__file__),
                    Path(hayes_temporal_runtime.__file__)]
    source_paths += sorted((scripts/'hayes_tracking').glob('*.py'))
    source_paths += sorted((scripts/'hayes_joint').glob('*.py'))
    _, _, resources = rt.load_config(args.config, args.cpp_root)
    stamp = dict(schema='cell_lumen_scene_review_runner_v1',
        sources={str(p.resolve()): timed_sha(p) for p in source_paths},
        resources={k: dict(path=str(v), sha256=timed_sha(v)) for k, v in resources.items()},
        seed=timed_sha(args.seed) if args.seed else None,
        seed_kind=args.seed_kind if args.seed else None,
        baseline_config=timed_sha(args.config), input_directory=str(args.input_dir.resolve()),
        start=args.start, end=args.end, solver_seconds=args.solver_seconds,
        trace_level='full' if args.seed else args.trace_level,
        seed_provenance=args.seed_provenance if args.seed else None,
        cache_manifest=timed_sha(args.reuse_detections/'manifest.json') if args.reuse_detections else None)
    stamp['proposal_coverage'] = 'physical radius plus nearest coverage in both directions'
    return stamp, source_paths


def check_stamp(path, stamp):
    if path.exists() and json.loads(path.read_text()) != stamp:
        raise ValueError('Scene review source or inputs changed; choose a new output directory')



def validate_output_start(args, stamp_path, stamp):
    """Never adopt unbound historical checkpoints as reviewed inference."""
    check_stamp(stamp_path, stamp)
    artifacts = ('manifest.json', 'lineage.json', 'run_inputs.json', 'events.jsonl',
                 'prediction_seal.json', 'pending_prediction_seal.json')
    if not stamp_path.exists() and (
            any((args.output/name).exists() for name in artifacts)
            or any((args.output/'checkpoints').glob('*.json'))
            or any((args.output/'scene_reviews').glob('*.json'))):
        raise ValueError('Existing inference artifacts lack a matching scene-review wrapper stamp; use a new output directory')
    if not args.seed and (args.output/'manifest.json').exists():
        raise ValueError('The automatic hierarchy runner does not resume an existing manifest; use a new output directory')


def verify_source_snapshot(output, source_paths, stamp):
    scripts = Path(__file__).resolve().parent
    for source in source_paths:
        source = source.resolve()
        snapshot = output/'scene_review_sources'/source.relative_to(scripts)
        if timed_sha(snapshot) != stamp['sources'][str(source)]:
            raise ValueError('Scene-review source snapshot changed: ' + str(snapshot))


def verify_scene_review_evidence(args, stamp):
    """Verify every transitioned frame, including frames resumed from cache.

    The initial frame has no previous-parent assignment and no scene review.
    An explicitly recorded resource_limit is an incomplete image comparison,
    but a valid retained assignment receipt; it is not fabricated success.
    """
    manifest = json.loads((args.output/'manifest.json').read_text())
    lineage = json.loads((args.output/'lineage.json').read_text())
    start = int(json.loads(args.seed.read_text())['frame']) if args.seed else args.start
    frames = list(range(start, args.end+1))
    if not frames or [f['frame'] for f in manifest['frames']] != frames or [
            f['frame'] for f in lineage['frames']] != frames:
        raise ValueError('Scene-review final frame interval is incomplete or inconsistent')
    decisions = lineage['decisions']
    if (len(decisions) != len(frames)-1 or
            sorted(d['frame'] for d in decisions) != frames[1:]):
        raise ValueError('Expected one scene-review decision per frame after initialization')
    expected = {f'f{f:04}.json' for f in frames[1:]}
    actual = {p.name for p in (args.output/'scene_reviews').glob('*.json')}
    if actual != expected:
        raise ValueError('Scene-review evidence coverage mismatch: missing=' + str(sorted(expected-actual))
                         + ', unexpected=' + str(sorted(actual-expected)))
    hashes = {}
    for decision in decisions:
        frame = decision['frame']; filename = f'f{frame:04}.json'
        path = args.output/'scene_reviews'/filename
        review = json.loads(path.read_text())
        solver = decision['solver']; compact = solver.get('scene_review')
        if not isinstance(compact, dict):
            raise ValueError(f'Missing scene-review decision receipt in frame {frame}')
        digest = timed_sha(path)
        if (compact.get('evidence_path') != 'scene_reviews/'+filename
                or compact.get('evidence_sha256') != digest):
            raise ValueError(f'Scene-review evidence hash or path mismatch in frame {frame}')
        if review.get('frame') != frame or review.get('source_stamp') != stamp:
            raise ValueError(f'Scene-review evidence frame or source stamp mismatch in frame {frame}')
        chosen = decision['chosen_hypotheses']
        selections = [chosen, compact.get('selected'), review.get('selected'),
                      solver.get('selected_after_scene_review')]
        if any(not isinstance(ids, list) or len(ids) != len(set(ids))
               or sorted(ids) != sorted(chosen) for ids in selections):
            raise ValueError(f'Scene-review selected hypotheses disagree in frame {frame}')
        alternatives = solver.get('alternatives')
        if alternatives is not None:
            if (any(type(o.get('selected')) is not bool for o in alternatives)
                    or sorted(o['hypothesis_id'] for o in alternatives if o['selected']) != sorted(chosen)):
                raise ValueError(f'Scene-review solver selected flags disagree in frame {frame}')
        hashes[filename] = digest
    return hashes

def initialize_provenance(document, args):
    document['proposal_coverage'] = 'physical radius plus nearest coverage in both directions; no forced ancestry'
    if not args.seed:
        return
    manual = args.seed_kind == 'reviewed'
    document.update(gt_reads=int(manual), manual_initialization=manual,
                    initialization_kind=args.seed_kind,
                    initialization_description=args.seed_provenance,
                    future_gt_reads=0)
    if 'method' in document:
        document['method'] = ('Reviewed boundary' if manual else 'Algorithm checkpoint') + ' then native brightness and hierarchy tracking with scene review'
    if 'limitations' in document:
        document['limitations'] = [
            item for item in document['limitations']
            if not item.startswith('Only the first frame is supplied by the user')]
        document['limitations'].append(
            'The boundary is supplied, not inferred in this run. Historical initialization: ' + args.seed_provenance)


def seed_event(event, args):
    """Describe an algorithm checkpoint accurately before any trace is written."""
    if args.seed and event.get('kind') == 'initialization':
        event = dict(event, initialization_kind=args.seed_kind,
                     hypothesis_id='reviewed_boundary' if args.seed_kind == 'reviewed' else 'algorithm_checkpoint',
                     reason=('Reviewed boundary supplied by the user. ' if args.seed_kind == 'reviewed'
                             else 'Previous algorithm checkpoint supplied. ') +
                            'This boundary frame was not inferred in this run. ' + args.seed_provenance)
    return event


class OutputGuard:
    """Only the outer runner can publish a complete scene-review result.

    Underlying historical runners finish before this wrapper verifies its source
    stamp. Their seal is provisional until every wrapper check has passed.
    """
    def __init__(self, args, writer):
        self.args, self.writer = args, writer
        self.output = args.output.resolve()

    def write(self, path, value):
        path = Path(path)
        if path.resolve().parent == self.output:
            if path.name in ('manifest.json', 'lineage.json', 'prediction_seal.json'):
                value = deepcopy(value)
                initialize_provenance(value, self.args)
            if path.name == 'manifest.json' and value.get('status') == 'complete':
                value['status'] = 'finalizing_scene_review'
            if path.name == 'prediction_seal.json':
                value['status'] = 'pending_scene_review'
                path = self.output/'pending_prediction_seal.json'
        self.writer(path, value)

    def fail(self, error):
        # Keep evidence, but no complete seal may survive a failed final check.
        final = self.output/'prediction_seal.json'
        if final.exists():
            invalid = json.loads(final.read_text())
            invalid.update(status='invalid', failure=str(error))
            self.writer(self.output/'invalid_prediction_seal.json', invalid)
            final.unlink()
        manifest_path = self.output/'manifest.json'
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text())
            initialize_provenance(manifest, self.args)
            manifest.update(status='failed', error=str(error))
            self.writer(manifest_path, manifest)


def run(args):
    with Recorder(args.output/'timing') as recorder:
        with activate(recorder):
            with span('baseline_total'):
                return _run(args)


def _run(args):
    if not math.isfinite(args.solver_seconds) or args.solver_seconds <= 0:
        raise ValueError('Solver time budget must be finite and positive')
    if args.seed and not args.seed_kind:
        raise ValueError('Specify whether the seed is reviewed or an algorithm checkpoint')
    if args.seed and args.reuse_detections:
        raise ValueError('Seeded runs use fresh native detections; detection reuse is for full automatic runs')
    args.output.mkdir(parents=True, exist_ok=True)
    with span('input_provenance'):
        stamp, source_paths = input_stamp(args)
    stamp_path = args.output/'scene_review_inputs.json'
    validate_output_start(args, stamp_path, stamp)
    seed = json.loads(args.seed.read_text()) if args.seed else None
    original_pull = rt.pull
    original_track = rt.track_frame
    original_global_solver = rt.solve_assignment
    original_writer, original_trace = rt.write_json, rt.Trace
    guard = OutputGuard(args, original_writer)
    # Reopening an output must not expose an old complete seal while new work
    # is running. Preserve it as evidence rather than silently deleting it.
    existing_seal = args.output/'prediction_seal.json'
    if existing_seal.exists():
        old_hash = timed_sha(existing_seal)
        existing_seal.replace(args.output/f'previous_prediction_seal_{old_hash}.json')
    rt.write_json = guard.write
    class ProvenanceTrace(original_trace):
        def emit(self, **event):
            if event.get('kind') == 'pull_summary':
                if not hasattr(self, 'pull_summaries'):
                    self.pull_summaries = {}
                self.pull_summaries.setdefault(event['frame'], {})[event['hypothesis_id']] = event
            with span('trace_write', events=False, frame=event.get('frame')):
                return super().emit(**seed_event(event, args))
    rt.Trace = ProvenanceTrace
    rt.pull = lambda *a, **kw: observe_pull(original_pull, *a, **kw)
    rt.solve_assignment = lambda parents, candidates, hypotheses, birth, death: budgeted_assignment(
        parents, candidates, hypotheses, birth, death, seconds=args.solver_seconds)

    def frame_track(volume, parents, candidates, frame, trace, settings, spacing, serial):
        if seed:
            # An algorithm checkpoint can contain IDs larger than its current
            # object count; never reuse an old identity for a new daughter.
            if frame == int(seed['frame']) + 1:
                serial = max(serial, int(seed.get('next_id', serial)))
        original_solver = rt.solve_assignment
        review_report = None

        def solver(previous, detections, hypotheses, birth, death):
            nonlocal review_report
            with span('initial_assignment', frame=frame):
                chosen, original = original_solver(previous, detections, hypotheses, birth, death)
            def score_fixed_identity(parent_index, source_indices, bodies):
                # Identity review borrows the already selected geometry. Its
                # pixel score is recorded on full support, but only structural
                # terms decide between exactly identical rendered scenes.
                allowed = sorted({i for option in hypotheses
                                  if option['parent_index'] == parent_index
                                  for i in option['source_indices']})
                support = [detections[i] for i in allowed] + list(bodies)
                domain = rt.Domain(volume, previous[parent_index], support, settings, spacing)
                if not domain.valid(bodies):
                    raise ValueError('Borrowed scene geometry is outside valid image support')
                with span('identity_residual_score', frame=frame):
                    return domain.score(bodies, exact=True), domain.description
            def historical_separation(indices):
                from hayes_tracking.scene_persistence import historical_basin_separation
                prior_lineage = json.loads((args.output/'lineage.json').read_text())
                prior_manifest = json.loads((args.output/'manifest.json').read_text())
                records = {r['frame']: r for r in prior_manifest['frames'] if r['frame'] < frame}
                def image_loader(f):
                    record = records[f]; path = Path(record['image_path'])
                    if timed_sha(path) != record['image_sha256']:
                        raise ValueError('Historical image changed during scene review')
                    with span('historical_image_read', frame=frame, image_frame=f):
                        return tifffile.imread(path)
                with span('historical_separation', frame=frame):
                    return historical_basin_separation(prior_lineage, frame, previous,
                        indices, spacing, image_loader)
            def timed_compare(*a, **kw):
                with span('scene_image_comparison', frame=frame):
                    return compare_scenes(*a, **kw)
            def contact_proposals(merge, death):
                from hayes_tracking.scene_contact_proposals import shared_observation_hypotheses
                return shared_observation_hypotheses(rt, volume, previous, detections,
                    merge, death, settings, spacing, trace, frame)
            with span('scene_review', frame=frame):
                selected, report = review_assignment(volume, previous, detections, hypotheses,
                    chosen, original, settings, spacing, timed_compare,
                    score_option=score_fixed_identity, historical_separation=historical_separation,
                    contact_proposals=contact_proposals)
            review_report = report['scene_review']
            audit_path = args.output/'scene_reviews'/f'f{frame:04}.json'
            audit_path.parent.mkdir(exist_ok=True)
            rt.write_json(audit_path, dict(frame=frame, source_stamp=stamp, **review_report))
            compact = deepcopy(review_report)
            for r in compact['reviews']:
                r.pop('image_evidence', None)
            for r in compact['volume_flags']:
                r.pop('image_evidence', None)
            compact.update(evidence_path=str(audit_path.relative_to(args.output)), evidence_sha256=timed_sha(audit_path))
            report['scene_review'] = compact
            report['objective'] = compact['selected_legacy_objective']
            if any(r['changed'] for r in compact['reviews']):
                report['status'] = 'Legacy optimum revised by experimental scene and identity review'
                report['mip_gap'] = None
            return selected, report

        rt.solve_assignment = solver
        try:
            with span('tracking_frame', frame=frame):
                cells, edges, serial, decision = coverage_track_frame(rt, volume, parents, candidates,
                    frame, trace, settings, spacing, serial)
        finally:
            rt.solve_assignment = original_solver
        with span('effect_summary', frame=frame):
            summaries = getattr(trace, 'pull_summaries', {}).pop(frame, {})
            effect = summarize_selection(list(summaries.values()), decision['chosen_hypotheses'])
            effect['frame'] = frame
            effect['raw_residual_winners'] = decision['raw_residual_winners']
            effect['raw_residual_winners_selected'] = sum(
                hid in decision['chosen_hypotheses'] for hid in decision['raw_residual_winners'].values())
            effect['raw_residual_scope'] = 'Each parent has its own fixed ROI. These winners are not a common-scene comparison across different parents.'
            effect_path = args.output/'perturbation_effect'/f'f{frame:04}.json'
            effect_path.parent.mkdir(exist_ok=True)
            rt.write_json(effect_path, effect)
            trace.emit(cell_id='__frame__', kind='perturbation_effect',
                hypothesis_id='frame_selection_summary', previous=[], proposed=[], accepted=[],
                cost_before=None, cost_after=None, terms={}, decision='evaluated',
                reason='Perturbation summaries joined to the actual initial tracking selection after scene review; later joint refinement is separate.',
                **effect)
        if review_report:
            for r in review_report['reviews']:
                ids = r.get('selected_after', r['selected_before'])
                selected = [c for c in cells if c.get('hypothesis_id') in ids]
                trace.emit(frame=frame, cell_id=r['parent_ids'][0], kind='scene_review',
                    hypothesis_id='joint_scene_review', previous=[], proposed=selected, accepted=selected,
                    cost_before=None, cost_after=None, terms={}, decision=r['status'],
                    reason=r['reason'], review_path=f'scene_reviews/f{frame:04}.json',
                    identity_plan=ids, old_local_cost_is_not_common_scene_cost=True)
        print(json.dumps(dict(stage='scene_review', frame=frame,
            changed=sum(r['changed'] for r in (review_report or {}).get('reviews', [])),
            reviews=len((review_report or {}).get('reviews', [])))), flush=True)
        return cells, edges, serial, decision

    rt.track_frame = frame_track
    try:
        # Snapshot preparation also stays provisional and invalidates this
        # attempt on failure, instead of preserving a misleading final seal.
        with span('source_snapshot'):
            rt.write_json(stamp_path, stamp)
            dest = args.output/'scene_review_sources'; dest.mkdir(parents=True, exist_ok=True)
            for p in source_paths:
                relative = p.resolve().relative_to(Path(__file__).resolve().parent)
                target = dest/relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(p.read_bytes())
            verify_source_snapshot(args.output, source_paths, stamp)
        if args.seed:
            seeded.run(args)
        else:
            with observe_runtime_io(rt):
                rt.run(args)
        with span('final_provenance_and_seal'):
            if input_stamp(args)[0] != stamp:
                raise ValueError('Sources or inputs changed during inference; output is not sealed for scene review')
            verify_source_snapshot(args.output, source_paths, stamp)
            review_hashes = verify_scene_review_evidence(args, stamp)
            if input_stamp(args)[0] != stamp:
                raise ValueError('Sources or inputs changed during final evidence verification')
            manifest_path = args.output/'manifest.json'; seal_path = args.output/'prediction_seal.json'
            manifest = json.loads(manifest_path.read_text())
            seal = json.loads((args.output/'pending_prediction_seal.json').read_text())
            for name, key in [('lineage.json', 'lineage_sha256'),
                              (manifest['events_file'], 'events_sha256')]:
                actual = timed_sha(args.output/name)
                if seal.get(key) != actual or manifest.get(key) != actual:
                    raise ValueError('Underlying provisional output hash changed: ' + name)
            manifest['scene_review'] = dict(**stamp, directory='scene_reviews',
                source_snapshot='scene_review_sources',
                policy='Shared voxels, six-model consensus; only restore two existing continuations',
                stable_release=False)
            initialize_provenance(manifest, args)
            initialize_provenance(seal, args)
            manifest['status'] = seal['status'] = 'complete'
            # Lineage provenance was written correctly by the guard from the first
            # frame, so replay/partial output never falsely claims manual input.
            manifest['lineage_sha256'] = seal['lineage_sha256'] = timed_sha(args.output/'lineage.json')
            original_writer(manifest_path, manifest)
            seal['manifest_sha256'] = timed_sha(manifest_path)
            seal['scene_review_inputs_sha256'] = timed_sha(stamp_path)
            seal['scene_review_hashes'] = review_hashes
            original_writer(seal_path, seal)
    except BaseException as error:
        guard.fail(error)
        raise
    finally:
        rt.pull = original_pull
        rt.track_frame = original_track
        rt.solve_assignment = original_global_solver
        rt.write_json, rt.Trace = original_writer, original_trace


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('config', 'input-dir', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--seed', type=Path)
    p.add_argument('--seed-kind', choices=('algorithm', 'reviewed'))
    p.add_argument('--seed-provenance', default='See seed hash; historical initialization must be stated separately')
    p.add_argument('--end', type=int, required=True)
    p.add_argument('--start', type=int)
    p.add_argument('--cpp-root', type=Path)
    p.add_argument('--reuse-detections', type=Path)
    p.add_argument('--solver-seconds', type=float, default=120.)
    p.add_argument('--trace-level', choices=('full','decisions'), default='decisions')
    p.add_argument('--resume-budget-only', action='store_true')
    p.set_defaults(validate_only=False)
    args = p.parse_args()
    if not args.seed and args.start is None:
        p.error('Provide --start for full automatic inference or an explicit --seed')
    signal.signal(signal.SIGTERM, rt.cancel); signal.signal(signal.SIGINT, rt.cancel)
    run(args)
