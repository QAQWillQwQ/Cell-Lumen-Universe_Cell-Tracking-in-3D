# Region based Hayes tracking

`../hayes_region_runtime.py` is a source-controlled sequence entry point in the
CellUniverse C++ repository. It calls the pinned native C++ Cell Lumen executable
and runs the tracking stage in Python. It does not translate tracking into C++ or
alter the native detector. The historical `hayes_demo_runtime.py` is unchanged,
so its old YAML hash bindings remain valid.

## Actual method

1. The runner derives a separate brightness-only configuration from its pinned
   G2 YAML. Every `neuralController.enabled` becomes false. Manual initial priors
   are cleared. **This pipeline does not run the G2 neural network.**
2. Native CSV ellipsoids are read using verified log calibration. Centers and
   full shape tensors are converted into raw XYZ voxel coordinates; physical
   distance calculations use the configured XYZ spacing.
3. Original distance-based candidates remain. Each native candidate can also
   compete for its nearest previous parent, including exact ties. This is a
   proposal route, not a mandatory parent-child connection.
4. `regions.py` partitions the entire local 3D image volume using smoothed
   regional maxima and watershed. It accumulates shared voxel faces of curved
   3D interfaces, rather than examining just a line or a chosen plane.
5. `proposals.py` offers adjacent regions as two bodies and a competing single
   body. One region may also consume several native detections. The region
   graph proposes alternatives; a dark valley does not automatically accept a
   division. Gaussian sigma is one quarter of the parent equivalent radius.
   Equal initial daughter volumes, ROI extent, finite perturbation steps and
   nearest ellipsoid region ownership remain explicit modeling assumptions.
6. The existing fitted foreground/background residual, motion, volume and
   extra-body costs evaluate every alternative. Translation, axis scaling and
   rotation are explored; finalists are scored over the full common ROI.
7. `assignment.py` jointly selects alternatives while consuming each parent and
   native candidate exactly once. Lazy MILP constraints exclude simultaneous
   bodies when either center is inside or on the other's ellipsoid. Internal
   conflicts within a two-body option are also excluded. Surface overlap alone
   is allowed. Solver timeout or infeasibility fails explicitly; it does not
   silently delete detections or return an incomplete assignment.

Ellipsoids are approximations, not exact biological masks. The initial frame
uses native detections directly. Each later frame is assigned separately; this
is not backward optimization across a temporal window. Every candidate still
needs ownership: an incomplete alternative set can force false births or
divisions. In the development extension, frame 19 exposes this limitation.

## Reproducible invocation

Use a Python environment containing compatible NumPy, SciPy (with `milp`),
scikit-image, tifffile and PyYAML. The bound native binary currently targets
macOS; this validation does not establish Windows native compatibility.

```sh
python C++/scripts/hayes_region_runtime.py --config PRESET.yaml --validate-only
python C++/scripts/hayes_region_runtime.py --config PRESET.yaml \
  --input-dir TIFF_DIRECTORY --start 1 --end 15 --output NEW_RUN
```

The YAML pins the CLI, each helper, native executable and source configuration.
It uses `celluniverse://` paths rooted at the C++ installation, independently of
the YAML's filename or directory. Set `--cpp-root` or
`CELLUNIVERSE_CPP_ROOT` when discovery is insufficient. Source Studio can select
this sequence YAML; an already installed app needs these sources bundled or an
explicit matching resource installation before it can run the new version.

Full perturbation recording is the default. `--trace-level decisions` executes
the same trials but omits individual perturb events and repeated solver data;
the complete solver evidence remains in `lineage.json`, and execution counts
are recorded. This compact mode is not a full animation of all perturbations.
Neither mode reads GT. Each completed run seals manifest, lineage and events.

## Validation

```sh
python -m unittest discover -s C++/scripts/tests -p 'test_hayes*.py'
python -m unittest discover -s C++/tests -p 'test_hayes*.py'
python C++/scripts/verify_hayes_regression.py \
  --reference SEALED_REFERENCE --new NEW_RUN --output comparison.json
python C++/scripts/evaluate_hayes_demo.py \
  --lineage NEW_RUN/lineage.json --gt LINEAGE_GT.csv --output EVALUATION_DIR \
  --expected-prediction-sha256 SEALED_LINEAGE_HASH \
  --native-manifest NEW_RUN/manifest.json
```

Regression comparison checks immutable evidence, native inputs, identities,
source ownership, chosen alternatives, lineage and complete geometry. Numerical
tolerance is absolute 1e-9. Wall-clock solver timings are not compared.

The original development result on Pos1 f1-15 was 172 known observations matched,
zero missing and extra, 143 scorable edges correct and six binary divisions
correct under GT ellipsoid, fixed-distance and neighbor-distance matching.
Five Unknown observations were excluded; 18 edges were unscorable and seven
Unknown edges excluded. This sequence was used for method development. It does
not prove full surface accuracy or independent generalization. Consult the
source integration validation receipts for the outcome of the new execution,
rather than assuming that source migration alone reproduces the result.

