# A549 Cell Lumen tuning log — 2026-07-23

This log is the audit trail for adapting the standalone Cell Lumen detector to
`A549 Lung Cancer ... /02`.  Every detector change remains opt-in and defaults
to the legacy behavior unless an A549 YAML explicitly enables it.

## Evaluation contract

- Raw sequence: 30 frames, `t000.tif` through `t029.tif`, shape `(28,270,400)`.
- Coordinate convention: TIFF `(z,y,x)`; CSV `x,y,z_raw`; evaluation distance
  is `sqrt(dx^2 + dy^2 + (7 * dz_raw)^2)`.
- `02_GT/TRA` has exactly one label in every frame and is used for center,
  miss, and extra evaluation.
- `02_GT/SEG` exists for 15 frames and is used for shape Dice/IoU only.
- The supplied manual CSV belongs to sequence 01 (its center must never be
  used for sequence 02).  Its radii `52.131 / 58.0 / 33.6` are retained only
  as the requested stable body-size prior.
- Primary objective order: zero miss/extra, then center error, then body shape.

## Hidden relationships found

1. The supplied historical A549 YAML explicitly disables Cell Lumen, but the
   standalone `--cell-lumen` CLI does not check that flag.  It therefore ran
   default Cell Lumen settings rather than a tuned A549 configuration.
2. The screenshot's seven centers came from the percentile connected-component
   path, not seeded watershed.  At t000 one permissive connected component
   contained 12 strong internal seeds; deduplication reduced them to 8 and
   fragment merging left 7.
3. The inherited `cell.minARadius=5` also controlled the seed merge distance,
   split separation, dedup distance, and local seed window.  A roughly 55-pixel
   body was consequently analyzed in only 15--25-pixel windows.
4. The legacy raw path sets `thresholdLow = 0.5 * thresholdHigh`.  A549 has a
   nonzero camera background near 460--470, so this threshold can fall below
   background and create 0.66--3.02 million-voxel false coarse components.
5. Candidate scoring rewards additional cells by default, so an over-split
   hypothesis can outscore a biologically correct single-body hypothesis.
6. A local-contrast seeded watershed avoids the raw intensity offset.  A 94th
   percentile contrast mask produced about 59k voxels at t000, closely matching
   both the manual-body raw-equivalent volume (about 60.8k) and official SEG
   median (about 58.3k).
7. The cell's connected protrusions are nearly as bright as its body and remain
   in the same connected component.  Brightness thresholding or largest-CC
   filtering alone therefore cannot remove them safely; body scale and thick
   interior geometry are the safer evidence.

## Run history

All run artifacts are under:

`/Volumes/T9/🦠Cell Universe/🟣Output/☣A549_LunCaner_AllRun 0723.2026/⚡️Cell_illuminate_A549`

