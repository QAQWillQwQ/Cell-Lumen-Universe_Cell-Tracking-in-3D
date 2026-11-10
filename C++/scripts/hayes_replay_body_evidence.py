"""Attach recorded body scores to replay, with exact input identity provenance."""
from pathlib import Path
from hayes_temporal_runtime import read_json, sha, canonical, digest_bytes

def load_body_evidence(location):
    location=Path(location)
    root=location/'evidence'
    seal=read_json(root/'prediction_seal.json')
    if not seal.get('stage_hashes'):
        return {}, []
    ownership=read_json(location/'ownership/lineage.json')
    if sha(location/'ownership/lineage.json')!=seal['stamp']['tracked_lineage_sha256']:
        raise ValueError('Body evidence input changed')
    before={(r['frame'],c['cell_id']):c for r in ownership['frames'] for c in r['cells']}
    rows={}
    for name,expected in seal['stage_hashes'].items():
        if not name.startswith('body/'):
            continue
        path=root/'stages'/name
        if sha(path)!=expected:
            raise ValueError('Recorded body score changed: '+str(path))
        data=read_json(path)
        if digest_bytes(canonical(data['result']))!=data['result_sha256']:
            raise ValueError('Recorded body score content changed')
        for row in data['result']:
            key=row['frame'],row['cell_id']
            if key not in before:
                raise ValueError('Body score has no matching input shape')
            rows[key]=dict(score=row,source_file=str(path),source_sha256=expected,
                input_cell=before[key],
                interpretation='Comparison of the same raw image region with and without this body. Positive conditional log evidence favors keeping image support for this body; it does not prove a normal biological cell. Nonpositive support alone is insufficient for removal: only eligible track endpoints can be trimmed.')
    final=read_json(root/'lineage.json')
    if sha(root/'lineage.json')!=seal['lineage_sha256']:
        raise ValueError('Scored output changed')
    mapped={}
    for frame in final['frames']:
        for cell in frame['cells']:
            source=cell.get('presence_source_id',cell['cell_id'])
            key=frame['frame'],source
            if key not in rows:
                raise ValueError('Final body cannot be traced to its recorded score')
            original=before[key]
            if any(original[k]!=cell[k] for k in ('center_xyz','shape_matrix')):
                raise ValueError('Body score is attached to different geometry')
            mapped[frame['frame'],cell['cell_id']]=rows[key]
    removed=[]
    for frame,cid in seal.get('removed_observations',[]):
        removed.append(dict(frame=frame,cell_id=cid,**rows[frame,cid]))
    return mapped,removed
