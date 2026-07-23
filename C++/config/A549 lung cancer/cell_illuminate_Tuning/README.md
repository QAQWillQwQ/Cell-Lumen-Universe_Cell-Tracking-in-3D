# A549 Cell Illuminate tuning package — 2026-07-23

This directory centralizes every configuration, report, evaluator, and written
decision produced while tuning A549 Cell Lumen.  Large per-frame TIFF/CSV/log
outputs remain on the designated T9 output volume and are indexed below.

## Selected deliverable

- Final YAML: `../A549_cell_illuminate_Best_20260723.yaml`
- Target: A549 sequence 02, 30 frames, one large cell with external protrusions.
- Count: 30/30 exact frames, 0 extra, 0 miss.
- Center error: mean 2.386997, maximum 4.433373 scaled units.
- Manual shape comparison: `a/x=52.131`, `b/y=58.0`, `c/scaled-z=33.6`;
  continuous volume ratio 0.999999965.
- Sparse official SEG: micro Dice 0.851394, IoU 0.741242.
- Sequence 01 compatibility: 30/30, 0 extra, 0 miss; mean/max center
  3.872431/6.486559; SEG micro Dice 0.825510.

The manual CSV center is never used for sequence 02.  Only its three radii and
volume serve as the requested stable-body reference.

## Directory contents

- `config_*.yaml`: chronological parameter probes/candidates v001--v017.
- `A549_CELL_LUMEN_TUNING_LOG_20260723.md`: causes, changes, results, decisions,
  safety notes, and every run identifier.
- `FINAL_RESULT_SUMMARY_20260723.md`: compact final acceptance report.
- `reports/run009`: first 30/30 count-success candidate, strict v2 evaluation.
- `reports/run016`: selected numerical candidate before final packaging.
- `reports/run020_final_seq02`: final frozen sequence-02 evaluation.
- `reports/run021_seq01`: final configuration's sequence-01 compatibility report.
- `tools/evaluate_a549_cell_lumen.py`: strict TRA/SEG/manual-shape evaluator.
- `tools/analyze_a549_center_estimators.py`: reproducible rejected-center study.
- `MANIFEST.sha256`: integrity hashes for the compact tuning package and final
  source/config/evaluation artifacts.

`config_A549_cell_lumen_02_probe_v017_connected_merge_weighted_center.yaml`
was recorded but intentionally not executed: run016 already exceeded the user's
accepted accuracy, so the extra center experiment was stopped to minimize risk.

## External run index

Output root:

`/Volumes/T9/🦠Cell Universe/🟣Output/☣A549_LunCaner_AllRun 0723.2026/⚡️Cell_illuminate_A549`

- `run_000_baseline_existing_yaml_t000_20260723`: reproduced seven detections.
- `run_001`--`run_015`: causal probes and sweeps; see the tuning log.
- `run_016_probe_connected_merge_tiny_filter_full02_20260723`: selected
  numerical full run, TIFF output skipped during tuning.
- `run_018_final_best_config_smoke_t000_20260723`: flattened-best-YAML smoke test.
- `run_019_default_off_regression_original_t000_20260723`: byte-identical legacy
  regression proving all new switches are safe by default.
- `run_020_FINAL_A549_cell_illuminate_Best_20260723`: final frozen result with
  all 30 CSVs, logs, real TIFFs, synthetic TIFFs, config/source snapshots, and
  strict evaluation (60 TIFF files, approximately 1.2 GB).
- `run_021_compatibility_seq01_final_config_20260723`: complete sequence-01
  compatibility run and strict evaluation.
- `run_022_tuning_folder_chain_smoke_t000_20260723`: byte-identical reload test
  proving the centralized intermediate YAML inheritance chain remains runnable.

## Reproduction command

```bash
C++/build/celluniverse --cell-lumen \
  "/path/to/A549/02/t000.tif" \
  "/path/to/output/frame000" \
  "C++/config/A549 lung cancer/A549_cell_illuminate_Best_20260723.yaml" \
  "/path/to/output/frame000.csv"
```

Do not pass the sequence-01 manual CSV as the optional standalone initial-prior
argument for sequence 02; that would import a center from the wrong sequence.
