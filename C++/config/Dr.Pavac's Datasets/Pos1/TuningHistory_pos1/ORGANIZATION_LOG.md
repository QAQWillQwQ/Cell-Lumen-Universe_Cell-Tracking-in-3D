# Pavac Pos1 history organization log

Organization date: 2026-07-30

Latest documentation update: 2026-07-31

## YAML folder changes

| Old folder | Current folder |
| --- | --- |
| `01_historical_best_snapshots` | `01_best_history` |
| `02_early_middle_pos1_tuning` | `02_early_mid` |
| `03_frame149_late_density_sequential` | `03_f149_sequence` |
| `04_frame149_focused_diagnostics` | `04_f149_tests` |
| `05_supporting_and_audit_configs` | `05_audits` |

All 199 YAML filenames were preserved. This includes every original sequential identifier from `v001` through `v130` and the intentional July 28 and July 29 duplicate branches for `v049`, `v050`, and `v051`.

Relative `base_config` paths were updated only to follow the folder renames. No algorithm parameter value was changed by this organization work.

## Output folder changes

357 historical run folders were moved into seven short categories. Three current or protected run folders stayed at the output root.

`OUTPUT_INDEX.csv` is the complete row by row move record. It contains the original output folder, current output path, category, config paths found in logs, current YAML path when one exact match exists, and the reason when a mapping is unknown.

Missing and extra counts were not added to filenames. Most old experiments predate the current manual reference, so their original contemporary scores are not available. `RESULTS_INDEX.csv` keeps later re-evaluation scores together with their exact evaluation basis instead of presenting those scores as original run names.

## Realtime July 30 tests

The `06_live_tests` folder was created for active numbered regressions. Exact standalone snapshots were archived for `v131`, `v132`, and `v133`; each archived file has the same SHA256 value as the config path recorded in its run logs.

When the next sample output appeared with a `v134` identifier, its exact standalone YAML was archived as `POS1_v134_cluster_unclipped_no_shallow_20260730.yaml`. The sample logs do not include a Git commit or binary hash, so the index explicitly distinguishes exact YAML evidence from unrecorded binary code context.

The `v134` sample was later evaluated and eliminated because it lost two Pos1 frame 50 cells. Its result remains in the indexes so the failed direction can be reviewed instead of repeated.

The winning `v135` config was archived as `POS1_v135_deep_overlap_peak_guard_20260730.yaml`. Its SHA256 matches both the test config named by all 19 regression logs and the formal standalone `POS1_best_20260730.2113.yaml`. The final YAML has no `base_config` dependency. `v135` achieved zero missing on the complete Pos1 early and middle set, Pos1 frame 149 recall reference, and all available Pos0 GT frames.

Current output groups were not moved because the main task and parallel agents may still read them. `06_live_tests/README.md` maps both Pos0 and Pos1 output groups to their exact configs and separates completed validation from pending validation. After the full `v133` evaluator finished, its reliable Pos1 and Pos0 results were added without renaming an active output directory.

Unnumbered ablation configs remain at their active source paths. They are not given invented `vNNN` identifiers. Their child `run.log` files remain the source of truth until the main task promotes and archives a numbered candidate.

## July 31 connected image body update

Versions `v136` through `v142` were preserved in `06_live_tests` without moving or renaming a YAML. Their exact SHA256 values, output folders, and evaluation rules are recorded in `06_live_tests/README.md`.

The sequence separates observation from effect:

- `v136`, `v138`, `v139`, and `v140` are diagnostic-only runs. Their saved frame 25 CSV files remain unchanged and evaluate as 18 matched, 0 missing, and 6 extra. The removal values in their logs are predictions only.
- `v137` applied the first connected body merge and reduced frame 25 to 0 missing and 2 extra.
- `v141` applied the 0.50 connectivity threshold and reduced frame 25 to 0 missing and 0 extra.
- `v142` aligned the centroid component threshold with the accepted connectivity threshold. Frame 25 remained at 0 missing and 0 extra while its mean and maximum center errors decreased.

The selected independent YAML is `../POS1_best_20260731.0218.yaml`. It is the standalone resolved form of `v142`, has no `base_config`, and was directly named by all 19 final regression logs. The saved validations recover 319 of 319 Pos1 early and middle centers, 82 of 82 Pos0 centers, and 275 of 275 frame 149 centers.

No YAML or output directory was moved or renamed during this documentation update. `RESULTS_INDEX.csv` and `OUTPUT_INDEX.csv` were extended with the seven frame 25 versions, the older `v141` regressions, and the three direct final standalone validation groups. Frame 149 extras remain labeled as traceability data because its current manual reference is unfinished.
