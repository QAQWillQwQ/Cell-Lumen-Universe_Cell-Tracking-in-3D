"""Create new development profiles with current code and unchanged native detector bindings.

This creates configuration files only. It never prepares or launches a run and
does not certify algorithm accuracy or turn a development preset into stable.
"""
from pathlib import Path
from copy import deepcopy
import argparse
import hashlib
import json
import re
import yaml

HELPERS = ('__init__.py', 'regions.py', 'proposals.py', 'assignment.py', 'hierarchy.py')


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def resolve(uri, root):
    if not isinstance(uri, str) or not uri.startswith('celluniverse://'):
        raise ValueError('Expected a celluniverse resource URI')
    path = (Path(root) / uri[len('celluniverse://'):]).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError('Resource leaves C++ installation')
    return path


def profile_parent_binding(document):
    if isinstance(document.get('upstream'), dict):
        return document['upstream'], 'path', 'sha256'
    pairs = [(key, digest) for key, digest in
             [('family_profile', 'family_profile_sha256'), ('texture_profile', 'texture_profile_sha256')]
             if key in document]
    if len(pairs) != 1:
        raise ValueError('Unsupported final profile chain')
    return document, *pairs[0]


def refresh_profiles(config_path, cpp_root, tag, optimization_overrides=None, evaluation_bindings=None):
    """Write new named profiles, leaving all inputs byte-for-byte unchanged.

    Runtime and helper bindings deliberately follow current source. The native
    binary and native detector configuration must still match the old binding.
    Every old configuration link is verified before it is copied and rebound.
    """
    if not re.fullmatch(r'\d{8}\.\d{4}', tag):
        raise ValueError('Expected a YYYYMMDD.HHMM development tag')
    root = Path(cpp_root).resolve()
    source_hashes, proposed = {}, {}

    def read(path):
        path = Path(path).resolve()
        source_hashes[path] = sha(path)
        document = yaml.safe_load(path.read_text())
        if sha(path) != source_hashes[path]:
            raise ValueError('Source changed during profile read')
        return document

    def bind_file(path):
        source_hashes[path] = sha(path)
        return source_hashes[path]

    def new_profile(path, document):
        stem = re.sub(r'_\d{8}\.\d{4}$', '', Path(path).stem)
        target = root / 'config/experimental' / (stem + '_' + tag + '.yaml')
        if target.exists() or target in proposed:
            raise FileExistsError(target)
        content = yaml.safe_dump(document, sort_keys=False)
        proposed[target] = content
        return 'celluniverse://' + target.relative_to(root).as_posix(), hashlib.sha256(content.encode()).hexdigest()

    config = read(config_path)
    if config.get('schema') != 'cell_universe_full_pipeline_v1':
        raise ValueError('Expected the development full pipeline dispatch')
    policy = config.get('temporal_reference_policy', 'legacy')
    if policy not in ('legacy', 'incremental'):
        raise ValueError('Unknown temporal reference policy')
    old_base = resolve(config['baseline_profile'], root)
    baseline = read(old_base)
    section = baseline['hayes_demo']
    if section.get('schema') != 'celluniverse_hayes_demo_v1':
        raise ValueError('Expected hierarchy baseline profile')
    for key in ('binary', 'source_config'):
        binding = section[key]
        if bind_file(resolve(binding['path'], root)) != binding['sha256']:
            raise ValueError('Native detector binding changed: ' + key)
    updated_bindings = []
    bindings = [('runtime', section['runtime'])] + [(name, section['tracking_helpers'][name]) for name in HELPERS]
    for name, binding in bindings:
        path = resolve(binding['path'], root)
        expected = root / 'scripts' / ('hayes_hierarchy_runtime.py' if name == 'runtime' else 'hayes_tracking/' + name)
        if path != expected.resolve():
            raise ValueError('Development code binding names unexpected source: ' + name)
        old = binding['sha256']
        binding['sha256'] = bind_file(path)
        updated_bindings.append(dict(resource=name, path=binding['path'], before=old, after=binding['sha256']))
    overrides = deepcopy(optimization_overrides or {})
    if not isinstance(overrides, dict):
        raise ValueError('Optimization overrides must be a mapping')
    section['optimization'].update(overrides)
    base_uri, base_sha = new_profile(old_base, baseline)
    visiting = set()

    def clone(uri):
        path = resolve(uri, root)
        if path in visiting:
            raise ValueError('Cyclic final profile chain')
        visiting.add(path)
        data = read(path)
        if data.get('schema') == 'cell_lumen_joint_body_v1':
            if resolve(data['base_profile'], root) != old_base or data['base_profile_sha256'] != source_hashes[old_base]:
                raise ValueError('Final chain uses a different baseline binding')
            data.update(base_profile=base_uri, base_profile_sha256=base_sha, temporal_reference_policy=policy)
        else:
            holder, key, hkey = profile_parent_binding(data)
            parent = resolve(holder[key], root)
            if sha(parent) != holder[hkey]:
                raise ValueError('Bound upstream profile changed')
            holder[key], holder[hkey] = clone(holder[key])
        result = new_profile(path, data)
        visiting.remove(path)
        return result

    final_uri, _ = clone(config['final_profile'])
    config.update(baseline_profile=base_uri, final_profile=final_uri,
                  release_status='development_not_verified_stable', run_tag=tag)
    # Evaluation bindings may change only by an explicit reviewed file/hash
    # pair. Never change the inference frame range or pass this CSV to workers.
    eval_updates = deepcopy(evaluation_bindings or {})
    if not isinstance(eval_updates, dict):
        raise ValueError('Evaluation bindings must map job names to exact CSV bindings')
    for name, binding in eval_updates.items():
        jobs = [job for job in config['jobs'] if job['name'] == name]
        if len(jobs) != 1 or not jobs[0].get('evaluation'):
            raise ValueError('Evaluation binding requires one existing evaluated job: ' + name)
        if (not isinstance(binding, dict) or set(binding) != {'gt_csv', 'gt_sha256'}
                or not Path(binding['gt_csv']).is_absolute()
                or not re.fullmatch(r'[0-9a-f]{64}', str(binding['gt_sha256']))):
            raise ValueError('Evaluation binding requires an absolute CSV and exact SHA256')
        if bind_file(Path(binding['gt_csv']).resolve()) != binding['gt_sha256']:
            raise ValueError('Evaluation CSV changed from the reviewed binding')
        jobs[0]['evaluation'] = binding
    boundary_updates = {}
    for job in config['jobs']:
        boundary = job.get('reviewed_boundary')
        if not boundary:
            continue
        matching = [binding for binding in eval_updates.values()
                    if Path(binding['gt_csv']).resolve() == Path(boundary['csv']).resolve()]
        if matching:
            hashes = {binding['gt_sha256'] for binding in matching}
            if len(hashes) != 1:
                raise ValueError('Conflicting evaluation hashes for reviewed boundary')
            boundary['csv_sha256'] = next(iter(hashes))
            boundary_updates[job['name']] = deepcopy(boundary)
    # Keep the already chosen experiment output directory and all job scopes.
    dispatch_uri, _ = new_profile(config_path, config)
    for path, expected in source_hashes.items():
        if sha(path) != expected:
            raise ValueError('Source changed before profile refresh completed: ' + str(path))
    # All collisions and source hashes are checked before the first write.
    for path, content in proposed.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x') as stream:
            stream.write(content)
    return dict(schema='development_profile_refresh_v1', dispatch=dispatch_uri,
                baseline=base_uri, final=final_uri, temporal_reference_policy=policy,
                optimization_overrides=overrides, evaluation_bindings=eval_updates, reviewed_boundary_bindings=boundary_updates, code_bindings=updated_bindings,
                native_binary_and_source_config_unchanged=True,
                native_derived_config_checked_on_cache_use=True, tracking_reused=False,
                source_files={str(path): expected for path, expected in source_hashes.items()},
                created_files={str(path): sha(path) for path in proposed},
                launched=False, accuracy_verified=False)


