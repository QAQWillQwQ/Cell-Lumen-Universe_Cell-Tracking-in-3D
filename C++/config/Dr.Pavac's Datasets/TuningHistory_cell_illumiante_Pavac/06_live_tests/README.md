# Pavac live tests from 2026-07-30 through 2026-07-31

This folder preserves the numbered YAML snapshots used by the current zero missing work. The files are byte for byte copies of the exact configs named by each run log. They are kept here before any output folder is moved, so an active regression cannot be interrupted by history cleanup.

## Numbered config snapshots

| Version | Archived YAML | Original config path recorded by `run.log` | SHA256 |
| --- | --- | --- | --- |
| `v131` | `POS1_v131_overflow_max14_20260730.yaml` | `/private/tmp/pavac-zero-missing-ablation-20260730/overflow_max14.yaml` | `5ec51747ecb8b3e2c3bf96f722dc8796b057b85485f5c154c60d0ba34fc1ae52` |
| `v132` | `POS1_v132_center_peak8_20260730.yaml` | `/private/tmp/pavac-zero-missing-ablation-20260730/center_peak8.yaml` | `c30f3b975ece1cc212187f34440836423ed26ea27110de8c5570afd11cbbd0d3` |
| `v133` | `POS1_v133_precise_overflow_20260730.yaml` | `/private/tmp/pavac-zero-missing-ablation-20260730/precise_overflow.yaml` | `d890dcf7465d9313aed6769cd44cbb58702a49171be2d7bc7c94384f38d85663` |
| `v134` | `POS1_v134_cluster_unclipped_no_shallow_20260730.yaml` | `/private/tmp/pavac-zero-missing-ablation-20260730/v133_cluster_unclipped_no_shallow.yaml` | `d1877c51b44dd96c280b17a140e7b26c75ed08c4f3e0f6e1bf28d9699c3f8368` |
| `v135` | `POS1_v135_deep_overlap_peak_guard_20260730.yaml` | `/private/tmp/pavac-zero-missing-ablation-20260730/v135_deep_overlap_peak_guard.yaml` | `7ef336df3ba11bdd89a159bd904e946d2dcdf153f24e7c781e8fccdae9a1fcdb` |
| `v136` | `POS1_v136_connected_body_diagnostic_20260731.yaml` | same archived path named by the frame 25 `run.log` | `863b90659cdc87248f9d6e0039aad733d521bbf77c934e39eb9d7fa3f2ec2b33` |
| `v137` | `POS1_v137_connected_body_effect_20260731.yaml` | same archived path named by the frame 25 `run.log` | `16e2ce65ea89880fc73aec233d1e0ba81b4ae156e28182e988e5fcca5c17ba09` |
| `v138` | `POS1_v138_connected_body_ratio060_diagnostic_20260731.yaml` | same archived path named by the frame 25 `run.log` | `3b3b2b92a2e20d9228200b85b0457fda9e26ebc05b66bae58bb42e7a7f6872a9` |
| `v139` | `POS1_v139_connected_body_ratio055_diagnostic_20260731.yaml` | same archived path named by the frame 25 `run.log` | `4720a4c9051ff6cdcd520650eb2cf6be55a4b9c0af5163acbc7e4b78bd001250` |
| `v140` | `POS1_v140_connected_body_ratio050_diagnostic_20260731.yaml` | same archived path named by the frame 25 `run.log` | `4fe2bc09c1f2857b7341b23db63f3742808a0124843e7611215b99f4973229a2` |
| `v141` | `POS1_v141_connected_body_ratio050_effect_20260731.yaml` | same archived path named by 20 `run.log` files | `eea967c758566091ace1028602a4110f7e95745b5a7b2502cdc8c28bb2898f3e` |
| `v142` | `POS1_v142_connected_body_centroid_ratio050_20260731.yaml` | same archived path named by the frame 25 `run.log` | `76b3d95c8fc9775053463b4e68fcc067ee309415ecf90725236b341bb2d8ed5c` |

The `v131`, `v132`, `v133`, `v135`, `v141`, and `v142` identifiers have completed either a full regression or the exact standalone validation needed to select the next version. The `v134` identifier is present in the sample output directory and is archived as an eliminated test candidate. Versions `v136` through `v142` preserve the connected image body experiment sequence without renaming any YAML or output directory.

