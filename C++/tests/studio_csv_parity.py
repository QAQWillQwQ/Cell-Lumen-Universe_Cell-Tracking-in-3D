"""Validate native CSV using both the original exporter and installed Studio reader."""
import argparse
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys

import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--scripts', type=Path, required=True)
    p.add_argument('--studio', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args(); args.output.mkdir(parents=True, exist_ok=False)
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ.setdefault('CELL_GENESIS_USE_TMP_NAPARI_DIRS', '1')
    sys.path.insert(0, str(args.scripts)); sys.path.insert(0, str(args.studio))
    from export_hayes_studio_review import export
    from celluniverse_napari_app.tracking.auto_lineage_io import load_selection
    from celluniverse_napari_app.core.geometry import rotation_matrix_from_euler
    from celluniverse_napari_app.annotations.annotation_metadata import annotation_color
    sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
    results = []
    serial = 0

    def invoke(request, success=True, preexec_fn=None):
        nonlocal serial
        serial += 1; path = args.output / f'command_{serial}.json'
        path.write_text(json.dumps(request, ensure_ascii=False))
        r = subprocess.run([str(args.binary), str(path)], capture_output=True, text=True,
                           timeout=30, preexec_fn=preexec_fn)
        (args.output / f'command_{serial}.stdout').write_text(r.stdout)
        (args.output / f'command_{serial}.stderr').write_text(r.stderr)
        assert (r.returncode == 0) == success, (request, r.returncode, r.stderr)
        return json.loads(r.stdout) if success else None

    def read(path):
        with path.open(encoding='utf-8-sig', newline='') as stream:
            parser = csv.DictReader(stream); return list(parser.fieldnames), list(parser)

    def body(cid, xyz, axes, angles, parent=None, event='continuation', labels=None):
        r = rotation_matrix_from_euler(*angles)
        return dict(cell_id=cid, center_xyz=xyz, shape_matrix=(r @ np.diag(np.square(axes)) @ r.T).tolist(),
                    parent_id=parent, event=event, cellLabels=labels or [])

    for case, scale, first in [('ordinary', 2.5, 1), ('review_boundary', 4., 80), ('isotropic', 1., 1)]:
        folder = args.output / case; folder.mkdir()
        source = folder / 'lineage.json'; manifest = folder / 'manifest.json'; schema = folder / 'schema.csv'
        frames = []
        for offset in range(3):
            f = first + offset
            cells = [body('000001', [20.+offset, 30., 7.], [5., 3., 2.], [.1, .3, -.4], event='root' if offset == 0 else 'continuation'),
                     body('异常\"光团', [7., 8.+offset, 9.], [2., 2., 2.], [0., 0., 0.], event='root' if offset == 0 else 'continuation', labels=['Abnormal Spheroid']),
                     body('third', [35., 14., 10.+offset], [4., 3., 1.], [.4, np.pi/2, 0.], event='root' if offset == 0 else 'continuation')]
            if offset == 2:
                cells = cells[1:] + [body('daughterA', [18., 31., 7.], [3., 2., 1.5], [-.2, .5, .3], '000001', 'division'),
                                    body('daughterB', [26., 29., 7.], [3., 2., 1.5], [.1, -.7, .8], '000001', 'division')]
            cells[0]['classification_review'] = {'status': 'needs_review', 'note': '保留,"文字"\nline two'}
            frames.append(dict(frame=f, cells=cells))
        edges = []
        for i, frame in enumerate(frames[1:], 1):
            for c in frame['cells']:
                edges.append(dict(from_frame=frame['frame']-1, to_frame=frame['frame'], from_cell_id=c['parent_id'] or c['cell_id'],
                                  to_cell_id=c['cell_id'], kind='division' if c['parent_id'] else 'continuation'))
        lineage = dict(coordinate_system=dict(order='xyz', units='raw_voxel'), frames=frames, edges=edges)
        source.write_text(json.dumps(lineage, ensure_ascii=False))
        manifest_data = dict(frames=[dict(frame=f['frame'], image_path=str(folder / f"SPIMA_t{f['frame']:03d}.tif")) for f in frames])
        manifest.write_text(json.dumps(manifest_data))
        (folder / 'prediction_seal.json').write_text(json.dumps(dict(status='complete', lineage_sha256=sha(source))))
        fields = ['file','name','cellType','x','y','z','displayZ','aRadius','bRadius','cRadius','displayCRadius',
                  'theta_x','theta_y','theta_z','finalized','isTrash','cellAge','nodeId','parentId','lineageRoot',
                  'lineageColor','lineageColorMode','manualLineageLinked','annotationGeometrySchema','cellLabels',
                  'autoLineageStatus','autoLineageReviewStatus','autoLineageSource','autoLineageEvidence',
                  'notes','description','unused,"header"','voxel_size_x','voxel_size_y','voxel_size_z']
        with schema.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
            writer.writerow(dict(file='not_a_prediction.tif', name='DO_NOT_COPY_GT_ID', x=99999, y=99999, z=99999,
                                 voxel_size_x=.5, voxel_size_y=.5, voxel_size_z=.5*scale))
        original = folder / 'python.csv'; native = folder / 'native.csv'
        export(source, manifest, schema, original, dataset='PosFixture', studio_source=args.studio)
        request = dict(operation='export_csv', source=str(source), manifest=str(manifest), schema=str(schema), target=str(native), dataset='PosFixture')
        receipt = invoke(request)
        old_fields, old_rows = read(original); new_fields, new_rows = read(native)
        assert old_fields == new_fields and len(old_rows) == len(new_rows)
        assert {(row["datasetName"], row["datasetTiffFolder"]) for row in new_rows} == {("PosFixture", str(folder.resolve()))}
        numeric = {'x', 'y', 'z', 'displayZ', 'aRadius', 'bRadius', 'cRadius', 'displayCRadius', 'theta_x', 'theta_y', 'theta_z', 'voxel_size_x', 'voxel_size_y', 'voxel_size_z'}
        json_fields = {'annotationGeometrySchema', 'cellLabels', 'autoLineageEvidence'}
        max_numeric = 0.
        for a, b in zip(old_rows, new_rows):
            for key in old_fields:
                if key in numeric:
                    max_numeric = max(max_numeric, abs(float(a[key])-float(b[key])))
                    np.testing.assert_allclose(float(a[key]), float(b[key]), rtol=1e-12, atol=1e-12)
                elif key in json_fields:
                    assert json.loads(a[key]) == json.loads(b[key]), (case, key)
                else:
                    assert a[key] == b[key], (case, key, a[key], b[key])
        # Direct installed-reader verification of the native output at both
        # original and changed display Z calibration; no native self-validation.
        expected = {(f['frame'], c['cell_id']): c for f in frames for c in f['cells']}
        paths = [Path(f['image_path']) for f in manifest_data['frames']]
        imported_checks = []
        for display in sorted({scale, 4.}):
            loaded = load_selection([native], paths, display, (.5*scale, .5, .5), dataset_name='PosFixture')
            assert loaded.frames == tuple(f['frame'] for f in frames) and not loaded.gaps
            actual_edges = set(); seen = set(); tensor_error = 0.
            for f, cells in loaded.cells_by_frame.items():
                for c, saved in zip(cells, loaded.rows_by_frame[f]):
                    cid = c.source_node_id.removeprefix('posfixture_prediction_'); original_cell = expected[f, cid]
                    np.testing.assert_allclose([c.x,c.y,c.z], original_cell['center_xyz'], rtol=0, atol=1e-10)
                    d = np.diag([1., 1., display]); basis = np.linalg.solve(d, rotation_matrix_from_euler(c.theta_x,c.theta_y,c.theta_z) @ d)
                    tensor = basis @ np.diag(np.square([c.a,c.b,c.c])) @ basis.T
                    err = np.linalg.norm(tensor-original_cell['shape_matrix']) / np.linalg.norm(original_cell['shape_matrix']); tensor_error = max(tensor_error, float(err))
                    assert err < 1e-10 and not c.manual_lineage_linked
                    assert set(c.cell_labels) == set(original_cell['cellLabels'])
                    assert c.source_parent_id == ('posfixture_prediction_'+original_cell['parent_id'] if original_cell['parent_id'] else '')
                    color = saved.values['lineageColor']; rgb = tuple(int(color[i:i+2],16)/255 for i in (1,3,5)); assert annotation_color(c) == rgb
                    if (f-1,cid) in seen: actual_edges.add((f-1,cid,f,cid,'continuation'))
                    elif c.source_parent_id: actual_edges.add((f-1,c.source_parent_id.removeprefix('posfixture_prediction_'),f,cid,'division'))
                    seen.add((f,cid))
            assert seen == set(expected)
            assert actual_edges == {(e['from_frame'],e['from_cell_id'],e['to_frame'],e['to_cell_id'],e['kind']) for e in edges}
            imported_checks.append(dict(display=display, max_relative_tensor_error=tensor_error))
        assert receipt['csv_sha256'] == sha(native) and receipt['rows'] == len(expected)
        assert native.with_suffix('.review.json').exists()
        results.append(dict(name=case, passed=True, rows=len(expected), max_numeric_difference=max_numeric, installed_reader=imported_checks))
        # Minimal schema must still declare all generated geometry columns.
        if case == 'ordinary':
            minimal = folder/'minimal.csv'
            with minimal.open('w', newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=['file','name','x','y','z','voxel_size_x','voxel_size_y','voxel_size_z'])
                writer.writeheader();writer.writerow(dict(voxel_size_x=.5,voxel_size_y=.5,voxel_size_z=.5*scale))
            minimal_target=folder/'minimal_native.csv'
            invoke(dict(request,schema=str(minimal),target=str(minimal_target)))
            loaded=load_selection([minimal_target],paths,scale,(.5*scale,.5,.5),dataset_name='PosFixture')
            assert sum(map(len,loaded.cells_by_frame.values()))==len(expected)
            for f,cells in loaded.cells_by_frame.items():
                for c in cells:
                    original_cell=expected[f,c.source_node_id.removeprefix('posfixture_prediction_')]
                    d=np.diag([1.,1.,scale]);r=rotation_matrix_from_euler(c.theta_x,c.theta_y,c.theta_z)
                    tensor=np.linalg.inv(d)@r@np.diag(np.square([c.a,c.b,c.c*scale]))@r.T@np.linalg.inv(d)
                    np.testing.assert_allclose(tensor,original_cell['shape_matrix'],rtol=1e-10,atol=1e-10)
            results.append(dict(name='minimal_schema_installed_reader',passed=True))
            # Synthetic audit tests the export binder, not scientific accuracy.
            from hayes_tracking.scene_evidence import geometry_key
            from final_volume_review import digest, WORK_FIELDS
            evidence=folder/'volume_evidence.json'
            audit=dict(status='complete',reviews=[dict(status='completed_unresolved',boundary_correctness_verified=False,
                image_evidence=dict(status='needs_review',model_reports=[dict(status='scored',background=b,template=t)
                    for b in ('constant','affine','quadratic') for t in ('mask','smooth')]))])
            evidence.write_text(json.dumps(audit))
            audit_receipt=folder/'volume_receipt.json'
            observation=dict(frame=first,cell_id=frames[0]['cells'][0]['cell_id'],
                body_geometry_sha256=digest(geometry_key([frames[0]['cells'][0]])),audit_path=str(evidence),
                audit_sha256=sha(evidence),review_index=0,status='completed_unresolved')
            volume=dict(schema='final_volume_review_v1',status='complete',algorithm_execution_complete=True,
                gt_access=False,source_sha256=sha(source),manifest_sha256=sha(manifest),
                observations=[observation],flagged_bodies=1,unresolved_bodies=1,
                all_requested_comparisons_scored=True,evidence_warnings=[],**dict.fromkeys(WORK_FIELDS,0))
            volume['attempted_model_results']=volume['completed_model_results']=6
            audit_receipt.write_text(json.dumps(volume))
            binding=dict(path=str(audit_receipt),sha256=sha(audit_receipt))
            audited=invoke(dict(request,target=str(folder/'with_volume.csv'),volume_audit=binding))
            assert audited['final_volume_audit']['unresolved_bodies']==1
            results.append(dict(name='volume_evidence_linked',passed=True))
            audit['reviews'][0]['image_evidence']['model_reports'].pop()
            evidence.write_text(json.dumps(audit));volume['observations'][0]['audit_sha256']=sha(evidence)
            audit_receipt.write_text(json.dumps(volume));binding['sha256']=sha(audit_receipt)
            invoke(dict(request,target=str(folder/'incomplete_model.csv'),volume_audit=binding),False)
            assert not (folder/'incomplete_model.csv').exists()
            results.append(dict(name='incomplete_volume_models_blocked',passed=True))
        # The completed files must never be replaced on re-execution.
        before = native.read_bytes(); invoke(request, False); assert native.read_bytes() == before
        results.append(dict(name=case+'_no_overwrite', passed=True))
        altered = copy.deepcopy(lineage); altered['edges'].pop()
        source.write_text(json.dumps(altered)); (folder/'prediction_seal.json').write_text(json.dumps(dict(status='complete',lineage_sha256=sha(source))))
        request['target'] = str(folder/'broken.csv'); invoke(request, False); assert not Path(request['target']).exists()
        results.append(dict(name=case+'_missing_edge_rejected', passed=True))

    # Full write failure leaves neither a final output nor its owned backing.
    failed = args.output/'failed_new.txt'
    def limit_write():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE,(1,1))
    invoke(dict(operation='write_new', path=str(failed), bytes='complete text'), False, limit_write)
    assert not failed.exists() and not list(args.output.glob('.failed_new.txt.*.data*'))
    results.append(dict(name='exclusive_failed_write_not_published', passed=True))
    dangling = args.output/'dangling.csv'; dangling.symlink_to('missing-original-file')
    invoke(dict(operation='write_new', path=str(dangling), bytes='must not replace'), False)
    assert dangling.is_symlink() and os.readlink(dangling) == 'missing-original-file'
    results.append(dict(name='dangling_output_preserved', passed=True))
    receipt = dict(schema='native_studio_csv_parity_v1', passed=len(results), cases=results,
                   binary_sha256=sha(args.binary), test_sha256=sha(__file__),
                   scope='Prediction export with installed Studio import. Reviewed prefix joining and final volume links are separate checks.')
    (args.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(passed=len(results))))


if __name__ == '__main__': main()