def validate_runtime_profiles(dispatch_path, cpp_root):
    """Exercise real readers, not only a reimplementation of their checks."""
    import hayes_hierarchy_runtime as rt
    import hayes_evidence_runtime as evidence
    import hayes_ownership_runtime as ownership
    import hayes_supported_center_runtime as supported
    import hayes_transient_runtime as transient
    import hayes_family_pose_runtime as family
    import hayes_texture_runtime as texture
    import hayes_joint_runtime as joint
    root = Path(cpp_root).resolve()
    config = yaml.safe_load(Path(dispatch_path).read_text())
    baseline = resolve(config['baseline_profile'], root)
    rt.load_config(baseline, root)
    op = evidence.profile_parent(resolve(config['final_profile'], root))
    sp = ownership.profile_parent(op)
    tr = supported.upstream_profile(sp)
    fp, _ = transient.profile_input(tr)
    tp = family.read_profile(fp)
    j, actual_base = joint.read_profile(texture.read_profile(tp)['upstream'])
    if actual_base.resolve() != baseline or j['base_profile_sha256'] != sha(baseline):
        raise ValueError('Joint and dispatch baseline disagree')
    if j.get('temporal_reference_policy', 'legacy') != config.get('temporal_reference_policy', 'legacy'):
        raise ValueError('Joint and dispatch temporal policy disagree')
    return dict(baseline_runtime_load='passed', complete_final_profile_chain='passed',
                same_baseline=True, same_temporal_policy=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--cpp-root', type=Path, required=True)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--optimization-json', default='{}')
    parser.add_argument('--evaluation-json', default='{}')
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    receipt = refresh_profiles(args.config, args.cpp_root, args.tag, json.loads(args.optimization_json), json.loads(args.evaluation_json))
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
    receipt['runtime_validation'] = validate_runtime_profiles(resolve(receipt['dispatch'], args.cpp_root), args.cpp_root)
    args.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(dict(dispatch=receipt['dispatch'], runtime_validation=receipt['runtime_validation'], launched=False)))


if __name__ == '__main__':
    main()
