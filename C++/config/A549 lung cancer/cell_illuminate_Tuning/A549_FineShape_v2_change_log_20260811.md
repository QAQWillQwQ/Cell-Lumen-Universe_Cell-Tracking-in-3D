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
