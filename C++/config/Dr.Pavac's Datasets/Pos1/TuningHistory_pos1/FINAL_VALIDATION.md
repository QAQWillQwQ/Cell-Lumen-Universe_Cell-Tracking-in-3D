# Pavac Pos1 validation record

This file preserves the July 29 `POS1_best_20260729.2224.yaml` milestone and its shape audit, followed by the evidence for the selected July 31 result. The current independent result is `POS1_best_20260731.0218.yaml`. Its complete Pos1 and Pos0 center results are recorded below, in `06_live_tests/README.md`, and in `RESULTS_INDEX.csv`.

## Current July 31 final standalone validation

Final independent YAML:

`../POS1_best_20260731.0218.yaml`

SHA256:

`d76097488586e1cf4817df84de7e8951f0e38e7df17c4f8bb6146383ff3d79a6`

The file has no `base_config` entry. Its parsed configuration is exactly equal to the recursively resolved `06_live_tests/POS1_v142_connected_body_centroid_ratio050_20260731.yaml` chain. The detector logs below directly name the independent YAML rather than an overlay.

| Scope | Direct run logs | GT | Detections | Matched | Missing | Extra | Evaluation rule |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Pos1 early and middle, 14 frames | 14 | 319 | 326 | 319 | 0 | 7 | threshold 12, Z scale 4, dense fraction 0.45 |
| Pos0, 4 frames | 4 | 82 | 85 | 82 | 0 | 3 | threshold 12, Z scale 4, dense fraction 0.45 |
| Pos1 frame 149 | 1 | 275 | 337 | 275 | 0 | 62 | threshold 18, Z scale 4, dense fraction 0 |
| **All annotated centers** | **19** | **676** | **748** | **676** | **0** | **72** | scope-specific rules above |

Saved validation evidence:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/20260731_final_standalone_v142_regression/VALIDATION.txt`

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos0_output/20260731_final_standalone_v142_regression/VALIDATION.txt`

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/20260731_final_standalone_v142_f149/VALIDATION.txt`

The frame 149 reference is `../Human/149_Yiding_Unfinished_07292026.2240.csv`. Its 62 unmatched detections are retained for traceability, but they are not treated as proven false cells because the manual frame 149 annotation is explicitly unfinished. The manual CSV files were read only after Cell Lumen finished and were never supplied to the detector.

The final frame 25 output contains 18 detections for 18 annotated centers with 0 missing and 0 extra. Changing the centroid component threshold from `v141` to `v142` reduced its mean center error from 3.255 to 2.422 scaled pixels and its maximum center error from 9.934 to 5.781 without changing recall or extra count.

## Historical July 29 files

Final standalone YAML:

`../POS1_best_20260729.2224.yaml`

Frame 149 output:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/20260729_frame149_final_best_2224`

The same folder contains `149_final_validation_montage.png`, which shows XY, XZ, and YZ maximum projections for the real signal, synthetic ellipsoids, and their overlay.

The final YAML has no `base_config` entry and can be called by itself.

## Frame 149 center result

Reference: `../Human/149_Yiding_07292026.2240.csv`, 275 active centers.

| Matching rule | Detections | Matched | Missing | Extra | Mean center error | Maximum center error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 18 scaled pixels, Z scale 4 | 337 | 275 | 0 | 62 | 4.187 | 17.848 |
| 10 scaled pixels, Z scale 4 | 337 | 271 | 4 | 66 | not used for acceptance | not used for acceptance |

The four centers outside the stricter 10 pixel rule are M050, M098, M122, and M125. They are still recovered within the accepted 18 pixel rule.

The Cell Lumen command did not receive the manual reference path. The reference was read only by the separate evaluation step after detection finished.

## Frame 149 shape and overlap audit

| Check | Result |
| --- | ---: |
| Median physical radii | 0.978 × 1.001 × 0.853 micrometers |
| Median ellipsoid volume | 3.563 cubic micrometers |
| Pairs with at least 20 percent overlap | 18 |
| Pairs with at least 30 percent overlap | 7 |
| Pairs with at least 50 percent overlap | 0 |
| One way center containment | 4 |
| Mutual center containment | 0 |

The earlier 82.8 percent duplicate overlap was removed. The largest remaining estimated overlap is 40 percent and involves a matched center with an unmatched extra center. The final recall first configuration keeps these uncertain extras instead of risking another missing real cell.

## Early and middle annotated frame regression

Evaluation uses the same 12 scaled pixel center rule as the archived baseline comparison.

| Frame | Detections | Reference centers | Matched | Missing | Extra |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 001 | 9 | 9 | 9 | 0 | 0 |
| 002 | 12 | 10 | 10 | 0 | 2 |
| 003 | 10 | 10 | 10 | 0 | 0 |
| 004 | 10 | 11 | 10 | 1 | 0 |
| 010 | 15 | 11 | 11 | 0 | 4 |
| 011 | 12 | 11 | 11 | 0 | 1 |
| 013 | 15 | 15 | 15 | 0 | 0 |
| 025 | 21 | 18 | 18 | 0 | 3 |
| 030 | 27 | 26 | 26 | 0 | 1 |
| 035 | 28 | 27 | 27 | 0 | 1 |
| 040 | 30 | 29 | 29 | 0 | 1 |
| 050 | 42 | 44 | 41 | 3 | 1 |
| 055 | 48 | 48 | 48 | 0 | 0 |
| 057 | 51 | 50 | 50 | 0 | 1 |
| **Total** | **330** | **319** | **315** | **4** | **15** |

The total center outcome is identical to `POS1_best_20260728.0705.yaml`. Frames 001 through 050 also produced byte identical CSV files compared with the archived baseline runs. Frames 055 and 057 selected the sparse profile with density blend 0 and retained equal or better reference center results.

## Default behavior regression

The updated binary was run on frame 149 with the previous `POS1_best_20260728.0705.yaml`. It produced 200 centers and the same output CSV SHA256 value as the old binary:

`7054fa80cc63bc508c421ccca1c616a81b6ab1c8b2724d3c83cc07c9d595d6e8`

This confirms that the new late density behavior remains disabled unless a YAML explicitly enables it.

Final standalone YAML SHA256:

`deb8cddb63a5154459c8bcacf5ab25d1c08a72216ed5fdfaa0347e7d72bfc191`

Final frame 149 detection CSV SHA256:

`be80ddef5adf53f84410096be27da38a7420b0995bf4a706108a7d00b5902b85`
