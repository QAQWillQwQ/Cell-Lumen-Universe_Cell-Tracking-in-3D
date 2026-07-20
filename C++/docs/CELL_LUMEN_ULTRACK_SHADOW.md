# Cell Lumen to Ultrack Shadow Path

## Purpose

This path preserves the established Cell Lumen and Cell Universe behavior while
adding an opt-in research interface for multi-hypothesis segmentation and
Ultrack-style temporal optimization.

The existing commands are unchanged. The new artifacts are created only by:

```bash
celluniverse --cell-lumen-shadow \
  INPUT_FRAME.tif \
  OUTPUT_DIR \
  CONFIG.yaml \
  INITIAL_PRIOR.csv
```

`INITIAL_PRIOR.csv` is optional. It is accepted so the same runtime config can
be compared with the legacy path, but it is not used as ground truth.

## What Is Implemented

1. The seeded watershed keeps its legacy center/statistics result unchanged.
2. Qualified watershed voxels are additionally exported as 6-connected 3D
   masks. Disconnected fragments remain available for recall audits.
3. Exactly one largest connected component is marked as the primary component
   of each original watershed seed. This is a topology-derived status, not a
   frame-specific threshold.
4. The foreground union is represented by both split components and connected
   merged roots. Their conflict groups preserve the M versus A+B ambiguity.
5. A continuous contour image uses 1.0 for outer boundaries and approximately
   0.5 for optional internal split boundaries.
6. Same-frame daughter-pair features are exported without making a decision.
7. The Python adapter validates every representation and can build exhaustive
   cross-frame `(parent, daughter_a, daughter_b)` feature rows.

## Artifact Schema

Each frame is written to `OUTPUT_DIR/cell_lumen_shadow/tNNN/`.

| File | Meaning |
| --- | --- |
| `split_labels.tif` | Dense labels for every connected split component |
| `merged_labels.tif` | Dense labels for connected foreground roots |
| `foreground.tif` | Binary foreground union, encoded as 0/255 |
| `contours.tif` | UCM-like contour confidence, encoded from 0 to 65535 |
| `candidates.csv` | Centers, shape statistics, source seed, primary status |
| `conflicts.csv` | M versus split-component conflict membership |
| `candidate_rle.csv` | Lossless RLE masks independent of TIFF readers |
| `same_frame_pair_features.csv` | Raw A+B evidence relative to a merged foreground root |
| `metadata.csv` | Shape, scaling, thresholds, counts, and schema version |

The contour TIFF is converted to `[0, 1]` only in the Python adapter. Outer
boundaries have confidence 1.0. Internal boundaries between split candidates
have confidence close to 0.5, allowing Ultrack's hierarchy to retain merged and
split alternatives.

## Independent Validation

```bash
python C++/scripts/cell_lumen_ultrack_shadow.py validate \
  OUTPUT_DIR/cell_lumen_shadow/t000 \
  OUTPUT_DIR/cell_lumen_shadow/t001
```

The validator checks:

- all four TIFF stacks have identical ZYX shapes;
- split and merged labels have the same foreground union;
- every mask is 6-connected, matching Ultrack's default component topology;
- TIFF voxel counts equal `candidates.csv` and `candidate_rle.csv`;
- each source seed has one and only one largest primary component;
- primary, pair, and foreground counts equal `metadata.csv`.

## Ultrack Inputs

```bash
python C++/scripts/cell_lumen_ultrack_shadow.py prepare \
  OUTPUT_DIR/cell_lumen_shadow/t000 \
  OUTPUT_DIR/cell_lumen_shadow/t001 \
  --output OUTPUT_DIR/ultrack_inputs_t000_t001.npz
```

The NPZ contains:

- `foreground`: boolean `(T, Z, Y, X)`;
- `contours`: float32 `(T, Z, Y, X)` in `[0, 1]`;
- `frame_indices`;
- `z_scale`.

## Pair-Specific Division Features

