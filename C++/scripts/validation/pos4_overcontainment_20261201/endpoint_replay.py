"""Read archived predictions and TIFFs; print an endpoint replay receipt. No GT input.

Run with the shared Studio Python and -B. All intermediate state lives in RAM.
The f33 replay enables only the new endpoint policy on its original sealed
ownership output. It does not execute the new upstream baseline or propagate
predictions through subsequent frames.
"""
import argparse
from contextlib import ExitStack, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SCRIPTS))
import hayes_decision_recording
import hayes_evidence_runtime as evidence
import hayes_reviewed_boundary_runtime as anchor
from hayes_temporal_runtime import canonical, read_json, sha, Volumes
from hayes_tracking.shared_endpoint import review_shared_endpoints


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def check_endpoints(location):
    base, tracked = location/'baseline', location/'ownership'
    manifest, hierarchy, base_seal = evidence.validate_baseline(base)
    tracked_seal = read_json(tracked/'prediction_seal.json')
    if (tracked_seal['status'] != 'complete' or tracked_seal['gt_access'] or
            tracked_seal['stamp']['baseline_lineage_sha256'] != base_seal['lineage_sha256'] or
            sha(tracked/'lineage.json') != tracked_seal['lineage_sha256']):
        raise ValueError('Archived ownership seal mismatch')
    end = location/'evidence'
    seal = read_json(end/'prediction_seal.json')
    trim = read_json(end/'stages/trim.json')
    if (seal['status'] != 'complete' or seal['gt_access'] or
            seal['stamp']['tracked_lineage_sha256'] != tracked_seal['lineage_sha256'] or
            sha(end/'stages/trim.json') != seal['stage_hashes']['trim.json'] or
            digest(trim['result']) != trim['result_sha256']):
        raise ValueError('Archived evidence seal mismatch')
    report = trim['result']['report']
    volumes = Volumes(manifest)
    read_images = set()

    def read_image(f):
        read_images.add(f)
        return volumes.get(f)

    result = review_shared_endpoints(read_json(tracked/'lineage.json'), hierarchy,
        set(map(tuple, report['proposed'])), read_image, manifest['coordinate_system']['spacing_xyz'],
        manifest['settings']['roi_extent_multiplier'])
    return dict(root=str(location), frames=[hierarchy['frames'][i]['frame'] for i in (0,-1)],
        input_sha256=dict(manifest=base_seal['manifest_sha256'], baseline=base_seal['lineage_sha256'],
                          ownership=tracked_seal['lineage_sha256'], trim=seal['stage_hashes']['trim.json']),
        tiff_hashes_read={r['frame']: r['image_sha256'] for r in manifest['frames'] if r['frame'] in read_images},
        original_proposals=report['proposed'], original_removals=report['removed'], result=result)