## Optional 3D basin hierarchy experiment, 2026-10-24

The new `hierarchy.py` module supplements existing proposals with connected
unions of more than two native candidate groups. It processes all watershed
saddle levels, merging equal levels together so edge iteration order cannot
invent intermediate groups. Each new union supplies a moment seed and a moved
parent seed. Residual pulling and joint assignment still decide whether to use
it. There is no valley depth acceptance threshold or candidate count cap.
The hierarchy is a structured proposal family, not exhaustive connected subset
enumeration or proof that a basin union is one biological cell.

A full sequential Pos1 f1-26 experiment using verified native brightness
captures matched 361 known GT observations with zero missing and extra under
all three center criteria. Five Unknown observations were excluded. All eight
CSV division events matched; one additional f16-to-f17 division conflicts with
the CSV, and the user reports that annotation link may be missing. Do not call
that discrepancy a confirmed biological false division. The original CSV was
not edited. No neural training or neural inference was used.

This module is bound to `../hayes_hierarchy_runtime.py` and
`../../config/Yaml_Cell_Illuminate/Cell_illuminate_BasinHierarchyLineage_20261024.1935.yaml`.
A fresh native detection run through that entry reproduced all 26 frames:
identities, candidate ownership, chosen hypotheses, centers, full tensors and
lineage matched the sealed experiment. All three center criteria again gave
361 matched, zero missing and extra. Historical pinned helpers and entries
remain unchanged. The separate entry preserves those historical hash bindings.
Source Studio routing and a real detection also passed with an unrelated,
renamed YAML. This does not update or verify the installed Studio app.
The 62 algorithm and regression tests passed using the documented unittest
commands. The original experiment and subsequent integration evidence are
recorded separately in `../validation/hayes_hierarchy_20261024/`.

The rejected predecessor consumed native candidates merely because their
centers fell inside a fitted ellipsoid. It fixed f19 but introduced later
missing cells; that rule is not part of this module. Shape quality remains
incomplete: even the successful center result includes a matched predicted
ellipsoid about 3.99 times the GT volume. Pos1 is a development sequence and does
not establish Pos0-8 generalization.

A posthoc shape audit estimates ellipsoid IoU using 65,536 Sobol points in each
joint bounding box. Across 359 GT observations matched by both methods, median
native IoU was 0.548 and final IoU 0.666. This is approximate ellipsoid agreement,
not accuracy against biological voxel masks. Individual shapes regressed;
final volumes ranged from 0.179 to 3.987 times GT across all 361 known matches.
In three audited shape extremes (f16, f23, f25), substituting GT geometry after
inference raised the full ROI score, mainly through the residual term. The
reconstructed selected scores matched their recorded values within 1e-9.
This implicates the fitted constant foreground/background image model in those
examples; broader causality and a replacement objective remain unverified.
No GT geometry was used in inference, and no parameter was tuned by this audit.

## Pos4 check without parameter changes

The same hierarchy preset was tested on Pos4 f1-10, alongside the unchanged
production G2 model. Pos4 is absent from G2's training frame keys; neither arm
was tuned on these ten frames. The 96 known GT observations contain no Unknown
objects. These are independent frame annotations, so lineage is not scored.

| Method | GT ellipsoid missing, extra | Fixed 18 missing, extra | Neighbor missing, extra |
| --- | --- | --- | --- |
| Production G2 | 17, 12 | 12, 7 | 13, 8 |
| Basin hierarchy, ML disabled | 15, 7 | 13, 5 | 17, 9 |

Both fail the zero missing requirement. G2 executed the model on nine frames;
f9 abstained because a frame feature was outside training bounds and returned
the native baseline. Of its 13 neighbor misses, four had a matched native
candidate rejected by ML, five lost their native match during grouping or
movement, and four already lacked a native one-to-one match. The same metric
also shows three previously unmatched GT observations recovered by G2.

The retained candidate pool covers 96 observations under GT ellipsoid and fixed
distance criteria, and 95 under neighbor distance. This is a posthoc diagnostic
upper bound containing background candidates, not a usable segmentation. The
old 2048 ledger cap remains in G2. These results contradict a generalization
claim based only on Pos1. Full evidence and raw/model/GT bindings are recorded
in `../validation/pavac_pos4_20261024/receipt.json`; no model, parameter or
production algorithm was changed by this comparison.

### Optional ML geometry experiment

A separate Pos4 experiment keeps native and hierarchy proposals, then offers
frozen G2 geometries as additional single and pair hypotheses. ML cannot delete
the original proposals. Each ML group may be used at most once, while original
native candidates retain their existing assignment constraints. Image costs,
penalties and ROI settings were unchanged. The first frame still uses native
initialization. This is an experimental integration, not a stable YAML release.

| Method | GT ellipsoid missing, extra | Fixed 18 missing, extra | Neighbor missing, extra |
| --- | --- | --- | --- |
| Optional ML geometry | 7, 11 | 2, 6 | 6, 10 |

