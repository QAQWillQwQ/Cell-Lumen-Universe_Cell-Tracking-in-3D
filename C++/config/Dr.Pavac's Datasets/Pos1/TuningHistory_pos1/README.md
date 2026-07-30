# Pavac Pos1 Cell Lumen tuning history

This directory keeps the complete parameter tuning history for Pavac Pos1. The YAML filenames and version numbers are preserved so that old experiments can still be traced in their original order.

## Directory layout

| Folder | YAML count | Purpose |
| --- | ---: | --- |
| `01_historical_best_snapshots` | 2 | Best snapshots saved before the numbered tuning series |
| `02_early_middle_pos1_tuning` | 50 | Early and middle frame tuning, including the separate July 28 cleanup branch |
| `03_frame149_late_density_sequential` | 70 | Sequential frame 149 late density experiments |
| `04_frame149_focused_diagnostics` | 64 | Focused frame 149 diagnostic branches and parameter probes |
| `05_supporting_and_audit_configs` | 13 | Candidate, shadow stage, and duplicate cleanup audit configurations |

Total: 199 YAML files.

The version identifiers `v049`, `v050`, and `v051` each occur in two intentional branches. Their full filenames and dates distinguish the July 28 cleanup work from the July 29 frame 149 work.

## Result records

See `RESULTS_INDEX.csv` for results that can be tied to an exact YAML path and output CSV. See `FINAL_VALIDATION.md` for the final frame 149 result, the early and middle regression table, the shape audit, and the default behavior regression. Missing or extra values are not added to YAML filenames because most older runs were completed before the latest manual reference was saved. Those runs are clearly marked as a later evaluation against the current 275 center reference instead of being presented as their original historical result.

Unknown results remain `unknown`. No value is inferred from a similar output folder name.

Evaluation reference used by the current index:

`../Human/149_Yiding_07292026.2240.csv`

The reference contains 275 active cell centers. Center evaluation uses one to one matching with an 18 scaled pixel limit and a Z scale of 4. The manual CSV is used only after a Cell Lumen run for evaluation. It is never passed to Cell Lumen as detection input.

## Current final result

The independent final parameter file is intentionally kept outside this history directory:

`../POS1_best_20260729.2224.yaml`

It has no `base_config` dependency. On frame 149 it produced 337 centers, matched all 275 manual centers, had 0 missing centers, and had 62 extra centers under the evaluation rule above.

The final frame 149 output is stored at:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/20260729_frame149_final_best_2224`

## Validation and dependency integrity

The final YAML was also tested on the 14 available early and middle annotated frames. The combined result was 315 matched, 4 missing, and 15 extra out of 319 manual centers. This is the same combined center result as the previous `POS1_best_20260728.0705.yaml` baseline.

All 199 YAML files parse successfully. Every `base_config` path resolves, and the dependency graph has no cycles. The reorganization also repaired 11 relative paths that were already broken in the old flat directory.

New late density code behavior remains disabled by default and is enabled only by the Pavac final YAML. The old Pavac baseline frame 149 output remained byte identical when it was run with the updated binary.
