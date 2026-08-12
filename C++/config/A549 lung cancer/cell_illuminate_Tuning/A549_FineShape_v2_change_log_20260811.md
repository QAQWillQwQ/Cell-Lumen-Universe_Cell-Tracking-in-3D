# A549 FineShape V2 change log

Date: 2026-08-11

## Safety boundary

- The validated V1 YAML remains unchanged: `A549_cell_illuminate_FineShape_VisualBest_v1_20260723.yaml`.
- The validated V1 prototype remains unchanged: `tools/prototype_a549_fine_shape.py`.
- V2 is a separate script and is selected only when `fineTopologyV2Enabled: true` appears in an explicit dataset YAML.
- Triangle surface rendering is selected only when `fineTopologySurfaceEnabled: true` appears in an explicit dataset YAML.
- Neither V2 nor the Surface layer modifies Cell Lumen cell count, center, radii, tracking state, or synthetic ellipsoid output.

## Root cause audit

1. V1 creates a weak-support mask at the 92nd percentile of positive local contrast and labels complete connected components.
2. A component is accepted as a whole when it touches the automatic body and satisfies the V1 high-evidence and far-shape rules.
3. Six-neighbour connectivity treats one Z step and one XY step as equal topological moves. In the A549 acquisition, one Z step is approximately 1.0 micrometre while one XY step is approximately 0.125698 micrometre.
4. A one-voxel weak bridge can therefore attach a large axial blur/noise region to a valid lateral protrusion and cause the complete combined component to be accepted.
5. V1 also paired BFS-ordered component coordinates with C-ordered Boolean-indexed body distances before its far-coordinate PCA. This made the V1 component linearity score unreliable. The frozen V1 file is retained for reproducibility; V2 avoids this indexing pattern entirely.

Frame t000 evidence before V2:

- Automatic body: 58,986 voxels, Z layers 9 through 19.
- V1 protrusions: 31,769 voxels, Z layers 0 through 27.
- Largest accepted V1 component: 30,409 voxels, or 95.72 percent of all added protrusion voxels.
- V1 protrusion voxels outside the automatic-body Z range: 10,024.

## V2 algorithm changes

File: `tools/prototype_a549_fine_shape_v2.py`

1. The existing automatic body is reconstructed with the established Cell Lumen model Z scale. No manual radius or initial CSV is read.
2. Per-slice local contrast continues to use signal sigma 1, background sigma 12, high percentile 97, and low percentile 92 so the first V2 comparison changes topology logic rather than the image response.
3. Local XY support is counted in a configurable neighbourhood. A candidate must have lateral support or strong high-threshold evidence.
4. Growth begins only from strong evidence attached to the automatic body.
5. Growth proceeds voxel by voxel instead of accepting an entire weak connected component.
6. Weak evidence consumes a physical path budget. A strong voxel resets this budget. With A549 spacing, a Z step costs 1.0 micrometre and an XY step costs approximately 0.125698 micrometre.
7. A cross-Z edge is allowed only when neighbouring slices satisfy configurable overlap, high-evidence, local correlation, axial-profile, centroid-shift, and area-ratio checks.
8. No fixed cell radius or fixed Z crop is used. The axial profile is measured from the current automatic body footprint in the current TIFF frame.
9. Audit outputs now include branch labels, weak-path cost, growth predecessor, rejection reason, branch metrics, axial profile, and summary CSV files.

## Explicit triangle surface

Studio file: `Cell_Genesis_Studio/src/celluniverse_napari_app/initial_state_tool.py`

- The reviewed occupancy mask remains available as an independent Labels layer.
- When the Surface switch is enabled, Marching Cubes extracts the 0.5 isosurface and creates explicit vertices and triangular faces.
- `fineTopologySurfaceStepSize: 1` evaluates every source occupancy cube. It is the highest mesh sampling supported by the measured mask and does not invent missing Z information.
- Physical `(Z, Y, X)` spacing is applied to mesh vertices exactly once.
- The Surface uses the existing FineShape opacity slider, visibility button, observation mode, and cleanup path.
- An explicit wireframe option exposes the actual triangle edges for visual audit while smooth shading remains active.
- A one-voxel background pad closes the extracted surface at volume boundaries and is subtracted from the physical vertices afterward.
- An optional mesh-only component threshold removes 7 to 21 voxel display islands without changing the saved union mask.
- If mesh extraction fails, Studio keeps the source Labels layer visible and records the failure in the live log.

Build and dependency files:

- `Cell_Genesis_Studio/scripts/build_macos_app.sh` bundles both the frozen V1 and separate V2 prototype scripts.
- `Cell_Genesis_Studio/pyproject.toml` declares `scikit-image` because the Studio process uses its Marching Cubes implementation.

## Standalone V2 YAML

`A549_cell_illuminate_FineShape_AnisotropicMesh_v2_20260811.yaml`

- Contains the complete Cell Lumen configuration with no `base_config` key and no inheritance.
- Enables V2 and Surface only in this A549-specific file.
- Uses live viewer voxel spacing for physical growth.
- Uses a 1.0 micrometre maximum weak-evidence distance.
- Uses a 0.40 minimum adjacent-slice local correlation and a 0.35 adaptive axial-profile fraction.
- Keeps Marching Cubes at step size one, exposes white triangle edges, removes mesh-only islands smaller than 24 voxels, and hides the duplicate Labels rendering after a Surface is created.