## Exact output mapping

| Version | Dataset | Output folder | Run evidence | Current validation state |
| --- | --- | --- | --- | --- |
| `v131` | Pos1 | `Pos1_output/20260730_v131_all_gt_regression` | 15 child `run.log` files name `overflow_max14.yaml` | Complete; see verified results below |
| `v131` | Pos0 | `Pos0_output/20260730_v131_all_gt_regression` | 4 child `run.log` files name `overflow_max14.yaml` | Complete; see verified results below |
| `v132` | Pos1 | `Pos1_output/20260730_v132_center_peak8_regression` | 15 child `run.log` files name `center_peak8.yaml` | Complete; see verified results below |
| `v132` | Pos0 | `Pos0_output/20260730_v132_center_peak8_regression` | 4 child `run.log` files name `center_peak8.yaml` | Complete; see verified results below |
| `v133` | Pos1 | `Pos1_output/20260730_v133_precise_overflow_regression` | 15 child `run.log` files name `precise_overflow.yaml` | Complete; see verified results below |
| `v133` | Pos0 | `Pos0_output/20260730_v133_precise_overflow_regression` | 4 child `run.log` files name `precise_overflow.yaml` | Complete; see verified results below |
| `v134` | Pos1 | `Pos1_output/20260730_v134_cluster_unclipped_no_shallow_sample` | 6 child `run.log` files name `v133_cluster_unclipped_no_shallow.yaml` | Evaluated and eliminated because frame 50 had 2 missing cells |
| `v134` | Pos0 | `Pos0_output/20260730_v134_cluster_unclipped_no_shallow_sample` | 3 child `run.log` files name `v133_cluster_unclipped_no_shallow.yaml` | Sample evaluated; 0 missing but not promoted |
| `v135` | Pos1 | `Pos1_output/20260730_v135_deep_overlap_peak_guard_regression` | 15 child `run.log` files name `v135_deep_overlap_peak_guard.yaml` | Complete; selected final version |
| `v135` | Pos0 | `Pos0_output/20260730_v135_deep_overlap_peak_guard_regression` | 4 child `run.log` files name `v135_deep_overlap_peak_guard.yaml` | Complete; selected final version |
| `v136` | Pos1 frame 25 | `Pos1_output/20260731_v136_connected_body_diagnostic/f025` | `run.log` names the archived `v136` YAML | Diagnostic output saved unchanged; see the diagnostic distinction below |
| `v137` | Pos1 frame 25 | `Pos1_output/20260731_v137_connected_body_effect/f025` | `run.log` names the archived `v137` YAML | Effect trial; 0 missing and 2 extra |
| `v138` | Pos1 frame 25 | `Pos1_output/20260731_v138_connected_body_ratio060_diagnostic/f025` | `run.log` names the archived `v138` YAML | Diagnostic output saved unchanged |
| `v139` | Pos1 frame 25 | `Pos1_output/20260731_v139_connected_body_ratio055_diagnostic/f025` | `run.log` names the archived `v139` YAML | Diagnostic output saved unchanged |
| `v140` | Pos1 frame 25 | `Pos1_output/20260731_v140_connected_body_ratio050_diagnostic/f025` | `run.log` names the archived `v140` YAML | Diagnostic output saved unchanged |
| `v141` | Pos1 frame 25 | `Pos1_output/20260731_v141_connected_body_ratio050_effect/f025` | `run.log` names the archived `v141` YAML | Effect trial; 0 missing and 0 extra |
| `v141` | Pos1 early and middle | `Pos1_output/20260731_v141_connected_body_regression` | 14 child `run.log` files name the archived `v141` YAML | Complete; 0 missing and 7 extra |
| `v141` | Pos0 | `Pos0_output/20260731_v141_connected_body_regression` | 4 child `run.log` files name the archived `v141` YAML | Complete; 0 missing and 3 extra |
| `v141` | Pos1 frame 149 | `Pos1_output/20260731_v141_connected_body_f149` | one child `run.log` names the archived `v141` YAML | Complete recall reference; 0 missing and 62 extra |
| `v142` | Pos1 frame 25 | `Pos1_output/20260731_v142_connected_body_centroid_ratio050/f025` | `run.log` names the archived `v142` YAML | Effect trial; 0 missing and 0 extra with lower center error than `v141` |
| `v142 final` | Pos1 early and middle | `Pos1_output/20260731_final_standalone_v142_regression` | 14 child `run.log` files name `POS1_best_20260731.0218.yaml` | Direct standalone regression; 0 missing and 7 extra |
| `v142 final` | Pos0 | `Pos0_output/20260731_final_standalone_v142_regression` | 4 child `run.log` files name `POS1_best_20260731.0218.yaml` | Direct standalone regression; 0 missing and 3 extra |
| `v142 final` | Pos1 frame 149 | `Pos1_output/20260731_final_standalone_v142_f149` | one child `run.log` names `POS1_best_20260731.0218.yaml` | Direct standalone recall reference; 0 missing and 62 extra |

