"""Join unchanged reviewed rows with a verified, colored future prediction."""
from pathlib import Path
import csv,json,re,sys,os,colorsys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent/'source_snapshot/C++/scripts'))
from hayes_temporal_runtime import read_json,write_json,sha
from export_hayes_studio_review import export
INSTALLED_SOURCE=Path('/Users/wangyiding/CellUniverse/Cell_Universe_Studio/Dist/Cell Universe Studio.app/Contents/Resources/app/src')

def frame_of(row):
    match=re.search(r'(?:t|frame)(\d+)',Path(row['file']).name,re.I)
    if not match:raise ValueError('Unrecognized TIFF frame: '+row['file'])
    return int(match.group(1))

def make(position,root):
    root=Path(root);plan=next(p for p in read_json(root/'plan.json') if p['position']==position)
    place=root/f'Pos{position}';seed=read_json(place/'boundary/seed.json')
    identities=read_json(place/'boundary/export_identity_mapping.json');anchor=seed['frame']
    source=place/'anchored_final/lineage.json';manifest=place/'baseline/manifest.json'
    end=int(plan['end'])
    target=root/'Review_CSV'/f'Pos{position}_f1_{end}_GTthrough{anchor}_ContactHistory_NeedsReview_20261115.csv'
    tmp=place/'export_validation/prediction.csv';gt=Path(plan['gt'])
    if seed['source_csv_sha256']!=sha(gt):raise ValueError('GT changed since initialization')
    if not tmp.exists():export(source,manifest,gt,tmp,dataset=f'Pos{position}',studio_source=INSTALLED_SOURCE)
    elif read_json(tmp.with_suffix('.review.json'))['source_sha256']!=sha(source):raise ValueError('Old export mismatch')
    with gt.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f);fields=list(r.fieldnames);prefix=[row for row in r if frame_of(row)<=anchor]
    with tmp.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f);fields+= [k for k in r.fieldnames if k not in fields];pred=list(r)
    pre=f'pos{position}_prediction_';name_map={pre+cid:entry['row'].get('nodeId') or entry['identity'] for cid,entry in identities.items()}
    original={name_map[pre+cid]:entry['row'] for cid,entry in identities.items()}
    occupied={r.get('nodeId') or r['name'] for r in prefix}
    for row in pred:
        cid=row['nodeId']
        if cid not in name_map:
            new=f'pos{position}_extension_20261115_'+cid.removeprefix(pre)
            base_name=new
            suffix=1
            while new in occupied:
                new=f'{base_name}_future_{suffix}'
                suffix+=1
            occupied.add(new)
            name_map[cid]=new
    seedroot={pre+cid:entry['row'] for cid,entry in identities.items()}
    future=[]
    for row in pred:
        f=frame_of(row)
        if f<=anchor:continue
        oldid,oldparent,oldroot=row['nodeId'],row['parentId'],row['lineageRoot']
        row['nodeId']=row['name']=name_map[oldid]
        row['parentId']=name_map.get(oldparent,'')
        ancestor=seedroot.get(oldroot)
        if ancestor:
            row['lineageRoot']=ancestor.get('lineageRoot') or ancestor.get('nodeId') or ancestor['name']
            row['lineageColor']=ancestor['lineageColor']
        else:row['lineageRoot']=name_map[oldroot]
        if row['nodeId'] in original:
            old=original[row['nodeId']]
            row['parentId']=old.get('parentId','')
            row['cellAge']=str(int(float(old.get('cellAge') or 1))+f-anchor)
            # Only a directly inherited identity carries the user's category label.
            # Other descendants retain algorithm labels; a parent label is not copied to daughters.
            if old.get('cellLabels'):row['cellLabels']=old['cellLabels']
        row['lineageColorMode']='family'
        row['notes']=f'Prediction after reviewed frame {anchor}; not human GT.'
        ev=json.loads(row['autoLineageEvidence']);ev.update(reviewed_boundary=anchor,csv_identity=row['nodeId'])
        row['autoLineageEvidence']=json.dumps(ev,separators=(',',':'))
        future.append(row)
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():raise FileExistsError(target)
    with target.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(prefix+future)
    with target.open(encoding='utf-8-sig',newline='') as f:actual=list(csv.DictReader(f))
    if [{k:r.get(k,'') for k in prefix[0]} for r in actual[:len(prefix)]]!=prefix:
        raise AssertionError('Original reviewed row values changed')
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen');sys.path.insert(0,str(INSTALLED_SOURCE))
    from celluniverse_napari_app.tracking.auto_lineage_io import load_selection
    from celluniverse_napari_app.annotations.annotation_metadata import annotation_color
    from evaluate_hayes_demo import read_gt
    raw=Path(plan['input_dir']);volumes=[raw/f'SPIMA_t{f:03d}.tif' for f in range(1,end+1)]
    voxel=[float(prefix[0]['voxel_size_'+a]) for a in 'xyz'];scale=voxel[2]/voxel[0]
    loaded=load_selection([target],volumes,scale,tuple(voxel[::-1]),dataset_name=f'Pos{position}')
    if loaded.frames!=tuple(range(1,end+1)) or loaded.gaps:raise AssertionError('CSV frame range changed')
    final=read_json(source);nodes={};edges=set();max_center=0.
    for f,cells in loaded.cells_by_frame.items():
        for c in cells:
            key=f,c.source_node_id
            if key in nodes:raise AssertionError('Repeated imported identity in frame')
            nodes[key]=c
            if f<=anchor:continue
            if (f-1,c.source_node_id) in nodes:edges.add((f-1,c.source_node_id,f,c.source_node_id,'continuation'))
            elif c.source_parent_id:
                if (f-1,c.source_parent_id) not in nodes:raise AssertionError('Daughter has no parent in previous frame')
                edges.add((f-1,c.source_parent_id,f,c.source_node_id,'division'))
            if c.manual_lineage_linked:raise AssertionError('Future is falsely marked confirmed')
    expected={(e['from_frame'],name_map[pre+e['from_cell_id']],e['to_frame'],name_map[pre+e['to_cell_id']],e['kind']) for e in final['edges']}
    if edges!=expected:raise AssertionError('Export changed predicted connections across boundary')
    for row in future:
        c=nodes[frame_of(row),row['nodeId']]
        color=tuple(int(row['lineageColor'][i:i+2],16)/255 for i in (1,3,5))
        if annotation_color(c)!=color:raise AssertionError('Imported family color changed')
    predicted={(f['frame'],name_map[pre+c['cell_id']]):c for f in final['frames'] for c in f['cells']}
    reread,_=read_gt(target,list(range(anchor+1,end+1)))
    terr=cerr=0.
    for key,value in reread.items():
        c=predicted[key];cerr=max(cerr,float(np.max(np.abs(np.subtract(value['center'],c['center_xyz'])))))
        terr=max(terr,float(np.linalg.norm(np.subtract(value['tensor'],c['shape_matrix']))/np.linalg.norm(c['shape_matrix'])))
    if len(reread)!=len(future) or cerr>1e-9 or terr>1e-9:raise AssertionError('Geometry changed on round trip')
    receipt=dict(csv=str(target),csv_sha256=sha(target),gt=str(gt),gt_sha256=sha(gt),source=str(source),
        source_sha256=sha(source),reviewed_prefix_end=anchor,prefix_rows_preserved=len(prefix),future_rows=len(future),
        future_edges_preserved=len(edges),manual_initialization=True,future_gt_reads=0,
        future_status='needs_review',family_colors_verified=True,maximum_center_error=cerr,maximum_relative_shape_error=terr,
        original_gt_not_modified=True,replay_generated=False)
    write_json(target.with_suffix('.review.json'),receipt);print(json.dumps(receipt,ensure_ascii=False),flush=True)
    return receipt
if __name__=='__main__':make(int(sys.argv[1]),Path(__file__).resolve().parent)
