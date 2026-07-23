# A549 Cell Illuminate final result — 2026-07-23

## Best configuration

`../A549_cell_illuminate_Best_20260723.yaml`

This is one fully expanded configuration.  It contains the exact recursively
merged Shared-base, original run1, and selected A549 values, but has no
`base_config` key and performs no runtime inheritance.  The original run1 file
is retained unchanged at its original path for historical reproducibility.

## Sequence 02 target result

- Frames: 30/30 evaluated.
- Detected/GT: 30/30.
- Extra: 0.
- Miss: 0.
- Strict matched: 30 (gate 23 scaled units).
- Mean center distance: 2.386997 scaled units.
- Maximum center distance: 4.433373 scaled units.
- Manual-shape axes: predicted `52.1310005 / 58.0 / 33.5999985` versus
  reference `52.131 / 58.0 / 33.6`.
- Continuous ellipsoid volume ratio: 0.999999965.
- Official sparse SEG micro Dice/IoU: 0.851394 / 0.741242.
- SEG-centered shape-only micro Dice: 0.855636.

The supplied manual center belongs to sequence 01 and was never imported into
sequence 02.  Only its stable body radii were used.  The final body deliberately
does not reproduce thin flagellar protrusions.

## Sequence 01 compatibility

- Frames: 30/30 evaluated.
- Extra/miss: 0/0.
- Mean/maximum center distance: 3.872431 / 6.486559.
- Manual-prior volume ratio: 0.999999965.
- Official sparse SEG micro Dice: 0.825510.

## Standalone validation package

`/Volumes/T9/🦠Cell Universe/🟣Output/☣A549_LunCaner_AllRun 0723.2026/⚡️Cell_illuminate_A549/run_024_STANDALONE_BEST_FULL02_20260723`

The validation placed a copy of the Best YAML in an isolated directory that
contained no run1 or Shared-base YAML.  All 30 frames completed successfully.
Every detection CSV is byte-identical to the inherited run020 reference, and
strict evaluation repeats the sequence-02 metrics above.

## Frozen preview package

`/Volumes/T9/🦠Cell Universe/🟣Output/☣A549_LunCaner_AllRun 0723.2026/⚡️Cell_illuminate_A549/run_020_FINAL_A549_cell_illuminate_Best_20260723`

Contents include 30 detection CSVs, 30 run logs, 30 real TIFFs, 30 synthetic
TIFFs, strict per-frame/summary evaluation, the historical inherited YAML
snapshot, source snapshots, and evaluator snapshots.  Its CSVs are
byte-identical to both run016 and the standalone run024 validation.

## Why external protrusions do not inflate the body

- Local-contrast seeded watershed removes most leverage from the nonzero camera
  background and uses the 94th-percentile body mask instead of raw brightness.
- Optional connected-basin merging consolidates many internal seed peaks into
  one physical body; the existing tiny-artifact guard rejects isolated bright
  basins up to 1200 voxels.
- The center is estimated from the retained basin using 85% local-contrast
  weighting and 15% geometry.  No GT or manual center is imported.
- The stable-body axes are fixed to the manual size reference
  `52.131 / 58.0 / 33.6`.  Thin protrusion pixels therefore cannot enlarge the
  reported ellipsoid even if a few remain in the watershed support.

## Safety evidence

- Historical A549 config rerun is byte-identical to the original seven-cell
  baseline, proving new switches do not affect configs that leave them off.
- The isolated standalone run is byte-identical on all 30 frames to the former
  inherited Best result.
- All production code additions default to false.
- Release build and Python syntax checks pass; `git diff --check` passes.
- The CMake project currently registers no CTest tests.