| Run | Change and reason | Result | Decision |
|---|---|---|---|
| `run_000_baseline_existing_yaml_t000_20260723` | Exact supplied YAML, no prior. Establish screenshot baseline. | t000: 7 detections; nearest GT-center error about 8.4; 6 extra, 0 miss. | Reproduced failure. |
| `run_001_probe_v001_density_collapse_*` | Reused the old initial-prior density-collapse machinery without a prior path to test post-hoc consolidation. | t000: 7 -> 3; t014/t029: 1 but centers were badly biased and radii hit 90/90/70. | Rejected. Collapse can hide an oversized coarse mask. |
| `run_002_probe_v002_body_scale_*` | Corrected A549 min radii and candidate-volume scoring while keeping the legacy percentile detector. | t000: 2, t014: 1 accurate, t029: 1 but wrong coarse-volume center. | Causal confirmation only; raw low threshold remains unsafe. |
| `run_003_probe_v003_seeded_watershed_*` | Switched to local-contrast watershed, one full-body marker, loose mask percentile 60. | t000/t014/t029 all exactly 1; center errors about 9.8/5.3/8.6; radii hit 70/70/50. | Count success; mask too large. |
| `run_004`--`run_007` mask sweep | Changed only watershed mask percentile: 80/90/94/97. | t000 assigned voxels: 163,493 / 97,351 / 59,087 / 29,586. 94 matched the independent body volume best. | Selected mask percentile 94. |
| `run_008_candidate_v008_*` | Normal downstream selection, exact manual sorted-radii prior, plus a +7 scaled-z correction inferred from the loose mask. | Exactly 1 on representative frames, but tighter mask no longer had the old z bias; correction over-shifted z. | Removed offset. |
| `run_009_candidate_v009_full02_20260723` | Mask 94, normal selection, zero z offset, manual size-only prior. | 30/30 exact frames, 30 matched, **extra=0, miss=0**. Mean center distance 4.2235, max 10.4880. 15-frame SEG macro Dice 0.8333, IoU 0.7159. | First complete count-success candidate. Continue center refinement. |
| `run_010`--`run_012` center sweep | Geometric-center blend 0.0 / 0.5 / 1.0 on frames 0--4,14,29. | Representative mean/max error: 7.33/10.98, 6.06/9.50, 5.34/8.63. | Pure geometry is better than intensity weighting; test thick-core center next. |
| `run_013_probe_distance_core70_t000_20260723` | Enabled the new distance-core center at fraction 0.70 for an implementation smoke test. | The core contained only 980 voxels and moved t000 to `(263.38,95.46,12.38)`. Whole-sequence reconstruction predicted mean error 16.66. | Rejected for A549; rotating internal thick/bright structure is not a stable body center. The generic switch remains default false. |
| `run_014_candidate_xy_ordered_body_prior_*` | Preserved coordinate-specific manual axes instead of sorting xy radii. | Representative frames remained exactly one cell and now output `a/x=52.131, b/y=58.0, c/z=33.6`. | Selected shape convention. |
| `run_015_probe_internal_peaks_connected_merge_*` | Deliberately lowered marker spacing to expose 100 seeds and enabled connected-basin merging. | t014: 76 qualified per-seed cells -> 1 basin. t000: 79 -> 2 basins; the second was a disconnected 9-voxel bright island. | Main over-segmentation repair works; add a conservative tiny-basin guard. |
| `run_016_probe_connected_merge_tiny_filter_*` | Reused the existing default-off tiny-artifact guard with a 1200-voxel ceiling. | t000/t014/t029 exactly one cell; t000 9-voxel island rejected while the ~59k-voxel body was retained. | Promoted to full-sequence validation. |
| `run_016_probe_connected_merge_tiny_filter_full02_20260723` | Full 30-frame stress validation with up to 100 internal markers, connected-basin merge, tiny-island filtering, xy-axis preservation, and the manual size-only prior. | **30/30 exact, extra=0, miss=0; mean center error 2.3870, max 4.4334.** Axis-specific radius error ~= 0, volume ratio ~= 1.000. SEG micro Dice 0.8514; SEG-centered shape-only micro Dice 0.8556. | **Selected final method.** Better center and shape than run009 while directly solving internal-peak over-splitting. |
| `config ... v017_connected_merge_weighted_center` | Planned pure weighted-center endpoint after run016. | Configuration was recorded but not executed because the user accepted run016 accuracy and requested conservative finalization. | Preserved as an unselected intermediate; no extra code/risk added. |
| `run_018_final_best_config_smoke_t000_20260723` | Assembled the selected overrides into the first user-facing Best candidate and rebuilt the final binary.  The candidate still inherited run1 and Shared base; the historical run name must not be interpreted as proof of standalone packaging. | t000 CSV is byte-identical to run016 full frame000; 79 seed cells -> 2 basins -> one 9-voxel rejection -> exactly one body. | Detector behavior verified; standalone packaging was completed later in run024. |
| `run_019_default_off_regression_original_t000_20260723` | Re-ran the untouched historical A549 YAML after all source changes. | Seven-row detection CSV is byte-for-byte identical to run000. | Confirms all new behavior is inactive unless a YAML opts in. |
| `run_020_FINAL_A549_cell_illuminate_Best_20260723` | Stable Release binary, user-facing best YAML, full 30-frame sequence 02, real/synthetic TIFF previews enabled, frozen config/source/evaluator. | All 30 CSVs are byte-identical to run016; 60 preview TIFFs generated (about 1.2 GB). Strict v2 evaluation repeats 30/30, extra=0, miss=0, mean/max center 2.3870/4.4334, volume ratio 1.000, SEG micro Dice 0.8514. | **Final sequence-02 deliverable.** |
| `run_021_compatibility_seq01_final_config_20260723` | Applied the same final YAML to the filtered sequence 01 as a compatibility check. | 30/30, extra=0, miss=0; mean/max center 3.8724/6.4866; manual-prior volume ratio 1.000; SEG micro Dice 0.8255. | Confirms the selected configuration also removes the old oversized sequence-01 result. |
| `run_022_tuning_folder_chain_smoke_t000_20260723` | Moved all intermediate YAMLs into `cell_illuminate_Tuning`, updated only the two parent-relative base paths, then reloaded the full v016 inheritance chain. | t000 completed and its CSV is byte-identical to run016. | Confirms the centralized intermediate package remains reproducible. |
| `run_023_reference_inherited_best_t000_20260723` | Ran the old Best -> original run1 -> Shared-base chain immediately before flattening, preserving an exact behavioral reference. | t000 completed and its detection CSV is byte-identical to run020 frame000. | Locks the reference output used to audit the standalone conversion. |
| `run_024_STANDALONE_BEST_FULL02_20260723` | Recursively deep-merged the exact runtime chain into one Best YAML, removed the inheritance key, copied only that file into an isolated directory, and ran all 30 sequence-02 frames. | Isolated load succeeded; 30/30 CSVs are byte-identical to run020. Strict evaluation repeats 30/30 exact, extra=0, miss=0, mean/max center 2.3870/4.4334, volume ratio 1.000, SEG micro Dice 0.8514. | **Authoritative final standalone validation.** |

