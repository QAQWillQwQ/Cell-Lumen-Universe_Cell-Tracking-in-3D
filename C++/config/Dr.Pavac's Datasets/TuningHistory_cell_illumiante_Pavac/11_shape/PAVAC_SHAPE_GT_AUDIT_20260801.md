# Pavac shape GT audit, 2026-08-01

This audit does **not** assume every radius in a Human CSV is correct. Centers are matched spatially with Z weighted by the microscope voxel ratio. Cell Lumen `minorRadius` is compared with Human `cRadius`; `displayCRadius` is only a Napari display value.

## Conservative target selection

Primary demonstrated manual-shape targets: **22** cells.
Secondary manual-edit targets: **10** cells.
Rows excluded because a Cell Lumen variant already reproduces their radii: **17**.

Primary targets require the same image object within 3 scaled pixels, no tested Cell Lumen variant close to the GT radii, and a clearly oversized legacy PCA ellipsoid on at least two axes. This is deliberately stricter than simply selecting every M row.

### pos0_f086: 16 primary targets

SPIMA_t086_cell_008, SPIMA_t086_cell_009, SPIMA_t086_cell_010, SPIMA_t086_cell_015, SPIMA_t086_cell_016, SPIMA_t086_cell_019, SPIMA_t086_cell_022, SPIMA_t086_cell_028, SPIMA_t086_cell_030, SPIMA_t086_cell_031, SPIMA_t086_cell_040, SPIMA_t086_cell_041, SPIMA_t086_cell_044, SPIMA_t086_cell_051, SPIMA_t086_cell_056, SPIMA_t086_cell_063

### pos0_f107: 6 primary targets

SPIMA_t107_cell_045, SPIMA_t107_cell_049, SPIMA_t107_cell_056, SPIMA_t107_cell_073, SPIMA_t107_cell_092, M001

### pos1_f002: 1 secondary targets

M011

### pos1_f149: 9 secondary targets

M018, M021, M025, M038, M057, M064, M082, M094, M110

## Current v009 and v028 whole-GT shape measurements

These whole-frame numbers are diagnostic only because many Human radii were never manually refined.

| Frame | Shape matches | A ratio | B ratio | C ratio | Volume ratio | Linear volume scale |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| pos0_f086 | 75/80 | 1.340 | 1.297 | 0.981 | 1.966 | 1.253 |
| pos0_f107 | 94/98 | 0.829 | 0.830 | 0.825 | 0.578 | 0.833 |
| pos1_f025 | 18/18 | 0.955 | 0.901 | 0.930 | 0.762 | 0.913 |
| pos1_f050 | 41/44 | 1.438 | 1.267 | 1.000 | 1.798 | 1.216 |
| pos1_f055 | 42/48 | 1.073 | 1.000 | 0.987 | 1.153 | 1.049 |

## Primary target comparison

The old v009 and v028 available output matched all 22 primary targets. Its median output/GT ratios were A=1.657, B=1.509, C=0.974, volume=2.596, and RMS log-axis error=0.443.

The selected v019 stable support output also matches all 22 primary targets:

| Scope | Targets | A ratio | B ratio | C ratio | Volume ratio | RMS log-axis error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pos0 frame 86 | 16 | 1.404 | 1.229 | 0.816 | 1.200 | 0.298 |
| Pos0 frame 107 | 6 | 0.999 | 1.007 | 0.645 | 0.604 | 0.335 |
| **Combined v019** | **22** | **1.344** | **1.211** | **0.758** | **1.087** | **0.317** |

Stable connected support substantially reduces the oversized XY axes and brings combined volume close to the manual reference. The remaining systematic error is C radius underestimation, strongest on frame 107. This is the next shape problem; it must not be hidden by the good combined volume value.

The experimental full PCA v020 is not the selected result. On frame 86 it accepted PCA for 20 of 82 detected cells and only 1 of 16 primary targets. Center recall stayed unchanged, while the whole-frame axis MAE worsened from 1.956 to 2.129, so it did not establish a shape improvement.

## Important exclusions

- Frame 149 has 93 M rows at the exact repeated manual default and 25 one-axis-only edits. They are not complete three-axis shape truth.
- Frame 55 M009 and M010 explicitly say center GT only and low shape confidence.
- Manual M names alone do not prove accurate radii; only explicit edit evidence is retained.
- v007 is used only as a supplemental baseline for frames without a newer v009/v028 output. It is not presented as one unified final configuration.

The JSON file beside this report contains every target, exclusion reason, per-frame metric, and matched-cell ratio.