Across 96 known observations, neighbor matching recovers 13 observations lost
by the hierarchy arm but loses two it previously matched. Those two losses are
f3 M006 and f4 selected_candidate_517. This improves recall but fails zero
missing. The unchanged G2 checkpoint supplies 31 selected optional hypotheses
across eight frames; f9 has no ML proposals because G2 abstained. No training
was performed. Six focused proposal and assignment tests passed.

A frozen assignment audit reproduced the original decisions for f3, f4 and f6.
Removing only ellipsoid containment exclusions did not reduce neighbor misses
in f3 or f6; f4 improved from two misses to one but its fixed distance result
worsened. The relaxed outputs have geometric conflicts, so this diagnostic is
not a proposed production fix. Correctly placed alternatives can lose through
shared candidate ownership and inaccurate fitted ellipsoids, not just ML
rejection. Pos4 already informed this method design; it is not a blind test.
See `../validation/pavac_pos4_20261024/optional_ml_receipt.json` for sealed
outputs, all three metric definitions, code hashes and remaining limitations.

### Completed Pos1 regression and updated annotations, 2026-10-25

The optional ML experiment completed f1-26. Against the frozen 10242026.1821
GT, it matched 361 known observations with zero misses and three extras under
fixed and neighbor distance matching; GT ellipsoid matching gave 360 matches,
one miss and four extras. Extras occur at f2, f15 and f16; the stricter center
criterion also flags f22. This experiment is not promoted to a stable preset.
G2 training includes f1-15, f25 and f26, so this is not independent validation.

All 25 frozen transition assignments were reconstructed exactly. Removing only
ML proposal options, with history and evaluated geometries unchanged, removed
the f2 extra under neighbor matching; f15 and f16 remained. The extra bodies
were selected native hypotheses, so direct ML geometry is not their sole cause.
A joint f2 image comparison on the same 25,333 voxels still favored the wrong
three-body scene over the two-body scene, even with separate fitted foreground
brightnesses. This diagnostic changes no predictions and establishes no new
general solution.

The newer 10252026.0115 CSV was also scored against both unchanged sealed runs
over f1-26. Center totals stayed unchanged. The brightness run now has 339
matching edges and nine unscorable edges. Its two extra division edges and one
missing continuation still concern the reported f16-to-f17 annotation conflict.
Neither full lineage correctness nor exact shape accuracy is established.
The user's newly authorized f1-32 scope is a separate evaluation, not covered
by these 26-frame results. Compact provenance and metrics are in
`../validation/optional_ml_pos1_20261025/receipt.json`.


## Pos1 extension through frame 32, 2026-10-25

The unchanged brightness hierarchy completed f1-32 against GT
`pos1_Lineage_10252026.0115.csv`. The first 26 frames exactly reproduce the
previous sealed cells, full tensors, identities and lineage. Across 515 known
observations, GT ellipsoid and fixed-distance matching give 514 matched, 1
missing and 0 extra. Neighbor-distance matching gives 513 matched, 2 missing
and 1 extra. All center errors occur at f27. Five Unknown observations are
excluded. Literal CSV division scoring is 15 TP, 3 FP and 2 FN; one FP is the
previously reported omitted f17 annotation. Ten graph edges are unscorable.
This is not a successful full 32-frame result or a generalization claim.

At f27, parent 00019 has a lower pixel residual for a two-body alternative
(0.502457 versus 0.504987), but the fixed 0.03 extra-body penalty reverses the
final score. Neither proposed fitted pair matches both daughter centers under
the neighbor criterion. Parent 00014 has two locally correct pairs, but loses
candidate ownership to a neighboring parent's division. Neither failure has
been fixed by this audit. No parameter was changed to fit these cases.

Using the latest GT, the f25 cell 00008 has 0.249 times GT volume yet residual
0.320631 versus 0.588269 for GT shape at the same predicted center. The earlier
0.179 volume ratio and 0.665579 counterfactual residual used the older GT.
At f16 and f23, the same image model favors oversized shapes. Reconstructed
counterfactual scores are diagnostic, not inference outputs.

Observed tracking time on this Mac for f26-32 was 44.7-76.4 seconds per frame,
with median 62.5 seconds and 2.54 seconds per previous parent on average. These
intervals include image loading, all candidate pulling and joint assignment,
but exclude native detection. A separate identical native f27 rerun took 9.74
seconds. This is a measurement with concurrent diagnostics, not an optimized
benchmark or a speed guarantee. Receipts and exact experiment paths are in
`../validation/pos1_f1_32_20261025/receipt.json`.

The frozen G2 missing-cell audit against the latest GT found seven missing
observations (f4, f5, f8, f10, f13, f15, f19) under neighbor-distance matching.
Each neighborhood contained candidates, but all their selection logits were
nonpositive and therefore rejected before grouping. This identifies the loss
stage; it does not establish that every nearby candidate is a valid cell or
that making all logits positive would improve detection. No retraining or
threshold adjustment was performed. See
`../validation/optional_ml_pos1_20261025/missing_audit_receipt.json`.
