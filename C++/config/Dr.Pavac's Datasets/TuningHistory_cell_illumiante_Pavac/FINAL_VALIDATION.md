# Pavac Cell Lumen validation record

Updated: 2026-08-04

This file starts with the final August 4 Pos0/Pos1/Pos7/Pos8 result, then preserves the August 1, July 31, and July 29 milestones as historical evidence.

## Current August 4 accepted validation

### Scope and acceptance rule

The four Human directories contain 32 direct Pavac CSV files. Three are competing historical revisions of Pos8 frame 132; the explicit `latest-mtime` policy selects the newest 168-cell file. The final center validation therefore covers 30 current frames and 1,124 manual centers. Detection was completed before the selected manual CSV was read. No GT path, coordinate, count, or frame-specific exception was supplied to Cell Lumen.

Accepted evaluation rule: deterministic one-to-one maximum-cardinality/minimum-total-distance assignment, maximum distance 18 scaled pixels, manual and detector Z scale 4, and dense fraction 0. The minimum-distance objective changes only which valid pairs are reported; it does not change matched, missing, or unmatched counts.

| Scope | Frames | GT | Detections | Matched | Missing | Unmatched detections |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pos0 | 6 | 260 | 273 | 260 | 0 | 13 |
| Pos1 | 15 | 594 | 673 | 594 | 0 | 79 |
| Pos7 | 4 | 56 | 61 | 56 | 0 | 5 |
| Pos8 | 5 | 214 | 222 | 214 | 0 | 8 |
| **All current GT** | **30** | **1,124** | **1,229** | **1,124** | **0** | **105** |
| All current GT except unfinished Pos1 frame 149 | 29 | 849 | 892 | 849 | 0 | 43 |

The zero-missing statement is therefore `1,124/1,124 within 18 scaled pixels`; it must not be shortened into a claim of exact coordinate equality. Pos1 frame 149 is explicitly unfinished, so its 62 unmatched detections are not 62 proven false positives.

### Final entry-point YAML files and binary

| Dataset | Entry point | SHA256 |
| --- | --- | --- |
| Pos0 and Pos1 | `../Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml` | `841a1a4dcd80060f61ecd78049695722b92e812bc161b18db00d911977400f08` |
| Pos7 | `../Pos7/⚜️CellLuminate_GeneralizedRecallShape_08042026.0147.yaml` | `fba1d72f372d15adc300061092572f6fe84cd11f606302d068f1fe8994e9f576` |
| Pos8 | `../Pos8/⚜️CellLuminate_GeneralizedRecallShape_08042026.0147.yaml` | `b92da3d22b6a50b168558356e44640cf36bb1d9f681e2ab200826aed040b9fc3` |
| Tilted-shape audit | `ShapeAudit_20260801/PAVAC_v037_shape_stable_support_v021_long_axis_first_20260803.yaml` | `3bbc2dcff6cb4141d6d71fbdcf5f4bc0a6cebfe3babb01ca5fb2fa98bb7d9597` |

Final C++ executable SHA256:

`1626e46be0a89d3e5e1efd389f25463a2c9519da7c0e6ce43a54b2897f544751`

The Pos7 and Pos8 files are dataset-owned entry points. Each inherits only the frozen Pos1 detector and repeats every Pos7/Pos8 adaptation locally, so later tuning of one dataset cannot silently alter the other. Every newly introduced algorithm path is `false` by default in `ConfigTypes.hpp`; these YAML files explicitly opt in.

### Pos7 and Pos8 direct final regression

Direct output root:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/20260804_pos78_dataset_owned_yaml_direct_all9`

| Dataset | Frame | GT | Detections | Missing | Unmatched | Mean error | Maximum error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pos7 | 001 | 6 | 8 | 0 | 2 | 7.415 | 13.674 |
| Pos7 | 007 | 9 | 11 | 0 | 2 | 1.638 | 8.531 |
| Pos7 | 032 | 17 | 17 | 0 | 0 | 0.638 | 3.551 |
| Pos7 | 033 | 24 | 25 | 0 | 1 | 0.989 | 6.094 |
| Pos8 | 001 | 4 | 4 | 0 | 0 | 1.929 | 3.051 |
| Pos8 | 005 | 5 | 6 | 0 | 1 | 2.669 | 7.741 |
| Pos8 | 007 | 6 | 6 | 0 | 0 | 2.814 | 13.206 |
| Pos8 | 067 | 31 | 31 | 0 | 0 | 3.047 | 9.264 |
| Pos8 | 132 | 168 | 175 | 0 | 7 | 1.491 | 7.730 |

All nine CSV files are byte-identical to the independently selected v040 formal outputs. The latest Pos8 frame 132 reference is `132_168cells_pos8.csv`; older 169- and 170-cell revisions remain historical files and are not silently combined.

### Failure, recall, and density fixes

- Pos7 frame 3 and Pos8 frame 6 no longer terminate with code 6. A default-off empty-percentile fallback reuses the already computed seeded-watershed result only when every percentile branch is empty; normal successful frames do not enter it.
- A default-off Z-profile peak-pair rescue requires two balanced local maxima, slice separation, and valley prominence before it can add a nearby candidate. This recovered the close daughter cell in sparse Pos8 frame 5.
- The same rescue is disabled by measured full-image density in crowded frames. No frame number is encoded in the algorithm.
- The final connected-body merge distance is optionally tightened by measured signal density. Only the truly dense frame 132 crosses the configured image-density evidence gate in the nine-frame regression.

### Frozen Pos0/Pos1 and non-Pavac compatibility evidence

Current-binary direct regression root:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/20260804_legacy_pos0_pos1_current1626e46b_all21`