## Final selected configuration

- File: `../A549_cell_illuminate_Best_20260723.yaml`
- The final file is fully expanded and has no `base_config` key.  Its parsed
  configuration tree is exactly equal to the previous three-file inheritance
  chain.  The original run1 file remains preserved at its original path but is
  no longer a Best-file dependency.
- The supplied manual CSV contributes only `a/x=52.131`, `b/y=58.0`, and
  `c/scaled-z=33.6`; its sequence-01 center is never read by sequence 02.
- The user's accepted shape tolerance is approximate volume and axis agreement,
  with no obvious 25--33% inflation.  The selected output is substantially
  tighter: continuous volume ratio is approximately 1.000 and each configured
  axis matches the manual reference to floating-point precision.
- Sparse official SEG contains rotation/protrusion details that an axis-aligned
  stable body ellipsoid intentionally does not model.  Dice around 0.85 is
  therefore treated as supporting evidence, not a requirement to draw flagella.

## Code additions (all default off)

- `seededWatershedConnectedBasinMergeEnabled`: exposes the already-generated
  6-connected union of adjacent watershed basins as an optional candidate set.
  It targets one large cell containing several internal markers while retaining
  the legacy per-seed result when disabled.
- `seededWatershedDistanceCoreCenterEnabled` with fraction/blend controls:
  estimates center from the thickest distance-transform core so thin protrusions
  have less leverage.  It requires the existing distance transform switch and
  performs its additional label scan only when enabled.  A549 evidence showed
  that its rotating internal thick patch is unstable, so the best YAML keeps it
  explicitly false.
- `preserveOutputXyRadiusOrderEnabled`: keeps zero-rotation output semantics
  explicit (`a=image x`, `b=image y`) and permits a valid `b>a`.  False preserves
  the legacy max/min-sorted radii byte-for-byte.  A549 enables it because its
  manual row is `a=52.131, b=58.0`.
- `evaluate_a549_cell_lumen.py`: downstream-only evaluator for 30-frame TRA
  counts/centers and 15-frame SEG shape metrics.  Schema v2 uses a strict
  23-scaled-unit matching gate, reports fixed-axis radii instead of hiding xy
  swaps through sorting, and explicitly ignores the manual CSV center.
- `analyze_a549_center_estimators.py`: reproducible offline analysis of weighted,
  geometric, distance-core, and symmetric-quantile centers.  It did not add a
  production switch because the simpler connected-basin result was better and
  the user requested conservative finalization.

## Safety and regression notes

- Never pass the sequence-01 manual CSV as a standalone CLI initial-prior
  argument for sequence 02.  The optional CLI argument forcibly enables the
  initial-prior collapse path and its center belongs to the wrong sequence.
- The connected-basin implementation deliberately routes
  `seededWatershedPreferOverPercentile=true` through unified selection instead
  of the historical early return, so shared downstream filters remain active.
- Parameter sweeps set `CELLUNIVERSE_CELL_LUMEN_SKIP_TIFF=1` because standalone
  previews otherwise consume about 41 MB per frame.  A final selected run must
  regenerate review TIFFs after numerical validation.
- Connected-basin merging can merge truly touching cells and costs additional
  full-volume passes; its C++ default stays false.  It is enabled only by the
  A549 best YAML, whose sequence contains one known cell.
- Distance-core centering and connected-basin merging must not be interpreted
  as composable center policies: merged cells are rebuilt from the connected
  component statistic and do not inherit per-seed core centers.  The final A549
  YAML enables connected merging and explicitly disables distance-core center.
- Several older generic heuristics treat `majorRadius` as the longest xy axis.
  `preserveOutputXyRadiusOrderEnabled` is therefore default false and is safe in
  this validated single-cell path; future dense-dataset use should audit gates
  to use `max(a,b)`.
