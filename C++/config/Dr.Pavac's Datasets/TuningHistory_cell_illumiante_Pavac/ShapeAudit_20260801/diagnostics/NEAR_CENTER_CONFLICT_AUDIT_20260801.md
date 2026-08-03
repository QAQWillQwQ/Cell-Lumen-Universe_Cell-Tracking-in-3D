# Near center conflict audit for Pavac shape fitting

## Scope and anti cheating boundary

- The detector produced these outputs before this audit. Manual coordinates were never passed into Cell Lumen.
- GT is loaded only after detection to classify conflicts and to test whether deleting one output would break accepted coverage.
- Matching uses an 18 scaled pixel one to one threshold, Z scale 4, and dense fraction 0.
- Pair geometry uses `normalized separation = center distance / (directional radius A + directional radius B)`. The reported overlap is `1 - normalized separation`. This audit contains every f149 v015 pair above 30% overlap.

## Result

- f149 v015 contains 356 detections versus 275 GT centers. The accepted result is 275 matched, 0 missing, and 81 extra.
- The audit found 70 overlap pairs involving 121 unique detections.

| Post hoc class | Count |
|---|---:|
| Both detections match different GT rows | 20 |
| One matched and one extra | 39 |
| Both extra | 11 |

66 of 70 pairs share the same nearest GT within 18 scaled pixels. Most therefore cluster around one annotated light body. However, the 20 pairs assigned to two different GT rows mean overlap alone cannot safely trigger a merge.

## Test of the weak support idea

For the 39 one matched plus one extra pairs, the extra is not consistently weaker:

| Evidence | Extra lower | Extra higher | Median extra divided by matched | Range |
|---|---:|---:|---:|---:|
| meanI | 20 | 19 | 0.999 | 0.676 to 1.482 |
| top10MinusShell | 16 | 23 | 1.006 | 0.595 to 1.375 |
| support voxels | 19 | 20 | 1.097 | 0.336 to 6.683 |

Mean intensity and top10 minus shell are nearly tied because two close candidates sample the same light body. Support voxel count is also split almost exactly in half, so smaller support does not identify the extra.

8 of the 121 involved detections are individually essential for keeping all 275 accepted matches. Pair deletion patterns are NN=65, NE=1, EN=0, and EE=4; E means deleting that output alone creates a missing GT.

Conclusion: deleting, merging, or strongly shrinking the weaker support side is not safe as a general rule. A center preserving shape partition may still be safe if independent peak and valley evidence assigns image support to each center.

## Maximum conflict: cell 350 and cell 351

| Field | cell 350 | cell 351 |
|---|---:|---:|
| Assigned GT | SPIMA_t149_cell_197 | extra |
| Nearest GT distance | 4.859 | 4.499 |
| meanI | 154.318 | 152.959 |
| top10 minus shell | 224.202 | 224.499 |
| support voxels | 49 | 130 |
| essential if removed alone | no | no |

Center distance is 0.419, normalized separation is 0.049, and overlap is 0.951. Signal strength is almost identical, while support is 49 versus 130. The lower support side is the currently matched center, not the extra. Either one can replace the other for this GT, so this particular pair can be merged near their midpoint without adding a miss, but the support ordering cannot be generalized.

## Conflicts touching the nine f149 secondary GT rows

| Pair | Overlap | Assignment | Secondary GT | Assigned GT A and B | Support A and B |
|---|---:|---|---|---|---:|
| 352 / 353 | 0.804 | both_matched_distinct_gt | M021 | M021 / M045 | 156 / 131 |
| 195 / 202 | 0.764 | both_extra | M038 | extra / extra | 30 / 61 |
| 188 / 195 | 0.603 | one_matched_one_extra | M038 | M038 / extra | 73 / 30 |
| 188 / 202 | 0.550 | one_matched_one_extra | M038 | M038 / extra | 73 / 61 |
| 105 / 108 | 0.497 | one_matched_one_extra | M082 | M082 / extra | 336 / 199 |
| 275 / 281 | 0.476 | one_matched_one_extra | M018 | M018 / extra | 227 / 159 |
| 211 / 226 | 0.411 | one_matched_one_extra | M025 | M025 / extra | 133 / 279 |
| 189 / 195 | 0.395 | both_extra | M038 | extra / extra | 112 / 30 |
| 189 / 202 | 0.373 | both_extra | M038 | extra / extra | 112 / 61 |
| 201 / 211 | 0.311 | both_matched_distinct_gt | M025 | M026 / M025 | 244 / 133 |

10 overlap relations touch the nine secondary targets. M038 appears in five pair relations, so its bad shape is a multi candidate ownership problem. M018, M021, M025, and M082 also occur in conflicts. M057, M064, M094, and M110 are not in any pair above 30% overlap.

## Conflicts containing an essential center

| Pair | Overlap | Assigned GT A and B | Essential A and B | Support A and B |
|---|---:|---|---|---:|
| 227 / 230 | 0.568 | M009 / M037 | yes / yes | 107 / 146 |
| 336 / 340 | 0.479 | SPIMA_t149_cell_194 / M002 | yes / yes | 263 / 623 |
| 219 / 222 | 0.409 | extra / M050 | no / yes | 97 / 82 |
| 154 / 159 | 0.370 | SPIMA_t149_cell_093 / M070 | yes / yes | 204 / 0 |
| 146 / 154 | 0.361 | SPIMA_t149_cell_090 / SPIMA_t149_cell_093 | yes / yes | 293 / 204 |

Cell 159 is an important counterexample: it is essential for the accepted zero miss result even though stable support used legacy fallback and reports zero support voxels.

## f86 v007 cell 022 and cell 023

| Cell | Assigned GT | Assigned distance | Nearest GT | meanI | top10 minus shell | Support |
|---|---|---:|---|---:|---:|---:|
| SPIMA_t086_cell_022 | SPIMA_t086_cell_019 | 1.978 | SPIMA_t086_cell_019 at 1.978 | 154.108 | 358.236 | 1221 |
| SPIMA_t086_cell_023 | M003 | 9.967 | SPIMA_t086_cell_019 at 3.570 | 158.689 | 358.405 | 770 |

The pair is only 1.976 scaled pixels apart, normalized separation is 0.113, and overlap is 0.887. The one to one matcher assigns cell 022 to GT cell 019 and cell 023 to M003, yet both output centers are nearest to GT cell 019. Cell 023 is 9.967 pixels from M003 and counts as a match only because the acceptance threshold is 18 pixels. Evidence similarity ratios are meanI 0.971, top10 minus shell 1.000, and support 0.631.

Merging the lower support cell 023 would make M003 missing under the current metric. This pair needs center separation or ownership refinement before shape fitting; support based deletion is unsafe.

## Safe GT independent treatment

1. Do not delete a center solely because support voxels, meanI, or top10 minus shell is smaller.
2. Keep centers while partitioning shared connected support by independent local peaks and an intervening valley, then fit each owned component.
3. Allow a true merge only when the pair belongs to the same peak basin, has no independent peak, has no dark valley, and a replacement center preserves the detector candidate coverage graph without using GT.
4. Keep this behavior behind a YAML switch that defaults to false until cross frame zero miss regression passes.

## Artifacts

- Full 70 pair CSV: `/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/ShapeAudit_20260801/diagnostics/NEAR_CENTER_CONFLICT_AUDIT_F149_V015_20260801.csv`
- Focused f86 pair CSV: `/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/ShapeAudit_20260801/diagnostics/NEAR_CENTER_CONFLICT_F86_V007_PAIR_20260801.csv`
