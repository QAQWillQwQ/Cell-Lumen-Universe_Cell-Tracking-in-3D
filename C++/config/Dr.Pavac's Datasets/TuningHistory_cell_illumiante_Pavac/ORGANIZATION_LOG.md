# Pavac Pos1 history organization log

Organization date: 2026-07-30

Latest documentation update: 2026-08-03

## August 9 active archive update

The archive now contains 378 YAML files. The 97 numbered configs added after the
August 3 snapshot cover Pos7/8, unified Pos5 work, and original low-quality
data. Their original YAML filenames and every `vNNN` identifier remain
unchanged.

Three flattened milestone YAML files that previously lived beside the active
ComprehensiveBest entry were moved into `01_best_history`. Their filenames and
bytes are unchanged, bringing that category from 8 to 11 files.

Compatibility symlinks remain under `../Pos1` for those three historical entry
names. Existing Pos7/8 and unified overlay configs still resolve their original
`base_config` paths. A full Pavac YAML path audit after organization found 0
broken base-config edges.

Four category folders received shorter purpose names:

| Previous folder | Current folder |
| --- | --- |
| `08_pos7_pos8` | `08_pos7&8` |
| `09_unified` | `09_unified&pos5` |
| `10_original_low_quality` | `10_original_lowQ` |
| `ShapeAudit_20260801` | `11_shape` |

No YAML algorithm value changed. All filename-only `base_config` links stay
inside their category and remain valid. Documentation and indexes were updated
to the new folder names.

`ACTIVE_YAML_OUTPUT_MANIFEST.csv` now provides exact config-to-output evidence
for active branches. A row is mapped only when the output `run.log` records the
exact YAML basename. Result fields remain empty unless a separate validation
record proves them. Original low-quality runs that existed only in temporary
directories remain `unmapped`; their paths and result counts were not recreated
from memory.

## August 3 unified archive update

The Pos0 center history, Pos1 center history, and August 1 shape audit are now collected under this one directory. The archive contains 278 YAML files:

- 8 best history snapshots
- 50 early and middle Pos1 configs
- 70 sequential frame 149 configs
- 64 focused frame 149 test configs
- 13 audit configs
- 12 connected body live test configs
- 40 Pos0 center configs
- 21 shape configs

The old Pos0 `07_f107_tests` folder became `07_pos0_center`. The shape audit remains `11_shape`. Original version identifiers were preserved.

Milestones with reliable actual outputs received a `🟣` filename prefix. The selected current best received `⚜️`. Corresponding output directories on the external drive received the same marker. `MILESTONE_INDEX.md` is the authoritative exact YAML to output mapping; uncertain historical runs remain unmarked.

All relative dependencies were repaired after the moves. A recursive audit found 278 parseable YAML files, 267 `base_config` edges, 0 broken paths, and 0 cycles. The current standalone YAML has no dependency and is parsed equal to the tested v019 chain.

No detection parameter value was changed solely for organization. Prefixes and folder movement are archival metadata, not new experiments.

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

The historical July 31 independent YAML is now archived as `01_best_history/🟣POS1_best_20260731.0218.yaml`. It is the standalone resolved form of `v142`, has no `base_config`, and was directly named by all 19 final regression logs before the archival rename. The saved validations recover 319 of 319 Pos1 early and middle centers, 82 of 82 Pos0 centers, and 275 of 275 frame 149 centers.

No YAML or output directory was moved or renamed during the original July 31 documentation update. The August 3 archival changes are recorded at the start of this file. Frame 149 extras remain labeled as traceability data because its current manual reference is unfinished.