All output paths above are relative to:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset`

The output directories remain in place while the main task is active. They can be moved into a finished test category only after no running command or comparison still uses those paths.

## Verified center results

These numbers were recomputed from the saved `initial.csv` files with `validate_pavac_centers.py`. Manual CSV files were used only after detection.

| Version | Scope | GT | Matched | Missing | Extra | Evaluation rule |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `v131` | Pos1 early and middle, 14 frames | 319 | 319 | 0 | 39 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v131` | Pos1 frame 149 | 275 | 275 | 0 | 62 | threshold 18, Z scale 4, dense fraction 0 |
| `v131` | Pos0, 4 frames | 82 | 82 | 0 | 13 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v132` | Pos1 early and middle, 14 frames | 319 | 318 | 1 | 30 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v132` | Pos1 frame 149 | 275 | 275 | 0 | 62 | threshold 18, Z scale 4, dense fraction 0 |
| `v132` | Pos0, 4 frames | 82 | 82 | 0 | 8 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v133` | Pos1 early and middle, 14 frames | 319 | 319 | 0 | 29 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v133` | Pos1 frame 149 | 275 | 275 | 0 | 62 | threshold 18, Z scale 4, dense fraction 0 |
| `v133` | Pos0, 4 frames | 82 | 82 | 0 | 8 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v134` | Pos1 sample, frames 2, 4, 10, 25, 50, and 57 | 144 | 142 | 2 | 16 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v134` | Pos0 sample, frames 1, 20, and 35 | 33 | 33 | 0 | 7 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v135` | Pos1 early and middle, 14 frames | 319 | 319 | 0 | 28 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v135` | Pos1 frame 149 | 275 | 275 | 0 | 62 | threshold 18, Z scale 4, dense fraction 0 |
| `v135` | Pos0, 4 frames | 82 | 82 | 0 | 8 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v136` | Pos1 frame 25 saved diagnostic output | 18 | 18 | 0 | 6 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v137` | Pos1 frame 25 effect output | 18 | 18 | 0 | 2 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v138` | Pos1 frame 25 saved diagnostic output | 18 | 18 | 0 | 6 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v139` | Pos1 frame 25 saved diagnostic output | 18 | 18 | 0 | 6 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v140` | Pos1 frame 25 saved diagnostic output | 18 | 18 | 0 | 6 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v141` | Pos1 frame 25 effect output | 18 | 18 | 0 | 0 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v141` | Pos1 early and middle, 14 frames | 319 | 319 | 0 | 7 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v141` | Pos1 frame 149 | 275 | 275 | 0 | 62 | threshold 18, Z scale 4, dense fraction 0 |
| `v141` | Pos0, 4 frames | 82 | 82 | 0 | 3 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v142` | Pos1 frame 25 effect output | 18 | 18 | 0 | 0 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v142 final` | Pos1 early and middle, 14 frames | 319 | 319 | 0 | 7 | threshold 12, Z scale 4, dense fraction 0.45 |
| `v142 final` | Pos1 frame 149 | 275 | 275 | 0 | 62 | threshold 18, Z scale 4, dense fraction 0 |
| `v142 final` | Pos0, 4 frames | 82 | 82 | 0 | 3 | threshold 12, Z scale 4, dense fraction 0.45 |

### Diagnostic output versus predicted removal