For Biohub artifacts whose transient TIFF has already been deleted, run this
command with a Python environment that supports Zarr v3 (locally,
`/opt/anaconda3/envs/ultrack-celluniverse/bin/python`). The adapter reads the
recorded `source_zarr` and `source_timepoint`; it fails explicitly if Zarr is
unavailable instead of silently omitting raw bridge-intensity evidence.

```bash
python C++/scripts/cell_lumen_ultrack_shadow.py temporal-features \
  OUTPUT_DIR/cell_lumen_shadow/t000 \
  OUTPUT_DIR/cell_lumen_shadow/t001 \
  OUTPUT_DIR/cell_lumen_shadow/t002 \
  --output OUTPUT_DIR/temporal_division_features.csv
```

The same-frame table deliberately calls its enclosing object a `merged_root`,
not a parent: one connected root can contain several touching cells and must
not be interpreted as a biological mother cell.

This command creates every `(p, a, b)` row between a primary Cell Lumen parent
and each next-frame primary daughter pair, without a distance gate, learned
score, ILP selection, or ground-truth lookup. Merged foreground roots remain
available to Ultrack's hierarchy but are not mislabeled as parent cells here.
The table includes parent-to-
midpoint motion, two parent-child distances, motion imbalance, volume and
intensity conservation, parent elongation, bridge valley evidence, and distinct
future continuation distances when frame `t+2` is available.

This table is the input for the planned calibrated pair potential. It is not
yet a division classifier and does not change Cell Universe output.

## Opt-In Ultrack MIP Hook

The local Ultrack fork now accepts a calibrated pandas DataFrame through
`solve(..., division_pair_potentials=table)` or through `track`'s
`solve_kwargs`. Required columns are:

```text
source_id,target_id_a,target_id_b,weight
```

For every row `(p, a, b, w)`, the MIP creates `q_pab` with:

```text
q_pab <= x_pa
q_pab <= x_pb
q_pab >= x_pa + x_pb - 1
q_pab <= division_p
```

and adds `w * q_pab` to the objective. Ultrack validates that `a` and `b` are
different nodes in frame `t+1` and that both temporal edges exist. If no table
is passed, no pair variables or constraints are created and upstream Ultrack
behavior is unchanged.

The raw feature table intentionally has no `weight` column. A calibrated model
and a high-IoU mapping from Cell Lumen masks to Ultrack hierarchy node IDs must
be completed before this hook is enabled in a real run.

## Running Ultrack

When a dedicated environment contains Ultrack and its declared solver
dependencies:

```bash
python C++/scripts/cell_lumen_ultrack_shadow.py run-ultrack \
  OUTPUT_DIR/cell_lumen_shadow/t000 \
  OUTPUT_DIR/cell_lumen_shadow/t001 \
  --ultrack-repo /Users/wangyiding/CellUniverse/Ultrack \
  --working-dir OUTPUT_DIR/ultrack_work
```

After calibration and hierarchy-node mapping, add:

```bash
  --division-pair-node-scores OUTPUT_DIR/calibrated_ultrack_node_pairs.csv
```

The adapter passes that table through `solve_kwargs`; without this option the
new pair term is disabled.

The adapter never installs packages. Import or solver failures are reported as
environment failures and cannot be confused with artifact validation failures.

## Not Yet Implemented

- learned calibration of node, link, and pair-specific division probabilities;
- mapping calibrated Cell Lumen candidates onto Ultrack hierarchy node IDs;
- runtime validation of the opt-in `q_(p,a,b)` Ultrack MIP extension in a full
  environment (the code and unit test are present, but local dependencies are missing);
- production 8-16 frame rolling windows with 3-5 frame overlap;
- embryo-level cross-validation and candidate-oracle recall measurement;
- promotion of the shadow result into the default Cell Universe output.

Those stages must remain opt-in until they beat the frozen legacy baseline on
complete events and on embryo-disjoint validation data.
