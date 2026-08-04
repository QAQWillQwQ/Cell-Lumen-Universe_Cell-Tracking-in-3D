# Unified Cell Luminate validation 08042026.1313

## Final entry point

`../Pos1/CellLuminate_DensityTailRouting_08042026.1313.yaml`

YAML SHA256:

`940b8d2feb59db170d480c3b90bffb065ae1c78bbdf66315d9c8a39fb81b70d3`

Executable SHA256:

`70ea257f68e6b7b1fba39618ac7580e22f00da1e54edbfcc65f14258131e0bc6`

## Method

The original bright voxel density smoothstep still controls the continuous
early to late frame adaptation. The new default-off signal tail router adds a
second continuous image measurement: frame maximum divided by the configured
stable upper intensity quantile. This separates compact prominent peaks from
broadly elevated fluorescence, then interpolates only YAML-provided dense
cleanup endpoints.

Detection receives no dataset identifier, frame number, GT path, GT coordinate,
manual count, or expected detection count. GT is read only after all output CSV
files have been generated.

## Center validation

Validation uses one-to-one minimum-cost maximum-cardinality 3D matching with an
18 scaled pixel radius, input Z scale 4, output Z scale 4, and dense fraction 0.
Pos8 frame 132 uses the latest-mtime policy and selects the newest 168-cell GT.

| Scope | Frames | GT | Missing | Extra |
| --- | ---: | ---: | ---: | ---: |
| Pos0 | 6 | 260 | 0 | 16 |
| Pos1 | 15 | 594 | 0 | 74 |
| Pos7 | 4 | 56 | 0 | 5 |
| Pos8 | 5 | 214 | 0 | 8 |
| Total | 30 | 1,124 | 0 | 103 |

Full output and validation report:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/20260804_unified_v002_all30`

## Compatibility

The final entry point resolves to exactly the same configuration as the tested
v002 candidate. Its Pos8 frame 132 CSV is byte-identical to the all-30 run.
With the new router disabled, the frozen Pos0/Pos1 configuration and the Pos8
v040 configuration remain byte-identical to their accepted outputs.

All 32 direct Human CSV files retain the same SHA256 values as the previous
integrity snapshot. No Human GT file was rewritten.