All 21 Pos0/Pos1 output CSV files are byte-identical to the accepted August 1 v019 baseline: 854/854 matched, 0 missing, 92 unmatched. A C. elegans t085 representative run is also byte-identical to its frozen 65-cell baseline. This is direct compatibility evidence, but it is not a full A549, Drosophila, or complete C. elegans regression.

### Tilted long ellipsoid result

The original failure had two layers. C++ required all three PCA axes to be stable, so a reliable long axis was discarded whenever the two nearly equivalent transverse axes swapped. Studio also divided only the C radius by the Z scale after preserving the physical-space rotation; anisotropic scaling and rotation do not commute.

The final default-off C++ mode accepts a stable, eigenvalue-separated long axis even when the transverse axes are ambiguous, replaces the two transverse radii by their volume-preserving geometric mean, and writes the existing Euler columns. On Pos7 frame 33, 21 of 25 detections carry non-zero rotations. For all 15 independently measured significantly elongated cells, the output long axis was accepted; absolute direction agreement with the voxel signal had median `0.997655` and minimum `0.938960`.

Studio now converts the complete physical ellipsoid covariance into raw voxel coordinates, eigendecomposes it, and reconstructs radii and an orthonormal right-handed rotation. Zero-angle or old eight-column CSV input stays on the exact legacy path. Five targeted import/geometry tests pass. A real Pos7 frame 33 import accepted all 25 ellipsoids, retained 21 non-zero rotations, preserved `z_scale=4`, and reconstructed physical covariance with maximum relative error `6.10e-08`. The larger headless Qt suite progressed through 46 passing tests but then blocked in a pre-existing modal/event-filter test, so a complete-suite pass is not claimed.

### Packaged application

Final application:

`/Users/wangyiding/CellUniverse/Cell_Genesis_Studio/Dist/Cell Genesis Studio.app`

The bundle is version `0.1.1` build `4`, passes `codesign --verify --deep --strict`, contains the corrected covariance conversion and six-decimal voxel calibration controls, and its packaged backend produced a 21-row, eight-column CSV exactly equal to the reference backend at zero absolute and relative tolerance. Code signing changes the helper Mach-O bytes, so the signed helper hash differs from the unsigned build hash; the backend equivalence test is the behavioral identity proof.

### Deliberately rejected center experiment

A crowded-frame anchor experiment was tested once on Pos8 frame 132. It moved the highlighted close-cell centers toward their initial watershed peaks but worsened global mean error and extra count. It was fully reverted; the final executable hash returned to the value above and frame 132 returned byte-for-byte to v040. No frame-specific center hack remains in source or YAML.

## Historical August 1 accepted validation

Standalone YAML:

`../Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

Archive copy:

`01_best_history/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

SHA256: `cd37fa3e82954bc7f0bc498f56a0a0675513134097a039b30029baced33598d2`

The file has no `base_config` and is recursively equal to the tested v019 chain. The full regression logs directly name the v019 overlay chain; the standalone file was flattened afterward and checked for parsed field equality. This distinction is preserved to avoid overstating the evidence.

