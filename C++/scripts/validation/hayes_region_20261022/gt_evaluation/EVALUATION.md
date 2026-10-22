# Hayes demo evaluation

This report evaluates the completed predictions against manual GT after inference. It is not the official CTC TRA metric, and a center inside a GT ellipsoid does not establish accurate 3D shape.

Frames: 1 through 15. Prediction SHA256: `2faee914eb34c46c7b815d3722518266074133db07e4ec528c7bcea47ec7959a`.

| Criterion | Matched | Missing | Extra | Edge TP | Edge FP | Edge FN | Division TP | Division FP | Division FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gt_ellipsoid | 172 | 0 | 0 | 143 | 0 | 0 | 6 | 0 | 0 |
| fixed18 | 172 | 0 | 0 | 143 | 0 | 0 | 6 | 0 | 0 |
| neighbor | 172 | 0 | 0 | 143 | 0 | 0 | 6 | 0 | 0 |

## Native brightness comparison

These are the exact image-only native detections consumed by this run, using identical GT and matching. There is no baseline lineage claim.

| Criterion | Brightness missing | Brightness extra | Hayes missing | Hayes extra |
| --- | ---: | ---: | ---: | ---: |
| gt_ellipsoid | 2 | 38 | 0 | 0 |
| fixed18 | 0 | 36 | 0 | 0 |
| neighbor | 1 | 37 | 0 | 0 |

Distances use `(x,y,4*z_raw)` in XY pixel units, not micrometers. Fixed distance gate is 18. Neighbor gate is `min(18,0.45*nearest known GT center distance)`. Matching first maximizes one-to-one match count, then minimizes total center distance. Unknown GT rows are excluded per observation; only otherwise unmatched predictions inside those Unknown ellipsoids are ignored.

Lineage uses explicit persistent GT nodeId for continuation and birth parentId for division. A correct division event requires the mother and both daughters, at the exact annotated adjacent frames, and the correct event kind. Missing detection endpoints remain missed GT edges and missed divisions. Predicted edges with unmatched endpoints count as false unless that endpoint is explicitly ignored as Unknown.

The GT contains unresolved identity gaps: a predicted connection between a GT source with no annotated successor and a GT target with no annotated predecessor cannot be verified. These links are reported separately and excluded from precision; they are not automatically treated as correct. An edge conflicting with an explicitly annotated successor or predecessor is false. Row-level Unknown labels are not propagated along tracks.

| Criterion | Unscorable identity links | Ignored Unknown links | Unscorable binary events |
| --- | ---: | ---: | ---: |
| gt_ellipsoid | 18 | 7 | 0 |
| fixed18 | 18 | 7 | 0 |
| neighbor | 18 | 7 | 0 |

## Scope

Pos1 f1-15 development sequence used for method development, not held out. Fresh native Cell Lumen brightness detection with all ML controllers disabled; all tracking rerun. GT read only after sealed inference. Unknown observations excluded. Center and lineage matching do not establish exact 3D surface accuracy.

## Evidence

- Prediction: `/Volumes/T9/🦠Cell Universe/🟣Output/hayes_source_integration_20261022/pos1_f1_15_fresh/lineage.json`
- GT: `/Users/wangyiding/CellUniverse/C++/config/Cell_Datasets_Ground_Truth/Dr.Pavac's Datasets/Pos1/Human_Annotation/🎞️f1~15✅pos1_Lineage.csv`
- GT SHA256: `c53ebf604986b728939d2cec3ae607a02e59ea8af40ec69010188824729a2893`
- Evaluation code SHA256: `c30b98396063204afc0f8491b3c67efc06db866360c64ebd5eb770900fd2940e`
- Per-frame pairs, unmatched objects, missed edges, false edges and binary events are in `evaluation.json`.
