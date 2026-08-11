# Pavac Cell Lumen tuning history

Updated: 2026-08-09

This directory is the unified archive for Pavac center and shape experiments. Original version identifiers are preserved. Reliable milestones use `🟣`; the selected current best uses `⚜️`. A marker is applied only when a matching actual run output and a trustworthy result record exist.

The experiment catalog has 375 YAML files. Three flattened compatibility
entries are additionally preserved in `01_best_history`, so the directory has
378 physical YAML files. The compatibility entries are not counted twice as
new experiments. `RESULTS_INDEX.csv` and `OUTPUT_INDEX.csv`
preserve the verified early history. Later Pos7/8, unified Pos5, and original
low-quality experiments are covered by `ACTIVE_YAML_OUTPUT_MANIFEST.csv`.
That manifest records an output only when `run.log` names the exact config. It
does not infer matched, missing, or extra counts. `ACTIVE_YAML_COVERAGE.md`
lists every active YAML that still has no persistent output evidence.

## Directory layout

| Folder | YAML count | Purpose |
| --- | ---: | --- |
| `01_best_history` | 8 + 3 compatibility | Historical best snapshots and flattened entry copies |
| `02_early_mid` | 50 | Pos1 early and middle frame tuning |
| `03_f149_sequence` | 70 | Sequential frame 149 late density experiments |
| `04_f149_tests` | 64 | Focused frame 149 ablations and diagnostics |
| `05_audits` | 13 | Candidate stage and cleanup observation configs |
| `06_live_tests` | 12 | Connected image body experiments v131 through v142 |
| `07_pos0_center` | 40 | Pos0 center recovery experiments, including nested sweeps |
| `08_pos7&8` | 33 | Pos7/8 recall, density cleanup, and Z profile experiments |
| `09_unified&pos5` | 39 | Unified routing and Pos5 center/shape experiments |
| `10_original_lowQ` | 24 | Original low-quality percentile, boundary, and Z rescue experiments |
| `11_shape` | 22 | Stable connected support and PCA shape experiments |
| **Experiment total** | **375** | Original tuning experiments; all version identifiers preserved |
| **Physical YAML total** | **378** | Experiment total plus three compatibility entry copies |

The identifiers `v049`, `v050`, and `v051` occur in two intentional historical branches. Their dates and full filenames distinguish them.

## August 9 active handoff

Unified Pavac entry point before the original low-quality extension:

`../CellLuminate_pavac_ComprehensiveBest/🟣AdaptivePeakShape_08052026.1212.yaml`

The August 4 flattened density-tail entry is preserved at:

`01_best_history/CellLuminate_DensityTailRouting_08042026.1313.yaml`

Current original low-quality handoff:

`../Original_LowQuiality_Dataset/Cell_illuminate_yaml/🟣LowQualityTailRoute_08082026.1822.yaml`

The low-quality YAML currently has no persistent exact run directory in the
mounted archive. Its row therefore stays `unmapped` in the active manifest.
Do not attach remembered center counts to it until its CSV, run.log, and
validation report are stored together.

## August 3 archived best

Direct standalone YAML:

`../Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

Archive copy:

`01_best_history/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

Both files have SHA256 `cd37fa3e82954bc7f0bc498f56a0a0675513134097a039b30029baced33598d2`. They contain no `base_config`. The standalone configuration is recursively equal to the tested v019 chain.

Actual full output:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/⚜️20260801_v037_shape_v019_mutual_density_transfer_all21_GT854_Miss0_Extra92`

Accepted center validation uses one to one assignment, an 18 scaled pixel limit, Z scale 4, and dense fraction 0. Across 21 annotated frames it recovered 854 of 854 centers with 0 missing and 92 unmatched detections. Pos0 contributes 260 GT and 13 unmatched detections. Pos1 contributes 594 GT and 79 unmatched detections. Excluding the explicitly unfinished frame 149 GT, there are 579 GT, 0 missing, and 30 unmatched detections.

The 21 direct run logs name the v019 overlay chain. The standalone YAML was created afterward by fully resolving that chain and was verified field by field. Do not describe the standalone file as directly rerun on all 21 frames unless that regression is performed later.

Under the older strict 12 pixel rule, the same outputs have 24 missing in total. Therefore the verified zero missing claim always includes the accepted 18 pixel rule.

## Shape result

The conservative shape audit contains 22 high confidence manually resized cells. Relative to the old available shape output, v019 changed the median output to GT ratios as follows:

| Metric | Old output | v019 |
| --- | ---: | ---: |
| A radius | 1.657 | 1.344 |
| B radius | 1.509 | 1.211 |
| C radius | 0.974 | 0.758 |
| Volume | 2.596 | 1.087 |
| RMS log axis error | 0.443 | 0.317 |

Stable 3D connected support fixed much of the oversized XY shape and overall volume. The remaining important shape error is C radius underestimation, especially on Pos0 frame 107. Full PCA v020 remains experimental because it did not improve the trusted targets.

## Index files

- `MILESTONE_INDEX.md` maps every `⚜️` and `🟣` YAML to its exact marked output.
- `FINAL_VALIDATION.md` records current and historical validation evidence.
- `RESULTS_INDEX.csv` stores results tied to exact configs and evaluation rules.
- `OUTPUT_INDEX.csv` records output movement and YAML mappings.
- `ACTIVE_YAML_OUTPUT_MANIFEST.csv` records exact active YAML to run-log mappings.
- `ACTIVE_YAML_COVERAGE.md` exposes active YAML with missing persistent evidence.
- `refresh_active_manifest.py` refreshes those two active-stage indexes without evaluating detections.
- `ORGANIZATION_LOG.md` explains every archive restructuring step.
- `11_shape/PAVAC_SHAPE_GT_AUDIT_20260801.md` defines trusted shape targets and metrics.

Unknown historical results remain unknown. No missing or extra count is inferred from a similar folder name.

## Integrity and safety

The current callable Pavac graph has 372 `base_config` edges and 0 broken
paths, including the three Pos1 compatibility entry links. Verification aliases
under `00_verified_links` are excluded from this graph count. The active
manifest inspects 104 current-stage YAMLs: 31 have exact persistent run-log
mappings and 73 remain explicitly `unmapped`. Those 31 configs cover 115
output leaf directories; 39 frame rows have matched/missing/extra values from
saved validation records. Every new Pavac algorithm path remains controlled by
an explicit YAML switch whose default is false.

Human CSV files are evaluation references only. Cell Lumen detection commands did not receive GT paths. Validation scripts read GT after detection completed.
