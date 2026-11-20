"""Compare native stage IO and final completeness gates with the frozen Python logic."""
import argparse
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--scripts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.scripts))
    from full_pipeline_quality import scan_statuses, stage_quality_gate, pipeline_quality_report
    from hayes_temporal_runtime import StageStore, sha, write_json
    rows = []
    serial = 0

    def invoke(request, expected_success=True, preexec_fn=None):
        nonlocal serial
        serial += 1
        request_path = args.output / f'request_{serial:03d}.json'
        request_path.write_text(json.dumps(request, ensure_ascii=False))
        result = subprocess.run([str(args.binary), str(request_path)], capture_output=True,
                                text=True, timeout=30, preexec_fn=preexec_fn)
        (args.output / f'result_{serial:03d}.stdout').write_text(result.stdout)
        (args.output / f'result_{serial:03d}.stderr').write_text(result.stderr)
        assert (result.returncode == 0) == expected_success, (request, result.returncode, result.stderr)
        return json.loads(result.stdout) if result.returncode == 0 else None

    def normalized(value):
        value = copy.deepcopy(value)
        # Python uses a set to traverse cache locations; ordering of failure
        # messages is not an algorithmic choice. Their complete fields must match.
        if isinstance(value, dict):
            for key in ('execution_failures', 'evidence_warnings'):
                if key in value:
                    value[key] = sorted(value[key], key=lambda row: json.dumps(row, sort_keys=True))
        return value

    models = [dict(background=b, template=t, status='scored')
              for b in ('constant', 'affine', 'quadratic') for t in ('mask', 'smooth')]
    fixtures = {
        'empty': {}, 'scored': dict(status='selected', model_reports=models),
        'cached': dict(evidence_reused=True, image_evidence=dict(status='selected', model_reports=models)),
        'cache_key_last': dict(image_evidence=dict(status='needs_review', model_reports=models), evidence_reused=True),
        'missing_cached_evidence': dict(evidence_reused=True),
        'unknown_cache': dict(evidence_reused=True, image_evidence=dict(status='unknown')),
        'missing_cached_model': dict(evidence_reused=True, image_evidence=dict(status='selected', model_reports=models[:-1])),
        'duplicate_cached_model': dict(evidence_reused=True, image_evidence=dict(status='selected', model_reports=[models[0]] * 6)),
        'cached_rejection': dict(evidence_reused=True, image_evidence=dict(status='ruled_out', omitted_models=[{}] * 5)),
        'rejection': dict(status='ruled_out', omitted_models=[{}] * 5),
        'unknown_model': dict(model_reports=[{}, dict(status='unknown'), dict(status=0), dict(status=None)]),
        'strings_not_statuses': dict(payload='"status":"failed"', object={'not_status': 'resource_limit'}),
        'unicode_and_escapes': {'中文/\n': {'status': 'failed'}, 'model_reports': models},
        'nested_cache': {'0': dict(evidence_reused=True, image_evidence=dict(status='selected', model_reports=models)),
                         'objects': [dict(status='selected', model_reports=models)]},
        'long_irrelevant_payload': {'data': 'abcdef\"\\' * 20000, 'model_reports': models},
    }
    for status in ('resource_limit', 'fit_failed', 'invalid_input', 'failed', 'cancelled', 'incomplete',
                   'flat_image', 'insufficient_blocks', 'outside_image'):
        fixtures['status_' + status] = dict(status=status, model_reports=[dict(status=status)])
        fixtures['cache_' + status] = dict(evidence_reused=True, image_evidence=dict(status=status, model_reports=[dict(status=status)]))
    for name, fixture in fixtures.items():
        path = args.output / (name + '.json')
        path.write_text(json.dumps(fixture, ensure_ascii=True, separators=(',', ':')))
        expected = scan_statuses(path)
        actual = invoke(dict(operation='scan', path=str(path)))
        assert normalized(actual) == normalized(expected), (name, actual, expected)
        rows.append(dict(name=name, passed=True))

    escaped = args.output / 'escaped_key.json'
    escaped.write_text('{"sta\\u0074us":"failed","mod\\u0065l_reports":[]}')
    assert invoke(dict(operation='scan', path=str(escaped))) == scan_statuses(escaped)
    rows.append(dict(name='escaped_status_key', passed=True))
    compressed = args.output / 'compressed.json.gz'
    compressed.write_bytes(gzip.compress(json.dumps(fixtures['cached']).encode(), mtime=0))
    assert invoke(dict(operation='scan', path=str(compressed))) == scan_statuses(compressed)
    rows.append(dict(name='gzip_scan', passed=True))
    malformed = ['{', '[1,', '{"status":', '[] false', '{"x":01}', '{"x":1e}',
                 '{"x":.3}', '{"x":NaN}', '{"x":"\\q"}', '{"x":"abc}', '[true,]', '{"x":false,}']
    for i, payload in enumerate(malformed):
        path = args.output / f'malformed_{i}.json'; path.write_text(payload)
        try:
            scan_statuses(path)
            raise AssertionError('Reference accepted malformed JSON')
        except ValueError:
            pass
        invoke(dict(operation='scan', path=str(path)), False)
        rows.append(dict(name=f'malformed_{i}', passed=True))
    truncated = args.output / 'truncated.json.gz'; truncated.write_bytes(compressed.read_bytes()[:-6])
    invoke(dict(operation='scan', path=str(truncated)), False)
    rows.append(dict(name='truncated_gzip', passed=True))
    invoke(dict(operation='scan', path=str(args.output / 'long_irrelevant_payload.json'), token_limit_bytes=100), False)
    rows.append(dict(name='explicit_token_budget', passed=True))
    depth = args.output / 'depth.json'; depth.write_text('[' * 12 + '{}' + ']' * 12)
    invoke(dict(operation='scan', path=str(depth), depth_limit=8), False)
    rows.append(dict(name='explicit_depth_budget', passed=True))
    invoke(dict(operation='scan', path=str(args.output / 'scored.json'), record_limit=1), False)
    rows.append(dict(name='explicit_record_budget', passed=True))
    invoke(dict(operation='scan', path=str(args.output / 'scored.json'), metadata_limit_bytes=1), False)
    rows.append(dict(name='explicit_metadata_budget', passed=True))

    def stage(name, failure=False, temporal=False, compressed=False):
        folder = args.output / name; folder.mkdir()
        lineage = folder / 'lineage.json'; lineage.write_text('{"frames":[],"edges":[]}')
        evidence = dict(status='resource_limit' if failure else 'selected', model_reports=models)
        seal = dict(status='complete', lineage_sha256=sha(lineage))
        if compressed:
            raw = json.dumps(evidence).encode()
            path = folder / 'ownership_evidence.json.gz'; path.write_bytes(gzip.compress(raw, mtime=0))
            seal.update(evidence_sha256=sha(path), evidence_decompressed_sha256=hashlib.sha256(raw).hexdigest())
        else:
            store = folder if temporal else folder / 'stages'; store.mkdir(exist_ok=True)
            path = store / 'evidence.json'; path.write_text(json.dumps(dict(result=evidence)))
            seal['stage_hashes'] = {path.name: sha(path)}
            seal['stamp'] = dict(schema='hayes_temporal_runtime_v1' if temporal else 'later_stage')
        (folder / 'prediction_seal.json').write_text(json.dumps(seal))
        return folder

    baseline = dict(algorithm_execution_complete=True, all_requested_comparisons_scored=True,
                    evidence_warnings=[], attempted_model_results=0, completed_model_results=0)
    for name, flags in [('ordinary', {}), ('temporal', dict(temporal=True)), ('ownership', dict(compressed=True))]:
        folder = stage(name, **flags)
        expected = stage_quality_gate(folder, sha, write_json)
        actual = invoke(dict(operation='stage_gate', path=str(folder)))
        assert normalized(actual) == normalized(expected), name
        rows.append(dict(name='stage_gate_' + name, passed=True))
    expected = pipeline_quality_report(args.output, baseline, ['ordinary', 'temporal', 'ownership'], sha, write_json)
    actual = invoke(dict(operation='pipeline_gate', path=str(args.output), baseline=baseline,
                         stages=['ordinary', 'temporal', 'ownership']))
    assert actual == expected
    rows.append(dict(name='pipeline_gate', passed=True))
    folder = stage('failed_computation', failure=True)
    try:
        stage_quality_gate(folder, sha, write_json)
        raise AssertionError('Reference accepted failed computation')
    except RuntimeError:
        expected = json.loads((folder / 'quality_gate.json').read_text())
    invoke(dict(operation='stage_gate', path=str(folder)), False)
    actual = json.loads((folder / 'quality_gate.json').read_text())
    assert actual == expected and not actual['algorithm_execution_complete']
    rows.append(dict(name='failed_stage_blocks_final', passed=True))
    folder = stage('unrecorded'); (folder / 'stages' / 'unrecorded.json').write_text('{}')
    invoke(dict(operation='stage_gate', path=str(folder)), False)
    rows.append(dict(name='unrecorded_evidence_rejected', passed=True))
    folder = stage('tampered'); (folder / 'stages' / 'evidence.json').write_text('{}')
    invoke(dict(operation='stage_gate', path=str(folder)), False)
    rows.append(dict(name='tampered_evidence_rejected', passed=True))
    (args.output / 'ordinary' / 'lineage.json').write_text('{"tampered":true}')
    invoke(dict(operation='pipeline_gate', path=str(args.output), baseline=baseline, stages=['ordinary']), False)
    rows.append(dict(name='tampered_before_export_rejected', passed=True))

    stamp = dict(schema='test', source_sha256='abc', unicode='细胞')
    value = dict(values=[0.0, -0.0, 1e-30, 1e30, True, None], identity='000001', cell='光团')
    python_store = args.output / 'python_store'
    store = StageStore(python_store, stamp); assert store.get('step.json', lambda: value) == value
    actual = invoke(dict(operation='stage_get', path=str(python_store), stamp=stamp, name='step.json', fail_compute=True))
    assert actual['compute_calls'] == 0 and actual['result'] == value
    rows.append(dict(name='python_record_reused_by_native', passed=True))
    native_store = args.output / 'native_store'
    actual = invoke(dict(operation='stage_get', path=str(native_store), stamp=stamp, name='step.json', value=value))
    assert actual['compute_calls'] == 1 and actual['result'] == value
    def must_not_run(): raise AssertionError('Cached complete result was recalculated')
    assert StageStore(native_store, stamp).get('step.json', must_not_run) == value
    rows.append(dict(name='native_record_reused_by_python', passed=True))
    invoke(dict(operation='stage_get', path=str(native_store), stamp=dict(stamp, source_sha256='changed'), name='step.json'), False)
    rows.append(dict(name='changed_source_rejected', passed=True))
    path = native_store / 'step.json'; record = json.loads(path.read_text()); record['result']['cell'] = 'changed'; path.write_text(json.dumps(record))
    invoke(dict(operation='stage_get', path=str(native_store), stamp=stamp, name='step.json'), False)
    rows.append(dict(name='corrupt_record_rejected', passed=True))
    failed = args.output / 'failed_store'
    invoke(dict(operation='stage_get', path=str(failed), stamp=stamp, name='step.json', fail_compute=True), False)
    assert not (failed / 'step.json').exists()
    rows.append(dict(name='computation_error_not_published', passed=True))
    old = args.output / 'preserved.json'; old.write_text('{"old":true}')
    before = old.read_bytes()
    def limit_write():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
    invoke(dict(operation='write', path=str(old), value=value), False, limit_write)
    assert old.read_bytes() == before and not list(args.output.glob('.preserved.json.*.partial'))
    rows.append(dict(name='disk_write_failure_preserves_existing', passed=True))
    invoke(dict(operation='read', path=str(escaped), json_limit_bytes=1), False)
    rows.append(dict(name='json_memory_limit', passed=True))
    actual = invoke(dict(operation='sha', path=str(compressed)))
    assert actual['sha256'] == sha(compressed)
    rows.append(dict(name='streamed_sha', passed=True))
    receipt = dict(schema='native_run_io_parity_v1', passed=len(rows), total=len(rows), cases=rows,
                   binary=str(args.binary), binary_sha256=sha(args.binary), test_sha256=sha(__file__),
                   references={name: sha(args.scripts / name) for name in ['full_pipeline_quality.py', 'hayes_temporal_runtime.py']},
                   scope='Stage integrity and IO only. This is not a complete native algorithm run or GT accuracy result.')
    (args.output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(dict(passed=len(rows), total=len(rows))))


if __name__ == '__main__':
    main()