Actual output:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/⚜️20260801_v037_shape_v019_mutual_density_transfer_all21_GT854_Miss0_Extra92`

Accepted evaluation rule: one to one assignment, 18 scaled pixels, Z scale 4, dense fraction 0. GT was read only by the post run evaluator.

| Scope | Frames | GT | Detections | Matched | Missing | Unmatched detections |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pos0 | 6 | 260 | 273 | 260 | 0 | 13 |
| Pos1 | 15 | 594 | 673 | 594 | 0 | 79 |
| **Combined** | **21** | **854** | **946** | **854** | **0** | **92** |
| Combined without unfinished Pos1 frame 149 | 20 | 579 | 609 | 579 | 0 | 30 |

Pos0 frame results:

| Frame | GT | Detections | Matched | Missing | Unmatched | Mean error | Maximum error |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 001 | 6 | 7 | 6 | 0 | 1 | 4.548 | 9.686 |
| 020 | 10 | 12 | 10 | 0 | 2 | 2.057 | 4.973 |
| 035 | 17 | 20 | 17 | 0 | 3 | 2.256 | 4.925 |
| 070 | 49 | 52 | 49 | 0 | 3 | 1.960 | 15.470 |
| 086 | 80 | 82 | 80 | 0 | 2 | 1.818 | 13.682 |
| 107 | 98 | 100 | 98 | 0 | 2 | 1.604 | 8.453 |

Pos1 frame results:

| Frame | GT | Detections | Matched | Missing | Unmatched |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 001 | 9 | 9 | 9 | 0 | 0 |
| 002 | 10 | 12 | 10 | 0 | 2 |
| 003 | 10 | 12 | 10 | 0 | 2 |
| 004 | 11 | 12 | 11 | 0 | 1 |
| 010 | 11 | 13 | 11 | 0 | 2 |
| 011 | 11 | 13 | 11 | 0 | 2 |
| 013 | 15 | 18 | 15 | 0 | 3 |
| 025 | 18 | 19 | 18 | 0 | 1 |
| 030 | 26 | 28 | 26 | 0 | 2 |
| 035 | 27 | 29 | 27 | 0 | 2 |
| 040 | 29 | 29 | 29 | 0 | 0 |
| 050 | 44 | 44 | 44 | 0 | 0 |
| 055 | 48 | 48 | 48 | 0 | 0 |
| 057 | 50 | 50 | 50 | 0 | 0 |
| 149 | 275 | 337 | 275 | 0 | 62 |

Frame 149 uses the explicitly unfinished `149_Yiding_Unfinished_07292026.2240.csv`. Its 62 unmatched detections are recorded but are not 62 proven false cells.

For transparency, the older strict rule of 12 scaled pixels, Z scale 4, and dense fraction 0.45 gives 3 Pos0 missing and 21 Pos1 missing on these same saved detections. The zero missing acceptance result therefore must always be stated together with the 18 pixel rule.

### Current conservative shape validation

On 22 high confidence manually resized targets, v019 has median A/B/C output to GT ratios of 1.344/1.211/0.758, volume ratio 1.087, and RMS log axis error 0.317. The previous best available output measured 1.657/1.509/0.974, volume 2.596, and RMS 0.443. XY and total volume improved substantially; the C radius still tends to be too small, especially on Pos0 frame 107.

Full PCA v020 was not selected. It accepted PCA for only 20 of 82 frame 86 detections and only 1 of the 16 trusted frame 86 shape targets. Its center result stayed at 80 matched, 0 missing, and 2 unmatched, but axis error did not improve.

### Final switch off compatibility check

After the final rotation aware code patch, the current source was rebuilt successfully and the v019 setup was rerun with full PCA disabled on Pos0 frames 1 and 86. Both CSV files remained byte identical to their saved pre-patch references:

```text
frame 1  fd5dd83c256499db02e78e197f498fddc5f2aa9bb9c96e6fad81116376540bac
frame 86 c8effbab08074b767ee9bbf5c8bba40e531b75a4637ba6ca516e7df17fdb00ac
```

This proves the final rotation path remains inactive on these two representative outputs when PCA is off. It is not a complete C. elegans, A549, or Drosophila regression.

## Historical July 31 final standalone validation

Final independent YAML:

`01_best_history/🟣POS1_best_20260731.0218.yaml`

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

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/🟣20260731_final_standalone_v142_regression_GT319_Miss0_Extra7/VALIDATION.txt`

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos0_output/🟣20260731_final_standalone_v142_regression_GT82_Miss0_Extra3/VALIDATION.txt`

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/🟣20260731_final_standalone_v142_f149_GT275_Miss0_Extra62/VALIDATION.txt`

The frame 149 reference is `../Human/149_Yiding_Unfinished_07292026.2240.csv`. Its 62 unmatched detections are retained for traceability, but they are not treated as proven false cells because the manual frame 149 annotation is explicitly unfinished. The manual CSV files were read only after Cell Lumen finished and were never supplied to the detector.

The final frame 25 output contains 18 detections for 18 annotated centers with 0 missing and 0 extra. Changing the centroid component threshold from `v141` to `v142` reduced its mean center error from 3.255 to 2.422 scaled pixels and its maximum center error from 9.934 to 5.781 without changing recall or extra count.

## Historical July 29 files

Final standalone YAML:

`01_best_history/🟣POS1_best_20260729.2224.yaml`

Frame 149 output:

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Pos1_output/🟣20260729_frame149_final_best_2224_GT275_Miss0_Extra62`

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