Versions `v136`, `v138`, `v139`, and `v140` ran with `finalConnectedBodyMergeDiagnosticOnly: true`. Their `initial.csv` files therefore preserve the detector output and each evaluates as 18 matched, 0 missing, and 6 extra. Their logs separately record what the connected body stage would have proposed:

| Version | Connectivity ratio | Saved detections | Predicted removal in `run.log` | Saved missing | Saved extra |
| --- | ---: | ---: | ---: | ---: | ---: |
| `v136` | 0.65 | 24 | 7 | 0 | 6 |
| `v138` | 0.60 | 24 | 7 | 0 | 6 |
| `v139` | 0.55 | 24 | 7 | 0 | 6 |
| `v140` | 0.50 | 24 | 9 | 0 | 6 |

The predicted removal count is not a saved result and is never used as the missing or extra score. The effect versions actually applied the stage: `v137` removed 7 stage candidates, `v141` removed 9, and `v142` proposed and removed 9 with 0 rejected groups.

The frame 149 `v133` reference is `149_Yiding_Unfinished_07292026.2240.csv`. Its 62 extras are recorded for traceability but are not the current extra reduction target. The active extra work uses the annotated Pos1 early and middle frames together with all available Pos0 GT frames.

`v134` was eliminated because its Pos1 sample lost two frame 50 cells. Its run logs do not record a Git commit or binary hash, so this archive proves the exact YAML mapping but does not claim that YAML alone captures the uncommitted code state used by the sample binary.

## Historical July 31 selected YAML

The standalone file used by these July 31 logs is now archived at:

`../01_best_history/🟣POS1_best_20260731.0218.yaml`

Its SHA256 is `d76097488586e1cf4817df84de7e8951f0e38e7df17c4f8bb6146383ff3d79a6`. It has no `base_config` dependency. Its parsed configuration is exactly equal to the recursively resolved `v142` overlay. All 19 final regression logs directly name this standalone file: 14 Pos1 early and middle frames, 4 Pos0 frames, and Pos1 frame 149.

The current August 1 best is documented in the parent `README.md` and `MILESTONE_INDEX.md`.

## Other active ablations

The following groups are indexed in place because another agent or the main task may still read them:

| Output group | Config evidence |
| --- | --- |
| `Pos1_output/20260730_zero_missing_ablation` | Every child run keeps its exact `/private/tmp/pavac-zero-missing-ablation-20260730/*.yaml` path in `run.log` |
| `Pos1_output/20260730_mutual_guard_ablation` | Every completed child run keeps its exact `.tmp/pavac-mutual-guard-ablation-20260730/*.yaml` path in `run.log` |
| `Pos0_output/20260730_mutual_guard_ablation` | Every completed child run keeps its exact `.tmp/pavac-mutual-guard-ablation-20260730/*.yaml` path in `run.log` |
| `Pos1_output/20260730_center_peak10_1_sample` | Child logs name `center_peak10_1.yaml` |
| `Pos1_output/20260730_precise_overflow_sample` | Child logs name `precise_overflow.yaml` |

These ablation YAMLs are not assigned invented sequential version numbers. When a candidate becomes a full numbered regression, its exact config is copied here and its real version identifier is added to the tables above.

Three small output groups do not contain `run.log`, so their suggestive directory names are not accepted as exact config evidence:

| Output group | Files found | Mapping status |
| --- | ---: | --- |
| `Pos1_output/20260730_center_peak8_sample` | 2 `initial.csv` files | unknown because no config path was saved |
| `Pos1_output/20260730_center_peak8_ranked_sample` | 2 `initial.csv` files | unknown because no config path was saved |
| `Pos1_output/20260730_center_peak_threshold_f002` | 4 `initial.csv` files | unknown because no config path was saved |

They remain in place and are not renamed with a YAML version or a missing and extra score.

## Realtime update rule

1. Read the config path from `run.log`; do not infer it from an output folder name.
2. Preserve the original sequential version in the archived YAML filename.
3. Verify the archived copy with SHA256 before recording the mapping.
4. Record missing and extra only after a saved output has been evaluated against a named GT set and matching rule.
5. Keep an active output path unchanged until the main task no longer uses it.