## Validation recorded so far

Frame 02/t000, V2 profile 0.35:

- Body: 58,986 voxels.
- Protrusions: 22,505 voxels.
- Protrusion Z range: 8 through 19.
- Protrusion voxels outside the automatic-body Z range: 1,751.
- Outside-range reduction relative to V1: approximately 82.5 percent.
- Retained V1 XY protrusion projection: approximately 87.4 percent.

Sequence 01/t000 guardrail:

- Automatic-body versus Gold Dice: 0.8531.
- V2 union versus Gold Dice: 0.9016.
- V2 protrusions remain within Z 14 through 24; Gold spans Z 13 through 25.

Full sequence 02, 30 frames:

- Every frame completed with one preserved Cell Lumen body.
- Protrusion Z span remained between 11 and 13 slices and no union mask touched the top or bottom TIFF layer.
- Median protrusion voxels outside the automatic-body Z range: 0.
- Across the 15 SEG frames, mean body Dice was 0.872926 and mean V2 union Dice was 0.891642.
- V2 improved the SEG Dice in 14 of 15 annotated frames.
- Frame t000 produced 42,005 explicit mesh vertices and 84,522 non-degenerate triangle faces.

Frozen V1 regression after the V2 implementation:

- Recomputed V1 union mask SHA256: `36e41c4bbf09c2853e2a2ed81947a1e3f9548b37cfe7556287577742607d82db`.
- This exactly matches the frozen VisualBest V1 union mask byte for byte.

## Studio and build verification

- Nine targeted Studio tests passed for V1 defaults, V2 parsing, bundled-script selection, physical mesh vertices, wireframe, opacity, visibility, mesh-only island filtering, and cleanup.
- Representative t013, t014, t025, and t029 XY/XZ/YZ reviews showed no full-stack axial shell.
- The macOS application built successfully and its ad-hoc signature passed deep verification.
- The packaged C++ backend matched the reference backend exactly on 21 C. elegans rows and eight CSV columns with zero tolerance.
- Both V1 and V2 prototype scripts are bundled, byte-compared, and listed in the application SHA256 manifest.
- Napari manifest discovery now succeeds under the matching `cell-genesis-studio` package name.
- A real GUI launch cannot be automated inside the restricted Codex process because macOS pasteboard and display services are denied there. The signed bundle is ready for a normal user-session launch and manual A549 review.

The V2 result remains marked as a human-review candidate because the dataset has no complete ground truth for every weak protrusion.

## Center-only V4 failure audit

V4 was kept as a separate experiment and was not allowed to replace V1, V2,
or V3. Human review of frames 3 and 6 showed that removing the automatic body
bound made both axial caps and exterior noise substantially worse.

- Frame 3 V4 evidence body contained 71,170 voxels, while the strict protrusion
  stage added only 7 voxels. The first and last retained body slices still held
  3,517 and 2,979 pixels before the next slice changed directly to zero.
- Frame 6 V4 evidence body contained 69,366 voxels, while the strict protrusion
  stage added zero voxels. Its terminal slices still held 3,695 and 3,620 pixels
  before the next slice changed directly to zero.
- The low-threshold slice method used a five-by-five closing operation, filled
  the complete outer contour, accepted only 12 percent propagated overlap, and
  allowed a 0.15 through 4.0 adjacent-slice area ratio. A thin noise bridge could
  therefore make a large dark region part of the filled body.
- The axial score was `sum(contrast) / sqrt(area)`, which is also
  `mean(contrast) * sqrt(area)`. It rewarded a sufficiently large contour even
  when its actual supported-pixel density was low.
- Four-times linear Z interpolation only sampled the incorrect binary cutoff
  more densely. It could not infer a curved cap after a large terminal slice
  was changed directly to zero.

V4 remains available only to reproduce this experiment. It is not a best
result and must not be selected as the default A549 method.

## Shrinkable ellipsoid V5

Files:

- `tools/prototype_a549_fine_shape_soft_bound_v5.py`
- `A549_cell_illuminate_FineShape_ShrinkableEllipsoid_v5_20260811.yaml`

V5 implements the corrected relationship requested after the V4 visual audit:

1. The V4 TIFF contour is retained as an auditable irregular evidence proposal.
2. The per-frame automatic Cell Lumen ellipsoid is reconstructed from the TIFF
   detection CSV, never from the manual initial CSV or a fixed A549 radius.
3. The main body is `evidence body INTERSECT automatic ellipsoid upper bound`.
   It can therefore retreat into real inward concavities, while main-body noise
   cannot grow beyond the automatic bound.
4. Physical V2 geodesic protrusion growth is restarted from the clipped body.
   Only this independently validated protrusion field may extend beyond the
   upper bound.
5. Separate evidence, upper-bound, clipped-body, protrusion, and union TIFFs are
   written so future reviews can inspect every decision.

Frame 3 first V5 run:

- Irregular evidence proposal: 71,170 voxels.
- Automatic ellipsoid upper bound: 60,128 voxels.
- Clipped irregular body: 49,930 voxels, with zero body voxels outside the
  upper bound.
- V2 validated protrusions: 14,803 voxels.
- Final union: 64,733 voxels.

The new switches are false by default in code. Only the standalone V5 YAML sets
`fineTopologyShrinkableEllipsoidEnabled: true` and uses a relative automatic
upper-bound scale of 1.0. V1 through V4 files remain unchanged.
