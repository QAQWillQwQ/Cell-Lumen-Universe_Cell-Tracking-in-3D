"""Original Python and native reviewed-prefix export with real Studio reader."""
import argparse,copy,csv,hashlib,json,os,subprocess,sys
from pathlib import Path
import numpy as np
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:r=csv.DictReader(f);return r.fieldnames,list(r)
def write(p,fields,rows):
    with p.open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(exist_ok=False)
    repo=Path('/Users/wangyiding/CellUniverse/C++');studio=Path('/Users/wangyiding/CellUniverse/Cell_Universe_Studio/Dist/Cell Universe Studio.app/Contents/Resources/app/src')
    sys.path[:0]=[str(repo/'scripts'),str(studio)];os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from export_reviewed_extension import export_reviewed_extension
    from celluniverse_napari_app.tracking.auto_lineage_io import load_selection
    fields,original=read(a.fixture/'python.csv')
    full=json.loads((a.fixture/'lineage.json').read_text());full['edges']=[]
    for f in full['frames'][1:]:
        for c in f['cells']:full['edges'].append(dict(from_frame=f['frame']-1,to_frame=f['frame'],from_cell_id=c['parent_id'] or c['cell_id'],to_cell_id=c['cell_id'],kind='division' if c['parent_id'] else 'continuation'))
    source_data=copy.deepcopy(full);source_data['frames']=source_data['frames'][1:];source_data['edges']=[e for e in source_data['edges'] if e['from_frame']>=2]
    manifest_data=json.loads((a.fixture/'manifest.json').read_text());manifest_data['frames']=manifest_data['frames'][1:]
    checks=[]
    for case in ['family_color','empty_family_color']:
        folder=a.output/case;folder.mkdir();boundary=folder/'boundary';boundary.mkdir()
        source=folder/'lineage.json';source.write_text(json.dumps(source_data));(folder/'prediction_seal.json').write_text(json.dumps(dict(status='complete',lineage_sha256=sha(source))))
        manifest=folder/'manifest.json';manifest.write_text(json.dumps(manifest_data))
        gt=folder/'reviewed.csv';rows=copy.deepcopy(original)
        for row in rows:
            row['manualLineageLinked']='1';row['notes']='Human reviewed,"keep all"\nexact row'
            row['lineageColor']='#224466' if case=='family_color' else ''
            row['cellAge']='9' if row['file'].endswith('002.tif') else '8'
        write(gt,fields,rows) # Contains later rows, which must never replace prediction.
        seed=dict(frame=2,cells=copy.deepcopy(source_data['frames'][0]['cells']),source_csv_sha256=sha(gt));(boundary/'seed.json').write_text(json.dumps(seed))
        by_name={r['nodeId']:r for r in rows if r['file'].endswith('002.tif')}
        mapping={c['cell_id']:dict(identity='posfixture_prediction_'+c['cell_id'],row=by_name['posfixture_prediction_'+c['cell_id']]) for c in seed['cells']}
        (boundary/'export_identity_mapping.json').write_text(json.dumps(mapping))
        old=folder/'python.csv';new=folder/'native.csv'
        export_reviewed_extension(source,manifest,boundary,gt,old,dataset='PosFixture',studio_source=studio)
        req=dict(operation='export_reviewed',source=str(source),manifest=str(manifest),boundary=str(boundary),gt=str(gt),target=str(new),dataset='PosFixture')
        request=folder/'request.json';request.write_text(json.dumps(req))
        proc=subprocess.run([str(a.binary),str(request)],capture_output=True,text=True);(folder/'stdout').write_text(proc.stdout);(folder/'stderr').write_text(proc.stderr)
        assert proc.returncode==0,proc.stderr
        of,orr=read(old);nf,nrr=read(new);assert of==nf and len(orr)==len(nrr)
        raw = Path(manifest_data['frames'][0]['image_path']).parent.resolve()
        assert {(r['datasetName'], r['datasetTiffFolder']) for r in nrr} == {('PosFixture', str(raw))}
        for index,(o,n) in enumerate(zip(orr,nrr)):
            if index<6:assert o==n # Whole prefix strings unchanged.
            else:
                for key in of:
                    if key in ['annotationGeometrySchema','autoLineageEvidence','cellLabels']:assert json.loads(o[key])==json.loads(n[key]),(case,key)
                    elif key in ['x','y','z','displayZ','aRadius','bRadius','cRadius','displayCRadius','theta_x','theta_y','theta_z']:
                        np.testing.assert_allclose(float(o[key]),float(n[key]),rtol=1e-12,atol=1e-12)
                    else:assert o[key]==n[key],(case,key,o[key],n[key])
        paths=[Path(manifest_data['frames'][0]['image_path']).parent/f'SPIMA_t{f:03d}.tif' for f in range(1,4)]
        loaded=load_selection([new],paths,2.5,(1.25,.5,.5),dataset_name='PosFixture')
        assert loaded.frames==(1,2,3) and not loaded.gaps
        assert all(not c.manual_lineage_linked for c in loaded.cells_by_frame[3])
        assert sha(gt)==seed['source_csv_sha256']
        checks.append(dict(case=case,rows=len(nrr),prefix=6,future=4,status='passed'))
        # Tampered reviewed boundary cannot reuse an existing prediction export.
        seed['cells'][0]['center_xyz'][0]+=.1;(boundary/'seed.json').write_text(json.dumps(seed))
        req['target']=str(folder/'moved.csv');request.write_text(json.dumps(req))
        proc=subprocess.run([str(a.binary),str(request)],capture_output=True,text=True)
        assert proc.returncode!=0 and not Path(req['target']).exists()
        checks.append(dict(case=case+'_moved_boundary_rejected',status='passed'))
        seed['cells'] = source_data['frames'][0]['cells']
        rows[0]['datasetName'] = 'Another dataset'
        write(gt, list(dict.fromkeys([*fields, 'datasetName'])), rows)
        seed['source_csv_sha256'] = sha(gt)
        (boundary/'seed.json').write_text(json.dumps(seed))
        req['target'] = str(folder/'conflict.csv')
        request.write_text(json.dumps(req))
        proc = subprocess.run([str(a.binary), str(request)], capture_output=True, text=True)
        assert proc.returncode and 'dataset name conflicts' in proc.stderr and not Path(req['target']).exists()
        checks.append(dict(case=case+'_conflicting_dataset_rejected',status='passed'))
    receipt=dict(status='passed',checks=checks,binary_sha256=sha(a.binary),test_sha256=sha(__file__),scope='Synthetic reviewed boundary with actual original Python exporter and installed Studio import; no GT accuracy claim.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(dict(passed=len(checks))))
if __name__=='__main__':main()

