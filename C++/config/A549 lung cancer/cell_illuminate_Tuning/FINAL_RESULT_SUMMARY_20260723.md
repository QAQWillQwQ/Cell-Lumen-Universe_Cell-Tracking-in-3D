# A549 Cell Illuminate final result — 2026-07-23

## Best configuration

`../A549_cell_illuminate_Best_20260723.yaml`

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

## Final output package

`/Volumes/T9/🦠Cell Universe/🟣Output/☣A549_LunCaner_AllRun 0723.2026/⚡️Cell_illuminate_A549/run_020_FINAL_A549_cell_illuminate_Best_20260723`

Contents include 30 detection CSVs, 30 run logs, 30 real TIFFs, 30 synthetic
TIFFs, strict per-frame/summary evaluation, frozen YAML hierarchy, source
snapshots, and evaluator snapshots.  All final CSVs are byte-identical to the
previously selected run016 numerical validation.

## Safety evidence

- Historical A549 config rerun is byte-identical to the original seven-cell
  baseline, proving new switches do not affect configs that leave them off.
- All production code additions default to false.
- Release build and Python syntax checks pass; `git diff --check` passes.
- The CMake project currently registers no CTest tests.

