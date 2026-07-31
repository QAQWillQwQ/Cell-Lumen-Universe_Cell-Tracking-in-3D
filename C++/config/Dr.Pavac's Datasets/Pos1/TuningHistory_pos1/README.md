# Pavac Pos1 Cell Lumen tuning history

This directory keeps the complete parameter tuning history for Pavac Pos1. The YAML filenames and version numbers are preserved so that old experiments can still be traced in their original order.

## Directory layout

| Folder | YAML count | Purpose |
| --- | ---: | --- |
| `01_best_history` | 2 | Best snapshots saved before the numbered tuning series |
| `02_early_mid` | 50 | Early and middle frame tuning, including the separate July 28 cleanup branch |
| `03_f149_sequence` | 70 | Sequential frame 149 late density experiments |
| `04_f149_tests` | 64 | Frame 149 one parameter tests and small combination tests that branch from `v092` or `v105` |
| `05_audits` | 13 | Observation only configs for candidate stages, shadow stages, containment, and duplicate filtering |
| `06_live_tests` | 12 | Numbered snapshots for `v131` through `v142`, including the connected image body diagnostics and final regressions |

Historical set: 199 YAML files. Current numbered test snapshots: 12 YAML files. Total currently archived: 211 YAML files.

The version identifiers `v049`, `v050`, and `v051` each occur in two intentional branches. Their full filenames and dates distinguish the July 28 cleanup work from the July 29 frame 149 work.

## Result records

See `RESULTS_INDEX.csv` for results that can be tied to an exact YAML path and output CSV. Its `output_relative_path` column points to the organized output folder. See `OUTPUT_INDEX.csv` for every output move, the config path recorded by each run log, and any mapping that remains unknown. `FINAL_VALIDATION.md` preserves the July 29 milestone and records the direct July 31 standalone regression. The current selected `v142` result is also recorded in `06_live_tests/README.md`. Missing or extra values are not added to older YAML filenames because most historical runs were completed before the latest manual reference was saved. Those runs are clearly marked as a later evaluation instead of being presented as their original historical result.

See `06_live_tests/README.md` for the realtime mapping of `v131` through `v142` to their Pos0 and Pos1 output groups. It records exact config SHA256 values, validation rules, the reason `v134` was eliminated, the difference between diagnostic predictions and saved outputs, and the selected final `v142` result. Active output folders are indexed without moving them.

Unknown results remain `unknown`. No value is inferred from a similar output folder name.

## Organized output folders

The historical output root now uses the same short categories as this YAML history:

| Output folder | Run folder count | Meaning |
| --- | ---: | --- |
| `00_external_baselines` | 3 | A549, C. elegans, and Drosophila reference runs |
| `01_best_history` | 8 | Runs using older Pos1 best snapshots or baselines |
| `02_early_mid` | 125 | Early and middle frame runs |
| `03_f149_sequence` | 71 | Numbered frame 149 tuning sequence runs |
| `04_f149_tests` | 42 | Frame 149 parameter test runs with an exact YAML name in `run.log` |
| `05_audits` | 12 | Default behavior, candidate stage, and duplicate cleanup audits |
| `99_unmapped` | 96 | Historical folders whose logs do not contain an exact config path |

The final frame 149 result, protected regressions, and current July 30 and July 31 test groups remain at the output root. They are intentionally not moved while the main task or another agent may still compare them. Their exact current paths and configs are listed in `06_live_tests/README.md`.

`99_unmapped` does not mean that a run is invalid. It only means that its exact YAML could not be proven from `run.log`. The directory name was not used as a substitute for evidence.

Evaluation reference used by the current index:

`../Human/149_Yiding_Unfinished_07292026.2240.csv`

The reference contains 275 active cell centers. Center evaluation uses one to one matching with an 18 scaled pixel limit and a Z scale of 4. The manual CSV is used only after a Cell Lumen run for evaluation. It is never passed to Cell Lumen as detection input.

## Current final result

The selected independent parameter file is intentionally kept outside this history directory:

`../POS1_best_20260731.0218.yaml`

It has no `base_config` dependency. Its parsed configuration is exactly equal to the fully resolved `v142` snapshot. Its SHA256 is `d76097488586e1cf4817df84de7e8951f0e38e7df17c4f8bb6146383ff3d79a6`.

The full regression outputs are stored at:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/20260731_final_standalone_v142_regression`

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos0_output/20260731_final_standalone_v142_regression`

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/20260731_final_standalone_v142_f149`

## Validation and dependency integrity

The final standalone YAML was named directly by all 19 current regression logs. Pos1 early and middle frames matched 319 of 319 centers with 0 missing and 7 extra. Pos1 frame 149 matched 275 of 275 centers with 0 missing and 62 extra; this frame is retained as a recall reference because its manual annotation may omit real cells. Pos0 matched 82 of 82 centers with 0 missing and 3 extra. Across the three scopes, all 676 annotated centers were recovered. Full rules and output mappings are in `06_live_tests/README.md`, the three saved `VALIDATION.txt` files, and `RESULTS_INDEX.csv`.

All 211 archived YAML files parse successfully. Every `base_config` path resolves, and the dependency graph has no cycles. The reorganization also repaired 11 relative paths that were already broken in the old flat directory. The `v131` through `v135` snapshots are standalone files. Versions `v136` through `v142` intentionally preserve their tested overlay chain; the selected formal YAML is its independent flattened result.

New late density and connected image body behavior remains disabled by default and is enabled only by an explicit YAML. The old Pavac baseline frame 149 output remained byte identical when it was run with the earlier updated binary, and the connected body switch is likewise default false for configs that do not request it.
