"""Extract a small, phase-preserving real TIFF module comparison, without GT."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import tifffile
import yaml


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


source = Path(sys.argv[1])
target = Path(sys.argv[2])
target.mkdir(parents=True, exist_ok=True)
before_path = source / 'Pos3_f47_before.json'
after_path = source / 'Pos3_f47_after.json'
replay_path = source / 'Pos3_f47_replay.json'
before = json.loads(before_path.read_text())
after = json.loads(after_path.read_text())
replay = json.loads(replay_path.read_text())
old = {c['cell_id']: c for frame in before['frames'] if frame['frame'] == 47 for c in frame['cells']}
new = {c['cell_id']: c for frame in after['frames'] if frame['frame'] == 47 for c in frame['cells']}
plans = {'selected': [old['cell_00056']],
         'independent': [new['cell_00056'], new['cell_00057']]}
neighbors = [c for name, c in old.items() if name not in ('cell_00056', 'cell_00057')]
image_source = replay['verified_images']['47']
image_path = Path(image_source['path'])
if sha(image_path) != image_source['sha256']:
    raise RuntimeError('Original TIFF hash differs from recorded inference')
spacing = before['coordinate_system']['spacing_xyz']
if spacing != [1., 1., 4.]:
    raise RuntimeError('Review crop phase alignment for changed spacing')
extent = 1.5
bodies = [c for cells in plans.values() for c in cells]
lower = np.min([np.asarray(c['center_xyz']) - extent * np.sqrt(np.diag(c['shape_matrix'])) for c in bodies], axis=0)
upper = np.max([np.asarray(c['center_xyz']) + extent * np.sqrt(np.diag(c['shape_matrix'])) for c in bodies], axis=0)
with tifffile.TiffFile(image_path) as tif:
    full_shape = tif.series[0].shape
    # Block coordinates are floor([x/8,y/8,z/2]); shifting two blocks in
    # each axis preserves both block boundaries and validation-fold parity.
    period = np.array([16, 16, 4])
    origin = np.maximum(np.floor(lower / period).astype(int) * period, 0)
    hi = np.minimum(np.ceil(upper).astype(int) + 1, full_shape[::-1])
    pages = tif.asarray(key=range(int(origin[2]), int(hi[2])))
    image = np.ascontiguousarray(pages[:, origin[1]:hi[1], origin[0]:hi[0]], dtype='<f8')
request_plans = deepcopy(plans)
request_neighbors = deepcopy(neighbors)
for c in [v for cells in request_plans.values() for v in cells] + request_neighbors:
    c['center_xyz'] = (np.asarray(c['center_xyz']) - origin).tolist()
raw = target / 'pos3_f47_real_roi.f64'
image.tofile(raw)
request = dict(operation='compare', image=dict(shape_zyx=list(image.shape), raw_f64=str(raw)),
               plans=request_plans, neighbors=request_neighbors, spacing=spacing,
               options=dict(extent=extent, selected_name='selected'))
request_path = target / 'pos3_f47_large_vs_two.yaml'
request_path.write_text(yaml.safe_dump(request, sort_keys=False))
receipt = dict(schema='recorded_scene_real_fixture_v1', frame=47, gt_read=False,
               source_files=[dict(path=str(p), sha256=sha(p)) for p in (before_path, after_path, replay_path)],
               raw_tiff=dict(path=str(image_path), sha256=sha(image_path), shape_zyx=list(full_shape)),
               original_plans=plans, original_neighbors=neighbors,
               crop_origin_xyz=origin.tolist(), crop_hi_xyz=hi.tolist(), crop_shape_zyx=list(image.shape),
               all_original_common_roi_voxels_preserved=True, physical_blocks_and_fold_phase_preserved=True,
               source_scope='Two recorded candidate scenes from f47 before/after repair, a two-plan subset of the original multi-plan competition. This is not a replay of the entire old tracking decision.',
               selection_rule='Explicit recorded cell_00056 merged body versus recorded independent cell_00056 and cell_00057 continuations. No GT geometry or labels loaded.',
               request=dict(path=str(request_path), sha256=sha(request_path)),
               raw_roi=dict(path=str(raw), sha256=sha(raw), bytes=raw.stat().st_size))
(target / 'receipt.json').write_text(json.dumps(receipt, indent=2))
print(json.dumps({k: receipt[k] for k in ('crop_origin_xyz', 'crop_hi_xyz', 'crop_shape_zyx', 'request', 'raw_roi')}, indent=2))