def replay_finalization(location, new_profile):
    old_profile = SCRIPTS.parent/'config/experimental/JointEvidenceReviewDevelopment_20261119.2117.yaml'
    policy = evidence.read_profile(new_profile)['shared_endpoint_recenter']
    old_reader = evidence.read_profile
    virtual_files = {}

    def write_memory(path, value):
        virtual_files[Path(path)] = json.loads(json.dumps(value, allow_nan=False))

    def read_memory(path):
        return virtual_files[Path(path)] if Path(path) in virtual_files else read_json(path)

    def hash_memory(path):
        return digest(virtual_files[Path(path)]) if Path(path) in virtual_files else sha(path)

    class MemoryStages:
        def __init__(self, output, stamp):
            self.outputs = {}

        def get(self, name, calculate):
            value = calculate()
            self.outputs[name] = digest(value)
            return value

    # Archived upstream files retain their real hashes. No new full-profile
    # seal or filesystem delivery is claimed for this isolated comparison.
    with ExitStack() as context, redirect_stdout(io.StringIO()):
        for module in (evidence, anchor):
            for key, value in [('StageStore', MemoryStages), ('write_json', write_memory), ('sha', hash_memory)]:
                context.enter_context(patch.object(module, key, value))
        context.enter_context(patch.object(anchor, 'read_json', read_memory))
        context.enter_context(patch.object(hayes_decision_recording, 'install', return_value={}))
        context.enter_context(patch.object(evidence, 'read_profile',
            side_effect=lambda p: dict(old_reader(p), shared_endpoint_recenter=policy)))
        evidence.refine(old_profile, location/'ownership', location/'baseline', location/'evidence')
        result = anchor.finalize(location)
    historical = read_json(location/'anchored_final/lineage.json')
    base_seal = read_json(location/'anchored_final/prediction_seal.json')
    if sha(location/'anchored_final/lineage.json') != base_seal['lineage_sha256']:
        raise ValueError('Historical anchored lineage hash mismatch')
    corrected, = [c for c in result['frames'][-1]['cells'] if 'shared_endpoint_recenter' in c]
    links = [e for e in result['edges'] if e['to_cell_id'] == corrected['cell_id']]
    f = result['frames'][-1]['frame']
    identity = read_json(location/'boundary/export_identity_mapping.json')[corrected['cell_id']]['identity']
    if (corrected['center_xyz'] != [279,147,24] or len(result['frames'][-1]['cells']) != 27 or
            len(links) != 1 or links[0]['kind'] != 'continuation' or links[0]['from_cell_id'] != corrected['cell_id']):
        raise AssertionError('f33 endpoint regression')
    return dict(old_profile_sha256=sha(old_profile), new_profile_sha256=sha(new_profile),
        seed_sha256=sha(location/'boundary/seed.json'), history_sha256=base_seal['lineage_sha256'],
        identity_mapping_sha256=sha(location/'boundary/export_identity_mapping.json'),
        tiff_hashes_read={r['frame']:r['image_sha256'] for r in read_json(location/'baseline/manifest.json')['frames']},
        old_count=len(historical['frames'][-1]['cells']), new_count=len(result['frames'][-1]['cells']),
        archive_identity=identity, frame=f, corrected_id=corrected['cell_id'], labels=corrected['cellLabels'],
        center=corrected['center_xyz'], incoming=links, provenance=corrected['shared_endpoint_recenter'],
        boundary_mode=result['boundary_integration']['mode'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment-root', default='/Volumes/T9/🦠Cell Universe/🟣Output/1️⃣🧪Experiment🔬', type=Path)
    parser.add_argument('--profile', default=SCRIPTS.parent/'config/Algorithm_Yaml/Cell_Universe_Full_Pipline'
                        /'Development/PersistentBasinEndpointReview_20261201.1421/Profiles/FinalEvidence.yaml', type=Path)
    args = parser.parse_args()
    original = args.experiment_root/'goal_20261119/reviewed_boundary_runs_20261119.2117'
    transitions = args.experiment_root/'studio_pos4_gt30_to60_20261121.211632/transitions'
    runs = [original/p for p in ('Pos4','Pos2','Pos3')] + [transitions/f'f{f:04}'/'Pos4' for f in range(31,38)]
    comparisons = [check_endpoints(p) for p in runs]
    shifts = [s for run in comparisons for s in run['result']['shifts']]
    if shifts != [dict(frame=33, cell_id='cell_00021', center_xyz=[279,147,24])]:
        raise AssertionError('Unexpected recovery on archived controls')
    sources = {p:sha(SCRIPTS/p) for p in ('hayes_evidence_runtime.py','hayes_reviewed_boundary_runtime.py',
        'hayes_tracking/shared_endpoint.py','hayes_tracking/body_presence.py','hayes_tracking/block_presence.py',
        'hayes_tracking/body_rejection.py','hayes_tracking/ellipsoid_contact.py',
        'validation/pos4_overcontainment_20261201/endpoint_replay.py')}
    receipt = dict(scope='Shared endpoint review on sealed historical inputs. f32 to f33 evidence and anchor '
        'also recomputed in RAM on original upstream states. No future GT or full continuous rerun.',
        sources_sha256=sources, comparisons=comparisons,
        finalization=replay_finalization(transitions/'f0033/Pos4', args.profile))
    print(json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
