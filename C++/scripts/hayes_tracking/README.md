# Region based Hayes tracking

This document keeps earlier method stages and their validation history. The
latest opt-in temporal workflow is described in **Portable temporal entry
point, 2026-10-25** below. The opening sections describe the earlier region
runtime; they are not a claim that every later stage is enabled by its YAML.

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


## Continuous appearance and linkage diagnostics, 2026-10-25

A positive radial brightness model with neighbor context and held-out 3D
blocks did not improve the three diagnosed Pos1/Pos4 cases. Continuous Gaussian
signal fitting gave a more useful local alternative. With unchanged search
bounds and spatial exclusions, the frozen-family checks retained f5 at 11/11
and f12 at 15/15 under all three center criteria. For f27, GT ellipsoid and
fixed-distance matching improved to 22/22 with zero missing and extra; neighbor
matching remained 21/22 with one missing and one extra.

A separate probabilistic linkage model estimated displacement covariance,
division spread and event priors from earlier stored predictions. On those
locally refitted cells, f27 gave 22 correct annotated edges and four correct
divisions under GT ellipsoid matching. f5 and f12 control links remained correct
where scorable. GT was opened only after choices were saved. These checks froze
previous history and candidate ownership; they are not a new sequential run.

The broader linkage-only control on original shapes introduced f3 and f12
errors. Therefore neither component is promoted to the stable runtime or YAML.
The next necessary check is a consistent combined method across all frames,
with recursively updated history and independent dataset controls. No change
in the strict distance criterion is allowed to hide the remaining f27 offset.
Evidence, model assumptions, failures and source hashes are recorded in
`../validation/appearance_likelihood_20261025/receipt.json`.

## Uniform appearance and pancake direction controls, 2026-10-25

The full second-pass appearance experiment is now complete for Pos1 f1-32.
Every original alternative in each selected native ownership family was scored;
exact geometry duplicates shared work. The best fixed geometry of each body
count initialized continuous fitting, while all fixed valid alternatives stayed
eligible. Births and first-frame initialization stayed native. Candidate
ownership and proposal history remained frozen; only subsequent lineage history
was recursively updated. This is not a fully recursive proposal pipeline.

The method failed the full validation: GT ellipsoid matching gave 513/515,
2 missing and 23 extra. Fixed distance gave 514/515, 1 missing and 22 extra;
neighbor distance gave 513/515, 2 missing and 23 extra. Matched shape median
approximate IoU was 0.441 and median volume ratio 2.202. A better Gaussian signal
fit is not necessarily a better cell boundary or a correct number of cells.

A separate 3D direction audit found that daughter separation was closest to the
GT mother's shortest axis in 15/17 divisions, and to the predicted mother's
shortest axis in 12/17. A soft normal-direction covariance and a predictive
morphology likelihood were tested without angle cutoffs. On unchanged shapes,
all three recursive linkage controls produced identical cells and edges:
16 correct, 3 false and 1 missed division under literal GT ellipsoid scoring.
The apparent gain over the previous frozen-history control cannot be credited
to the pancake terms. The known f17 annotation disagreement remains explicit.
On newly fitted shapes, direction and morphology did not repair oversegmentation.

The next issue is joint choice of cell count, shape and temporal lineage:
assigning every already-selected image component an identity makes the linkage
stage unable to withdraw a spurious component. These experiments do not replace
the stable runtime or YAML. No neural training was performed. Evidence and
source hashes are in `../validation/uniform_appearance_20261025/receipt.json`.
External checkpoints now use one stream per active family to avoid excessive
small-file allocation on T9; duplicate rows were removed only after verifying
exact copies in completed aggregates. All unique evidence remains archived.

## Joint count and lineage controls, 2026-10-25

A rolling window now tests whether temporal assignment can withdraw an image
component rather than giving every component a track. These are external
experiments, not changes to the stable tracker. Each frozen ownership family
offers its original geometry and the best fixed and refined alternatives for
each body count. This local mode approximation is not an exhaustive shape
search. Previous committed history is recursive; next-frame bodies remain
provisional baseline proposals.

The first scoring formulation mixed mean image loss with complete lineage
likelihood and failed: GT ellipsoid matching gave 483/515, 32 missing and
17 extra, with only 2 correct complete divisions. Summing held-out voxel
likelihoods and expressing spatial probabilities in raw voxel units improved
the control to 513/515, 2 missing and 9 extra. Fixed distance gave 514/515,
1 missing and 8 extra; neighbor distance gave 513/515, 2 missing and 9 extra.
This still does not beat the stable baseline. Conditional voxel independence
and Gaussian signal shape remain unverified assumptions, not calibrated
biological evidence. Five numerical checks passed, including unit invariance
and the ability to select or withdraw a second body.

A separate posthoc coverage audit inspected all eligible archived alternatives
at f27. No pair matches both missing daughters under the unchanged neighbor
criterion. The refined pair has center distances 3.201 and 6.900 versus a gate
of 6.292 calibrated coordinate units. This identifies a geometry coverage issue
within that tested candidate set; adjusting linkage scores alone cannot fix it.
GT did not select inference outputs. Both failed controls and their hashes are
preserved in `../validation/joint_window_20261025/receipt.json`. No new neural
training, stable preset replacement or claim of f1-32 success is made.

## Region occupancy and ROI boundary controls, 2026-10-25

Further local controls used whole 3D regions on f5, f12 and f27: 48 known GT
observations, no Unknown, and 40 frozen parent ownership families. A raw
intensity mixture supplied foreground probabilities. Soft moments over full
watershed basins inflated volume because many small background probabilities
accumulated. An equal-cost Bayesian foreground decision reduced that problem,
but is explicitly a statistical hard decision at posterior 0.5, not a method
without thresholds. Trial markers and distinct regional maxima were compared.

Partially visible native neighbors also need ownership when their centers are
outside a local ROI. Reserving boundary markers for those neighbors improved
one conditional f27 daughter center distance from 8.316 to 2.886. The other
daughter remained at 8.935, outside its unchanged 6.292 neighbor gate and worse
than the Gaussian fit. For the same baseline cell counts, the bounded region
control with outside neighbors matched 46/48 under neighbor distance, with
2 missing and 1 extra. Median approximate ellipsoid IoU fell from baseline
0.655 to 0.583. This is not a successful replacement or a lineage validation.

Four numerical invariants passed. Separate evaluators and a raw TIFF figure
document the failure without selecting predictions using GT. The next question
is boundary-sensitive and temporal shape evidence, with complete neighbor
context, rather than another center-distance exception. See
`../validation/region_occupancy_20261025/receipt.json` for exact source and result
hashes. Production code, stable YAML and neural checkpoints are unchanged.

## Soft boundary likelihood and feasible fitting, 2026-10-25

A separate local control replaced Gaussian spatial brightness with soft
ellipsoid occupancy mixing foreground and background intensity densities.
Each spatial holdout fold estimated the intensity distributions only from its
training voxels. Original shapes remained available under the same score.
Outside native neighbors contributed occupancy even when their centers were
outside the ROI. This was classical likelihood fitting, not neural training.

On f5, f12 and f27, all 82 unconstrained fits converged, but 9 failed existing
domain bounds and one double-body fit failed center containment. Moving those
constraints inside optimization produced 81 eligible alternatives instead of
72. Independent checks verified physical axes, ROI extents and center exclusion;
the analytic likelihood gradient matched finite differences within 6e-12.

The f27 pair could then participate and win, but its second center remained
7.641 units from GT versus the unchanged neighbor gate of 6.292. The same method
also introduced an extra split at f5 parent cell_00012. Across these three
frames, all-count selection gave 47/48 under GT ellipsoid matching, 1 missing
and 2 extra; neighbor matching gave 46/48, 2 missing and 3 extra. Approximate
median matched ellipsoid IoU was 0.545 versus baseline 0.655. These are
independent geometry decisions, not a recursive lineage success. Feasible
fitting fixes a rejection mechanism, but single-frame boundary likelihood
still does not reliably distinguish division from internal intensity structure.
No production promotion follows. Sources, sealed selections and evaluation
evidence are in `../validation/boundary_likelihood_20261025/receipt.json`.

## Backward 3D texture proposals, 2026-10-25

Real future TIFF texture provides another geometry proposal source without
assuming uniform interior brightness. Weighted 3D patches from predicted
future bodies are translated into the preceding frame, fitting nonnegative
brightness gain and offset. Target variance normalizes the residual so a
constant background patch cannot win by having zero residual. Local and
exhaustive integer translation initializations are both retained before
subvoxel refinement. Existing search bounds remain; this is not an unlimited
or parameter-free search. Future shape tensors are unchanged.

Registration completed for every consecutive pair in f1-32. The combined
baseline and registration candidate pool covers 515/515 known GT centers under
all three existing matching criteria, with 5 Unknown annotations excluded.
This is candidate coverage only: the pool also has 1006 unmatched candidates,
not accepted extra cells. No final lineage or full shape accuracy is claimed.

For f27 parent cell_00019, a local proposal for one future daughter and a coarse
proposal for the other form a pair compatible with retained neighbors. Center
distances 2.982 and 4.150 pass the unchanged neighbor gate 6.292. Geometry and
pair selection did not read GT. The separate audit maps the daughters to one
annotated parent in f26. A lower residual combination instead overlaps a
neighbor, demonstrating why photometric optimization alone is insufficient.

There are 18 recorded future division families, of which 14 have compatible
backward pairs. Blindly advancing all 14 finds 515 centers but creates 13 extra
detections. Even positive fitted gains for both children retain three incorrect
early divisions as well as the useful f27 pair. Neither condition is accepted
as a division rule. Event timing must compare continuation and division evidence
before these proposals can improve a final sequence. Numerical translation and
direct residual checks passed. See
`../validation/temporal_template_20261025/receipt.json` for exact source hashes,
seals and the complete negative control. Production code and stable YAML remain
unchanged; these are Pos1 development results, not generalization evidence.

## Temporal event timing and recursive linkage, 2026-10-25

Common-region texture comparison now tests previous mother translation and
affine deformation, each future daughter alone, and both future daughters.
All models use the same target XYZ voxels and shared neighbor/background terms.
Spatial holdout fits amplitudes only: registered geometry already saw the
target image, so these are conditional predictive scores, not independent
validation or calibrated division probabilities.

Plain selection and a paired one-standard-error control both accept a wrong
early split at f26 and the useful f27 pair: 515/515 matched, 0 missing, 1 extra.
At f26, almost all appearance is explained by one future template. Its second
template improves mean predictive NLL by only 0.000944. At f27, the pair improves
over the best single model by 0.172616. A declared complexity control charges
0.5*log(N)/N for the additional amplitude, using effective spatial block count N.
This is a predictive block MDL approximation, not exact Bayesian evidence.
Block widths 4, 8 and 16 physical units select the same f27 correction; actual
independence and cross-dataset calibration are not established.

This sealed retiming output matches 515/515 known centers, with 0 missing and
0 extra under GT ellipsoid, fixed18 and neighbor criteria (5 Unknown excluded).
It has 16 correct, 2 false and 1 missed complete divisions. Recomputing linkage
from f1 with newly predicted history finds all 17 annotated divisions but still
creates two false divisions. Maternal covariance and soft normal/morphology
controls give the same result. Geometry is fixed by the earlier temporal pass;
this is not yet a full recursive appearance workflow from raw input.

One remaining false division is f3, where a small parent claims itself and an
existing larger neighbor. A Student t model of previous predicted ellipsoid
volume changes fixes f3 but introduces a wrong division at f2 instead. This
volume control is rejected as a stable fix; geometric volume is not cell mass.
The other formal mismatch is f17: the latest supplied GT still stores a
continuation plus an independent identity where the user reported an omitted
division. GT and formal evaluation remain unchanged. Actual temporal texture
must next inform global parent ownership, rather than choosing links from GT
or adding frame-specific exceptions. No stable preset is replaced. Exact
sources, numerical checks and results are recorded in
`../validation/temporal_event_20261025/receipt.json`.

## Predictive temporal ownership core, 2026-10-25

`temporal_evidence.py` contains the verified experimental core for real 3D
texture affinity, online appearance calibration and predictive motion. It is
not enabled by the stable runtime. Callers provide earlier predicted frames,
edges and geometry provenance; no function reads GT or experiment paths.

Every body pair uses a 21-cubed intensity grid in physical ellipsoid coordinates.
Neighbor ownership reduces contamination; affine shape normalization does not
estimate rotation. Normalized residual alone can prefer a wrong bright neighbor
after fitting a small intensity gain. The calibrated score therefore compares
Fisher correlation and log1p(gain) under matched and unmatched Student t
densities learned from previous predicted links and other candidate pairs.
Shared priors give zero preference before history exists. Prediction labels and
conditional feature independence remain assumptions, not trustworthy labels.

The f3 failure also exposes uncertainty in the original motion estimate: only
eight earlier continuations inform its Gaussian covariance. A NIW posterior
predictive Student t retains small-sample uncertainty. Its explicit prior has
zero drift, kappa 1 and nu 5, with covariance scale from first-frame physical
body shapes and voxel quantization. No cell-specific displacement cutoff is
introduced. Appearance costs are density ratios; no fitted mixing weight is
used in the control.

Appearance alone leaves the f3 mistake. Predictive motion alone fixes f3 but
misses a real f12 division. Together they preserve 515/515 centers, 0 missing
and 0 extra under all three criteria, and find all 17 annotated divisions.
One formal false division remains at f17, where the latest GT retains the
previously reported omission. Scored edges: 492 correct, 2 false and 1 missing;
10 identity-gap edges remain unscorable. These are recursive linkage results
on fixed temporal geometry, not a complete fresh appearance pipeline.

Seven numerical tests in `../tests/test_hayes_temporal_evidence.py` pass. The
tracked core reproduces all 32 experimental frames, edges and selected costs;
real f3 TIFF descriptors also match exactly. A separate shape audit still finds
median approximate ellipsoid IoU 0.677, minimum 0.209, and volume ratios from
0.210 to 4.282. Center completeness does not establish accurate body shape.
The exact control results and source hashes are recorded in
`../validation/temporal_ownership_20261025/receipt.json`. Portable proposal and
timing integration, fresh raw workflow verification and other positions remain
pending. Stable YAML is unchanged.

## Portable temporal entry point, 2026-10-25

`../hayes_temporal_runtime.py` now connects the promoted temporal modules without
imports from an external experiment directory. It takes a complete, sealed
baseline from `hayes_hierarchy_runtime.py`. Raw TIFF paths and their hashes come
from that baseline manifest. This is an opt-in development workflow; the stable
YAML and Studio runtime selection are unchanged.

```sh
python C++/scripts/hayes_temporal_runtime.py \
  --baseline /path/to/complete_baseline \
  --output /path/to/separate_temporal_output
```

The baseline must contain consecutive frames in raw XYZ voxel coordinates and
nonempty, positive definite body tensors. No GT argument exists. Evaluation
must be run separately after `prediction_seal.json` has been written. New
experiments in this workspace must use the designated external experiment
directory, as required by the root AGENTS.md.

The first temporal pass registers all future predicted bodies into the previous
image using both local initialization and exhaustive integer 3D correlation,
then subvoxel refinement. Future sibling pairs compete by normalized intensity
residual, subject to center containment exclusions with existing neighbors.
Complete 3D regions compare the two future templates with each template alone
and with translated or affinely mapped previous mother texture. The conditional
block score and extra amplitude penalty decide whether to advance a division.
The second pass measures texture affinity for every consecutive body pair and
reassigns all parents recursively using predictive motion and appearance.

This is offline baseline prediction, temporal geometry adjustment, then fixed
geometry assignment. It is not joint recursive shape inference. The last frame
has no future template. Future predictions may be wrong; spatial score holdout
is conditional on geometry that already saw target pixels. Search extent,
quadrature, spatial block size, priors and separation distribution are declared
model assumptions. No biological universal guarantee follows from Pos1.

Stage JSON files include source, dependency and input identities plus a payload
hash. Running the same command again reuses verified complete stages. Changed
inputs or source require a new output directory. Temporary media errors retry
at the same location with increasing delays; disk full and integrity failures
stop with an error. Writes are atomic and read back for verification. A missing
external mount is never recreated on the system disk. A partially completed
run has no valid final prediction seal.

The output includes registration alternatives, pair conflicts, regional cost
terms, timing decisions, appearance affinities, assignment costs and final
lineage. It does not yet emit a complete perturb replay for Studio. Cell IDs
assigned by tracking remain separate from the geometry IDs used for appearance
calibration. Original baseline replay metadata is not presented as the replay
of a changed lineage.

Migration validation reproduces all 32 development frames and edges, including
the complete pair proposal list and retiming geometry, with zero difference in
selected assignment costs. Recomputing f27 local/coarse registration and whole
region scores from raw TIFF also agrees. Fourteen unit tests cover numerical
evidence, whole-region registration, ownership exclusion, source mismatch and
transient storage errors.

A fresh raw run subsequently repeated native detection for all 32 frames with
zero detection reuse, then ran every temporal stage from the tracked entry
point. Final geometry, edges and selected assignment costs match the sealed
development result exactly. Independent evaluation after sealing reports
515/515 known centers, 0 missing and 0 extra under all three matching criteria;
5 Unknown objects are excluded. All 17 annotated divisions are found. The one
formal false division is still f16 to f17, the omission previously reported by
the user; GT is unchanged. Scored edges are 492 correct, 2 false, 1 missing,
with 10 identity-gap edges unscorable. Full shape accuracy and generalization
to other positions are not established.

Reinvoking the entry point reused all 127 verified stages, recomputed none,
and preserved the final lineage hash. Baseline wall time was 1313 seconds;
temporal stage elapsed times sum to 324 seconds. These are one development run,
not an efficiency comparison or a single perturb latency measurement. Sources,
hashes, resume checks and exact evaluation are recorded separately in
`../validation/temporal_pipeline_20261025/receipt.json`. Stable YAML and Studio
integration remain unchanged.

## Extension failure audit, 2026-10-25

Extending the frozen native baseline through f40 and rerunning the complete
temporal entry point preserves the f1-32 result above, but does not fix the
later omissions. Independent single frame GT at f33-40 contains 225 known
cell observations. GT ellipsoid matching gives 215 matched, 10 missing and
2 extra; fixed distance 18 gives 217 matched, 8 missing and 0 extra; neighbor
distance gives 211 matched, 14 missing and 6 extra. These are observations
across frames, not counts of distinct biological cells. No Unknown objects
are excluded in these eight CSV files. They do not establish lineage, so no
extension lineage accuracy is asserted. This remains the same development
sequence rather than an independent dataset validation.

The failure has two levels. Native detection itself misses one known center
at f33 and f34. At f35 all 27 known centers exist among native candidates, but
baseline selection merges an accurate candidate into a neighboring body.
Two-body trials covering the missing pair of centers were evaluated and
rejected; missing proposals alone cannot explain this frame. Those center
matches do not prove a particular parent or division without lineage GT.

The temporal stage cannot correct this baseline failure: its timing proposals
come only from division families retained in the baseline, and this branch
never divides in that baseline through f40. Reassigning links between fixed
bodies cannot restore an absent body. Baseline heuristic cost constants also
remain; this workflow is not free of manually chosen assumptions.

A separate diagnostic registered every later native detection through f40
back to each target f33-39, using local and coarse fits. The resulting pools
contain candidates covering every known center under all three criteria.
This is only a GT-assessed recall upper bound over many unselected, duplicate
alternatives, not final algorithm accuracy or a feasible joint segmentation.
The next method needs independent body alternatives and common 3D region
evidence with joint ownership, rather than reliance on retained baseline
divisions. Stable YAML is unchanged. Exact files, hashes, per-frame metrics
and limitations are in `../validation/temporal_extension_20261025/receipt.json`.

## Joint texture selection controls, 2026-10-25

Two subsequent controls tested independent future native bodies rather than
requiring a division already retained by the baseline. Both use a common 3D
image region, nonnegative texture amplitudes, a background offset, spatial
block validation and an approximate complexity penalty. Coordinate search
allows adding, removing and replacing bodies, without a requested output
count. Same-source alternatives and center containment conflicts are excluded.
This is not a proof of full surface nonintersection or biological identity.

Evaluation is limited to f33-39, 196 known cell observations and no Unknown
exclusions. The existing temporal result gives 188 matched, 8 missing and
1 extra under GT ellipsoid matching on these same seven frames. Choosing
one future reference frame for each whole target gives 193 matched, 3 missing
and 6 extra. Mixing sources independently for different bodies gives 195
matched, 1 missing and 31 extra. Under fixed distance 18 the mixed result has
196 matched, 0 missing and 30 extra; this is not an acceptable solution.
Neither control includes f40 or establishes lineage. Both are rejected.

The mixed dictionary also includes a code-length penalty for choosing columns,
so these controls differ in penalty as well as allowed sources. Geometry
already saw target voxels, and the validation holds out only amplitude fitting.
The penalty does not count a complete geometric model. These scores are not
calibrated division probabilities. Coordinate search has no global optimality
certificate. Numerical controls agree with direct voxel NNLS scores to below
1.2e-13, retain synthetic signal columns and reject the pure noise example.

For f33, a separate rescore used every one of 2,519,880 voxels in the common
region, with frozen selected geometry. The mixed model still has a lower
objective (0.79466 versus 0.83142), despite more extra predictions. Thus the
incorrect preference in this comparison is not removed by replacing sparse
quadrature with full voxel evaluation. Ten of the 31 mixed extras lie inside
an already matched GT ellipsoid; the other 21 need separate interpretation.
Center containment between predictions alone does not prevent redundant
representations relative to a real cell.

The baseline local image model still assigns one foreground mean inside the
proposed union and one background mean outside, including any neighboring
cells in the region. At f35, the two-center trial
`f0035_cell_00029_0012_division` has normalized residual 0.691783 and total
0.723749, against 0.687456 and 0.690688 for selected continuation. Removing
its 0.03 extra-body penalty alone still leaves total 0.693749, slightly worse.
This arithmetic is not a global assignment ablation, but rules out attributing
this local ranking solely to that fixed penalty.

Real texture proposals improve recall but do not by themselves identify
biological cells. Further work must combine identity consistency with body
selection, rather than merely relinking already selected geometry or forcing
all brightness candidates to survive. No control was promoted into runtime;
the f1-32 implementation and stable YAML are unchanged. Evidence, source
hashes, numerical checks and complete per-frame results are recorded in
`../validation/joint_texture_selection_20261025/receipt.json`.

## Path persistence and extension timing control, 2026-10-25

Provisional one-to-one paths through native detections now provide a separate
identity control. Motion and appearance parameters come from earlier algorithm
predictions, with dummy new/lost path alternatives and no distance gate.
These paths are not biological lineage: a path can continue through one
daughter while the other starts a new path. Constraining repeated future
templates from the same path reduces f33-39 extras from 31 to 21, with one
remaining GT ellipsoid miss. A survival posterior filter reduces extras to 8,
still with one miss. These free texture selection variants remain rejected.

`temporal_survival.py` promotes only the general probability calculation.
It fits two geometric survival components with uniform Beta and Dirichlet
priors, treating paths present at the last observation as right censored.
It returns persistence probabilities, not selected cells or biological labels.
There is no minimum path length or requested cell count. The experiment uses
probability >= 0.5 as an explicit equal-loss classification decision; it must
not be described as having no decision rule. A short true cell or a broken
association can look transient; persistent debris can look like a cell.
Component assumptions and variational overconfidence remain limitations.

A more conservative extension keeps native body shapes, uses this probability
to handle transient candidates, and then applies the existing predictive
lineage assignment. It gives 223/225 known centers, zero extras, with one miss
in each of f33 and f34. A reverse pass over predicted division families uses
the existing common-region texture comparison to test each earlier timing.
The event first predicted at f35 is supported at f34 and then at f33. Other
tested events are not moved. The resulting f33-40 control matches 225/225
with zero misses and extras under GT ellipsoid, fixed18 and neighbor criteria.
No GT is read during inference. No lineage correctness is asserted for these
eight frames, whose supplied GT files contain independent frame annotations.

This is an extension experiment: the earlier f1-32 predicted geometry is kept
and the new geometry route starts at f33. That boundary must not become a
dataset-specific production rule. Earlier geometry and edges remain exactly
equal; their 515 known center matches and 17 annotated divisions are preserved,
including the previously documented formal f17 error and GT identity gaps.
A uniform full-sequence workflow and other positions still need validation.

Shape quality is not solved. The extension median approximate ellipsoid IoU
is 0.571 and median volume ratio is 0.716. On the same 215 GT observations
matched by both old and new results, median IoU falls from 0.730 to 0.581.
Better center completeness currently comes with undersized native bodies.

The promoted survival core reproduces all experimental probabilities and
component parameters exactly. Twenty temporal tests pass, including six new
tests for censoring, ambiguity, invalid paths, convergence and invariance to
frame origin. Full experiment code, hashes, intermediate controls and results
are referenced by `../validation/path_survival_extension_20261025/receipt.json`.
Stable YAML and Studio runtime remain unchanged; only the general statistical
core and tests have been promoted, not a claimed complete release.

## Uniform survival regression, 2026-10-25

The extension control has now been applied uniformly to native detections in
all 40 frames, with no frozen prefix or f32/f33 geometry switch. Earlier sealed
algorithm predictions calibrate motion and appearance; GT is read only after
the resulting predictions are sealed. Native affinities from the initial run
were reused after verifying source stamps and content hashes when a set in an
audit record failed JSON serialization. This is one resumed experiment, not
another training run or an independent method.

Before reverse timing, f1-32 has 512/515 GT ellipsoid matches, 3 misses and
21 extras. After the uniform reverse pass it has 513/515, 2 misses and 30
extras; fixed18 has 515/515 with 28 extras, and neighbor matching has 514/515
with 29 extras. Five Unknown GT observations are excluded and four predictions
are ignored by those annotations. Annotated divisions after timing are 14 TP,
16 FP and 3 FN. The earlier f17 GT omission remains relevant to interpretation,
but cannot explain this broad regression. Meanwhile f33-40 retains 225/225
with zero misses and extras under all three criteria. Later lineage remains
unverified, and median approximate ellipsoid IoU remains only 0.571.

The failure is not fixed by making the path persistence threshold stricter.
Eighteen of the 21 pre-timing extras belong to provisional paths that also
contain correctly matched observations. A long path can switch ownership or
contain an incorrect geometry at an individual frame. Its high persistence
probability does not certify every body along it. The remaining three extras
form a path with persistence probability 0.630; this is another limitation of
treating persistence as biological validity.

Repeated local timing decisions also accumulate changes: the pair moved into
f33 continues backward into f32, f31 and f30 in the unrestricted control.
Conditional pixel improvements with an approximate complexity penalty are
not a calibrated posterior over the full event time. Temporal body validity
and event timing need a common sequence objective, with alternative ownership
and geometry competing together. No new frame boundary, minimum lifetime or
division age rule is introduced to hide the regression.

This uniform control is rejected and its runner remains experimental. The
prior verified prefix implementation, stable YAML and Studio are unchanged.
Full results, applied moves and verified evidence hashes are recorded in
`../validation/uniform_survival_20261025/receipt.json`.

## Observation evidence and immutable source control, 2026-10-25

Individual native observations now have a sealed diagnostic audit of adjacent
3D texture residuals, physical and body-normalized midpoint deviations, and
texture matching directly across the intervening observation. These scores
were produced without GT, then ranked against the retained native control.
They are not a new selection rule. The audit distinguishes unavailable context
from bad evidence: 16 of 21 extras lie at provisional path endpoints and have
no pair of surrounding observations on that path.

Adjacent mean texture residual ranks extras with AUC 0.966, but removing all
21 scored extras with a single cutoff would also reject 120 of 735 matched
observations. Taking the better temporal direction improves ranking to AUC
0.975 but would still reject 68 matched observations. For the five extras with
two-sided context, body-normalized midpoint deviation has AUC 0.992; even
there, removing all five would reject 15 matched observations. These are
posthoc overlap calculations, not selected thresholds or independent test
performance. A direct temporal texture bridge also fails to separate all
extras without losses. Extra means unmatched by GT ellipsoid matching, not
necessarily proven background.

A separate controlled ablation keeps daughter texture and body geometry at
the originally predicted division frame while testing earlier event times.
The first comparisons at f36, f35 and f34 exactly reproduce the original
registrations and scores, as expected when both versions use the same source.
Further backward moves differ, but the result still regresses: f1-32 has
513/515 matches, 2 misses and 29 extras under GT ellipsoid matching, with
14 TP, 16 FP and 3 FN for annotated divisions. Fixed18 has zero misses and
27 extras; neighbor matching has one miss and 28 extras. At f33-40, GT
ellipsoid and fixed18 retain 225/225 with zero extras, but neighbor matching
has one miss and one extra at f33. Later lineage is still unverified.

Immutable source templates control one propagation mechanism; they do not
establish that two fitted bright regions are two biological cells. This
ablation is rejected as a release candidate. No deletion threshold, new neural
training, frame-specific rule, stable YAML change or Studio update follows
from these diagnostics. Evidence and source hashes are recorded in
`../validation/observation_consistency_20261025/receipt.json`.

## Whole volume interface audit, 2026-10-25

Spatial evidence has been measured on 57 proposed pairs from the first temporal
prediction and the immutable source control. These include overlapping trials,
not 57 independent biological events. Post-seal GT ellipsoid containment gives
17 proposals whose centers are inside one known body, 24 inside two distinct
known bodies, and 16 ambiguous or unmatched proposals. This labels geometry,
not the proposed mother or division time. Unknown annotations are excluded.

The audit uses every local 3D voxel to build the existing watershed network.
A widest-path calculation searches all sequences of neighboring basins.
A separate minimum cut integrates physical voxel-face area and brightness
across curved interfaces, with neighboring voxel-band intensities recorded.
This is a graph cut over watershed regions, not an unrestricted voxel cut.
The adjacent band is one voxel deep on either side; that is sampling resolution,
not a claim about biological valley thickness. No center line or prescribed
cutting plane determines the measurement.

Relative smoothing widths of 0.125, 0.25 and 0.5 times the parent radius give
descriptive widest-path ranking AUCs of 0.955, 0.969 and 0.917. These values
exclude ambiguous cases, reuse the development sequence and do not prove
generalization. More importantly, the genuine pair at f33 falls in the same
basin at all three scales. At width 0.25, f27 and f34 also have very weak
separation. A strict dark-valley prerequisite would therefore lose real pairs.
Spatial evidence should enter joint temporal reasoning as uncertain evidence,
not become another hard acceptance condition.

A numerical phantom verifies that an off-axis curved bright connection is
detected even when the straight center-line profile is unchanged. Normalized
connectivity drop changes from 0.99994 to 0.02241, and remains invariant within
1e-5 under positive affine intensity changes. These checks verify the volume
calculation, not biological segmentation accuracy.

Completed rejected timing-stage snapshots were losslessly compressed after
checking every original SHA256 against its archive member. Final predictions,
evaluation files, source, GT and raw TIFF remain in place. The two stage
archives save about 102 MiB. Original stage hashes are preserved in each
`stage_archive.json`; restore members to reproduce older drivers expecting
uncompressed paths. No experimental evidence was discarded.

Scope, exceptions, archive indexes and verification hashes are recorded in
`../validation/valley_interface_20261025/receipt.json`. Stable YAML and Studio
remain unchanged; no new neural training or division gate was introduced.

## Spatial cost robustness control, 2026-10-25

The existing timing score already aggregates spatial blocks; it does not count
every raw voxel as independent evidence. A new diagnostic groups those blocks
at all dyadic widths having at least two groups, recording cost sensitivity
after each group omission. This exposes dependence on a localized region.
It does not refit geometry or amplitudes, and is not independent validation.
Large groups and their few remaining samples can give unstable uncertainty.

A uniform control replaces mean pair advantage in the existing complexity
comparison with its worst value after these spatial omissions. Daughter
sources remain fixed as in the preceding ablation. At f32, mean improvement
0.05185 falls to -0.00871 under omission, so the premature split is rejected;
the same branch then cannot propagate backward to f31 and f30. At f33,
worst advantage 0.03121 still exceeds the complexity term 0.00793. No GT or
frame-specific rule enters this calculation. ROI origin, dyadic grouping and
the worst-case objective remain explicit modeling choices, not established
biological laws.

Full evaluation improves f1-32 extras from 29 to 23 under GT ellipsoid matching,
with 513/515 matches and two misses unchanged. Fixed18 has zero misses and
21 extras; neighbor matching has one miss and 22 extras. Annotated divisions
are 14 TP, 15 FP and 3 FN. At f33-40, GT ellipsoid and fixed18 retain 225/225
with zero extras; neighbor matching still reports one miss and one extra at
f33. No verified later lineage or shape improvement is claimed.

Four numerical checks pass for distributed improvement, a localized artifact,
negative improvement, and invariance to block order, integer block translation
and a shared additive cost offset. The experimental helper is not promoted
as a stable algorithm. Completed stage snapshots are archived with member
SHA256 checks; final outputs and evaluations remain directly accessible.

There is also a structural limit: on frames without Unknown GT, the fixed
native candidate counts already imply at least 19 extras before timing.
Relinking cannot remove that surplus. Later stages need merged and replacement
body competitors, rather than further tuning a mandatory fixed geometry route.
This counting bound is posthoc evaluation only, never an inference cell-count
target. Details and archive indexes are in
`../validation/spatial_robust_timing_20261025/receipt.json`.

## Joint geometry competition control, 2026-10-25

The fixed geometry limitation was tested by placing both sealed proposal
libraries in one competition on every frame. All proposed centers become
support tokens. Each library assigns every token to its nearest ellipsoid in
squared ellipsoid coordinates. A merged body can claim several tokens, while
a daughter pair can claim the same union. Existing exact assignment and center
containment exclusions then allow different output counts without a numerical
candidate cap. Tokens are bookkeeping for competing explanations, not proof
of cellular identity or a validated voxel partition. Background rejection is
still absent. First-frame initialization remains the original temporal result.

The full f1-40 control uses no GT during inference and no frame-dependent switch
between libraries. Appearance calibration uses earlier selected observations;
unselected alternative shapes are not automatically negative labels. Three
checks verify exact token coverage, variable output count, and affine coordinate
invariance of the ownership calculation.

Post-seal evaluation retains 515/515 known centers with zero misses and extras
at f1-32 under all three criteria, excluding five Unknown observations. Formal
division scoring remains 17 TP, 1 FP, 0 FN; this is not fully correct lineage.
At f33-40 the result has 215/225 matches, 10 misses and two extras under GT
ellipsoid matching, 217/225 with eight misses under fixed18, and 211/225 with
14 misses and six extras under neighbor matching. Later lineage is unverified.
Matched extension ellipsoids have approximate median IoU 0.6744; matching a
center does not validate the body surface. This control is rejected.

The f33 pair is present and covers exactly the same support tokens as the
chosen single body. Its score is worse by 18.66047. An additional audit exposes
a mathematical limitation of reusing the existing fixed-count linkage score
for variable counts: continuation scores contain one 3D position density,
whereas division scores contain two. Rescaling all physical coordinates by
factor s changes pair-minus-single cost by 3 log(s), despite identical biology,
image texture and ownership. At s=0.001, the f33 difference becomes -2.06279
and the local preference reverses. All 29 audited pair comparisons satisfy
this transformation within 1e-9 in three coordinate units.

This is a defect in the attempted variable-count use, not evidence that the
original fixed-count linker or raw image residual has the same defect. With a
fixed total output count, the common density-unit term cancels across complete
assignments. Removing the determinant or choosing a convenient coordinate unit
would not establish a sound variable-count model. The next count comparison
must have a likelihood for the same observed image volume and an explicit
cardinality model; invariance of units is necessary but does not prove accuracy.
No stable YAML, model checkpoint or Studio runtime is replaced. Audit hashes
and numerical results are in `../validation/joint_geometry_20261025/receipt.json`.

## Common image comparison control, 2026-10-25

The next control compares one-body and two-body alternatives on identical raw
3D image regions, using neighboring frames as texture sources. Nonnegative
amplitudes and a background offset are fitted on alternating spatial blocks;
the other blocks score the fit. The existing effective-block complexity term
and spatial omission sensitivity are recorded separately. This removes the
coordinate-density mismatch from the count comparison. Four numerical tests
pass for coordinate units, shared intensity scale and offset, duplicate
templates, and a distributed second signal. These checks do not validate
biological cell count or make the conditional score a calibrated probability.

All 29 exact support alternatives from the sealed joint control are considered.
Seventeen have a shared adjacent source frame for both identities; twelve are
explicitly unsupported. Future templates are preferred, with past templates
used when future identities are unavailable. No target image is used as its
own template. No frame-specific rule or new numerical threshold is introduced.
No replacement survives both spatial sensitivity and existing containment
exclusions. Fixed-count relinking therefore leaves the center metrics unchanged:
f1-32 has 515/515, zero misses and extras, with five Unknown exclusions and
17 TP, 1 FP, 0 FN divisions. At f33-40, GT ellipsoid matching gives 215/225,
10 misses and two extras; fixed18 gives eight misses, and neighbor matching
gives 14 misses and six extras. This control is also rejected.

The detailed failure evidence separates three issues. At f33 and f34, mean
image advantage favors the pair by 0.09055 and 0.11345, but worst spatial
omissions reduce these to -0.01041 and -0.01114. Omitting a spatial region can
erase a real daughter's signal, so this conservative sensitivity criterion
cannot be treated as a cell-validity test. At f35, the pair image cost is
1.01530 while an affine image of the preceding alleged single body scores
0.91954. That preceding geometry already spans both signals: calling its
template one cell does not make it evidence for one biological cell. A wrong
segmentation can consequently reinforce itself through its texture template.

At f38 and f40 the local pair passes image sensitivity, but one of its centers
lies inside the already selected cell_00003. These local replacements should
remain excluded; resolving them requires competing neighbor configurations,
not weakening the containment rule. Geometry, template identity and temporal
assignment therefore need joint consistency, rather than another local
acceptance threshold. The raw-image comparisons are losslessly compressed and
hashed. Results and source hashes are recorded in
`../validation/common_image_20261025/receipt.json`; stable YAML and Studio are
unchanged, and no new neural training ran.

## Whole configuration sequence control, 2026-10-25

A further control evaluates four previous/current library combinations for
each f2-40 transition. Both complete configurations explain the same 3D ROI,
sampled by a regular volume quadrature, with nonnegative template amplitudes
and background fitted on alternating spatial blocks. The image objective is
conditional validation NLL plus effective-block model complexity. Coordinate
density costs are used only to assign template sources within a fixed output
count, never to compare counts. A neutral assignment prior deliberately omits
the earlier predictive motion and event history in this ablation.

Dynamic programming finds the exact minimum over these two complete states
per frame, with the first frame fixed to the original temporal initialization.
It is not an optimum over arbitrary segmentations. Four numerical tests verify
agreement with exhaustive sequence search, use of future evidence, invariance
to common per-frame offsets, and equivalence of the efficient image calculation
to the earlier implementation including coordinate-unit invariance. Template
source frames and identities are retained; none uses its own target image.

The optimum chooses the original temporal geometry at every frame. Detection
metrics therefore do not improve: f1-32 matches 515/515 under all three criteria,
with five Unknown exclusions; f33-40 has 215/225, 10 misses and two extras under
GT ellipsoid matching, eight misses under fixed18, and 14 misses with six extras
under neighbor matching. Earlier lineage regresses to 14 TP, 3 FP and 3 FN
divisions, compared with 17 TP, 1 FP and 0 FN for the retained temporal method.
The neutral-source assignment simplification is not adopted. No new inference
output is promoted as the best result or installed into Studio.

An independent graph audit joins cross-library support ownership and center
containment with each library's predicted temporal links. It finds eight
connected candidate groups. The extension's count disagreement is contained
in one group with four versus five bodies at each f33-40; the other groups
agree in count but can differ in shape. Allowing only whole-library states
unnecessarily couples these differences. This graph is based on predictions,
including incorrect links, and does not establish biological independence.
The next joint selection should allow coherent local configurations while
retaining the earlier predictive statistics. The full result, graph summary
and artifact hashes are in
`../validation/sequence_configuration_20261025/receipt.json`.


## Regional sequence control, 2026-10-25

The next control allows the eight predicted interaction groups to choose their
own two-library sequence, rather than imposing one library on the whole scene.
It restores first-pass learned motion, event and appearance statistics for
fixed-count template assignment. Regional common-image objectives retain fitted
outside-group nuisance templates; these are conditional scores, not one joint
likelihood. Each regional sequence is optimized exactly and the resulting
geometry is checked for center containment before global lineage assignment
using the selected history. Predicted grouping and prior errors remain possible;
there is no arbitrary mixing of bodies inside each group. GT is read only after
the prediction is sealed. No neural model is retrained.

All 1,248 region/state scores completed through f40. Two numerical tests passed
for raw texture sampling parity and assignment parity with the core learned
model. An independent audit verifies all sequence optima, final seals and exact
reuse of 540 archived scores. The initial run exhausted external disk space:
small files consumed large filesystem allocation blocks. Every complete record
was verified before replacing individual files with two lossless archives.
The remaining 708 scores used atomic batches, one per frame. This storage
repair did not change scoring and did not discard experimental evidence.

The control is rejected. At f1-32 it matches 515/515 under all three criteria,
but adds one extra at f16, with five Unknown exclusions. Divisions are 17 TP,
2 FP and 0 FN: a new false event at f15 to f16 plus the existing formal f16 to
f17 disagreement in the supplied CSV. At f33-40, GT ellipsoid matching improves
from 215/225 to 217/225, but still has eight misses and two extras. Fixed18 has
219/225 with six misses and no extras; neighbor matching has 215/225 with ten
misses and four extras. Matched approximate ellipsoid IoU has median 0.7211;
this is not voxel-mask accuracy. Later lineage has no verified GT and is not
claimed correct. The retained f1-32 result and stable YAML remain unchanged.

The count-disagreement group selects alternative geometry only at f16, f38
and f39. Thus finer spatial decision scope and learned motion history alone
do not resolve biological cell count from image fitting. Detailed metrics,
source hashes, storage recovery and verification evidence are recorded in
`../validation/component_sequence_20261025/receipt.json`.


## Fluorescence continuity diagnostic, 2026-10-25

A no-GT measurement pass sampled all raw voxels in 1,502 predicted ellipsoid
observations across two sealed f1-40 libraries. Signed background-subtracted
intensity was integrated with soft neighbor ownership at radius multipliers
1, 1.25 and 1.5. The local unoccupied outer shell estimates background; none
of these radii is an acceptance threshold. All observations had supported
background estimates and none touched the image boundary. Four tests verify
positive affine intensity scaling, physical voxel-volume scaling, partition
additivity and zero signal on a constant image. Fluorescence is not cell mass,
and independent-voxel noise estimates are diagnostic only.

Fifty available equal-parent one-versus-two alternatives were then scored
using one scalar log ratio of summed child signal to parent signal. A common
frame gain comes from retained predicted continuations; a Student t predictive
model uses only earlier predicted events, with declared broad prior. This is
conditional self-calibration from imperfect predictions, not a calibrated
biological probability. The probe does not combine this feature with image
costs, select complete outputs or access GT. Twenty independent density checks
against SciPy passed. GT was opened only after both measurements and probe
results were sealed.

The feature is rejected as a cell-count decision rule. At f16 it prefers the
false two-body alternative under all three radii. At f33 the selected count
changes from one to two when only the previous parent library changes. The
two parent detections map to the same f32 GT identity. Nevertheless radius1.25
signal is 362,031 in the retained small shape and 891,557 in the native shape,
a factor of 2.46 on the very same image. Estimated signal is partly determined
by the geometry the algorithm is trying to judge; its apparent conservation
can therefore reinforce a segmentation mistake.

A further full-volume common-support audit covered all 50 alternatives.
Summed signal over identical support is invariant to partition into one or two
bodies and cannot identify biological count. Holding spatial support fixed
across adjacent times also does not guarantee constant fluorescence: f15 to
f16 raw ratios were 1.596, 1.476 and 1.424 at the three radii. Such composite
regions can include neighbor signal, and image gain, motion and biological
fluorescence changes remain unresolved. Neither these values nor the observed
true/false-event separation justify a fixed conservation cutoff.

No neural training, stable YAML change or new accepted segmentation follows.
The result narrows the next work to shape uncertainty and observation support
before treating integrated intensity as an association feature. Source hashes,
all paired measurements, posthoc labels and verification are indexed in
`../validation/fluorescence_continuity_20261025/receipt.json`.


## Local discrete configurations and fixed-count relinking, 2026-10-25

`discrete_configurations.py` promotes the verified numerical core for a new
experimental control. Common center-support tokens connect local competing
shapes, with center containment joining incompatible proposals. Every feasible
exact cover is enumerated; no candidate count is truncated. The two sealed
libraries supply 1,463 local configurations across all 40 frames, including
seven configurations that mix libraries. There is no f32/f33 algorithm switch.
Tokens remain proposal evidence, not assertions that a biological cell exists;
background retained in both libraries cannot yet be discarded.

Each local image factor owns a disjoint set of full-resolution voxels, with
ownership fixed across its configurations. Adjacent raw templates retain the
first-pass source assignments, and outside shapes provide nuisance columns.
Spatial amplitude validation supplies image NLL and effective-block MDL. Its
independence and geometry assumptions remain conditional approximations.
Binary configuration variables and incoming lineage events are solved jointly.
Spatial costs are normalized within each discrete event class, so changes of
coordinate units cancel rather than changing one-versus-two preference. The
resulting event probabilities are conditional on the finite proposal set, not
calibrated biological division probabilities. A certified optimum is required.

The joint control preserves 515/515 prefix center matches with zero misses and
extras, but its lineage regresses to 13 TP, 5 FP and 4 FN divisions. Keeping
exactly those shapes and applying the existing fixed-body-count predictive
linker restores 17 TP, 1 FP and 0 FN, and edges 492 TP, 2 FP and 1 FN. The formal
f16 to f17 disagreement remains in the supplied CSV. Five Unknown observations
are excluded. This hybrid is not the optimum of the first joint objective.

At f33-40 the hybrid improves GT ellipsoid matching from 215/225 to 219/225,
leaving six misses and two extras. Fixed18 gives 221/225 with four misses and
no extras; neighbor matching gives 216/225 with nine misses and five extras.
Fixed18 misses remain at f35, f36, f39 and f40. GT ellipsoid matching is perfect
on f33, f34, f37 and f38, but stricter neighbor matching still flags a center at
f33. Single-frame extension GT does not validate later lineage.

Shape accuracy has a tradeoff: prefix median approximate ellipsoid IoU falls
from 0.676893 to 0.665886. Both have minimum 0.209353 and volume ratios spanning
0.2096 to 4.2818. Extension matched median IoU is 0.722226. These are Sobol65536
ellipsoid comparisons, not raw voxel-mask accuracy. The detection improvement
therefore does not justify claiming uniformly better shape or a stable release.

Six main-repo tests verify event probability mass, coordinate-unit invariance,
one-versus-two choice, parent exclusivity and exact-cover alternatives. The
existing 20 temporal tests also pass. A fresh optimizer run using the promoted
core reproduces all 40 geometry frames, 39 decisions/models, objective values
and lineage edges exactly; final fixed-count relinking reproduces the hybrid
exactly. Sealed image factors and proposal libraries were reused, so this is
core migration verification, not a fresh native detection or complete raw-only
workflow. Image preparation/orchestration still reside in the external
experimental drivers. Stable presets and Studio are unchanged; no neural
training ran. Full results and source hashes are indexed in
`../validation/discrete_configuration_20261025/receipt.json`.

### Template provenance and spatial dependence control (2026-10-25)

All 29 regions with competing object counts were reconstructed from raw TIFF
and reproduced their saved image energies. Residual correlation at a displacement
equal to the original block width has median 0.277 across the winning options
and three axes. Paired loss diagnostics use four block sizes and two grid phases;
their standard errors are descriptive and still assume independent blocks.
They do not establish a calibrated effective sample size. In particular, f36
continues to prefer the wrong smaller count even with larger uncertainty blocks.
Scalar confidence reduction alone is therefore not a demonstrated solution.

The existing factor sources also mix proposal histories. At f35-39, already
continuing daughters in library B can receive future templates because the
source assignment starts from library A. At f40 both daughters can instead
inherit the same merged parent template. A uniform control prefers each
candidate's previous same-ID track in its own library whenever available,
otherwise retaining the original source. All 39 frame factors were rebuilt;
1,485 source choices and 65 diagnostic option energies were independently
checked. The main discrete optimizer and fixed-geometry relinker then ran
through f40, with 39 transitions passing structural and objective audits.

This control is not adopted as a replacement. Prefix f1-32 still matches
515/515 known centers but gains one extra at f16; divisions are 17 TP, 2 FP,
0 FN. Five Unknown observations are excluded. One formal false division is
the existing f16-to17 GT disagreement, the other is newly introduced at f16.
Extension f33-40 reaches 221/225 with 4 misses and 1 extra under GT ellipsoid
matching, 222/225 with 3 misses and no extras under fixed18, and 218/225 with
7 misses and 4 extras under neighbor matching. Frames 39 and 40 pass all three
center criteria, but f37 gains a miss. Fixed18 misses remain at f35-37.
Extension matched median approximate ellipsoid IoU is 0.718719. Single-frame
GT cannot validate the extension lineage. These are Pos1 development controls,
not evidence of cross-dataset generalization or fresh native detection.

No inference uses GT, no new neural training ran, and stable presets remain
unchanged. Raw evidence, driver hashes, failed initial diagnostic test log,
successful rerun and compact comparisons are indexed in
`../validation/template_dependence_20261025/receipt.json`.

### Probabilistic count sequence control (2026-10-25)

A separate control tests whether temporal count evidence alone resolves the
remaining failures. Within each of the eight prediction-derived interaction
groups, all feasible local configurations are collapsed by total count using
their minimum summed image energy. Exact sequence decoding combines those
energies with Dirichlet-multinomial offspring counts (zero, one or two children)
and Gamma-Poisson births. Only earlier first-pass predicted events update these
distributions. Disappearance and new appearance remain possible; there is no
hard persistence rule, fixed gap length or per-frame count correction. The
group partition and first-pass history can themselves be wrong.

Five numerical checks cover probability normalization, explicit two-parent
enumeration, birth convolution, exhaustive path agreement and nonzero support
for count decreases and increases. Every computed count min-marginal was also
checked by independently decoding a path with that state fixed. This verifies
the objective calculation, not its biological calibration.

All 40 output counts remain identical to the previous own-track template
control. Geometry differs at six frames, but center totals are unchanged:
prefix 515/515 with one extra, and extension 221/225 with four misses and one
extra under GT ellipsoid matching. Fixed18 extension has three misses and no
extras; neighbor matching has seven misses and four extras. Even after all
other frames reoptimize, the extra-count alternatives at f35-37 cost 31.136,
204.779 and 17.834 more, while removing the f16 extra costs 68.678 more. These
are conditional objective differences, not calibrated odds. Enlarging a
temporal penalty specifically to overcome them would not establish a general
solution. No lineage or shape-IoU result is claimed for this control, and no
new algorithm or stable preset is adopted. GT is read only after the geometry
seal; five prefix Unknown observations are excluded. Source and validation
evidence are in `../validation/count_sequence_20261025/receipt.json`.

### Correlation and template weighting controls (2026-10-25)

Three further image controls inspect all 29 regions with competing counts,
without GT or final output selection. A common separable 3D AR1 residual model
is estimated from training-fold candidate residuals only. Whitening requires
all eight stencil voxels to belong to the same fold. An independent-noise
control uses exactly the same guarded voxels, separating covariance effects
from the changed sample support. Original full-ROI energies reproduce all 65
saved options. Five numerical checks cover known AR inversion, identity,
fold isolation, held-out target perturbation and coordinate-unit invariance.

Whitening suppresses the f16 split preference but also loses local support
for multiple bodies at f33, f34 and f38-40. It is not adopted. Candidate-defined
background correlations decline with distance from cell shapes: median axis
correlation is 0.477, 0.191 and 0.148 outside radii 1, 1.5 and 2 after fitting
a linear background plane. These are diagnostic masks, not inference gates;
they may contain unmodeled foreground. Correlated fitting error cannot be
assumed to represent pure acquisition noise.

The existing template weight is own squared divided by the sum of all Gaussian
windows, so it contains an additional own-window attenuation beyond relative
ownership. Removing that extra factor favors the three-body option at f35,
but also new splits at f29 and f30. Retaining signed background-subtracted
source values instead of clipping negative noise restores the two-body option
at f37, but loses the f35 gain and favors new splits at f19 and f30. Three
partition checks pass; the signed variant repeats those and adds one noise
centering check. These local preferences are not reported as final detection
or lineage metrics. No full replay, neural training, stable YAML update or
production algorithm change follows these rejected controls. Detailed scores,
limitations and source hashes are indexed in
`../validation/image_model_controls_20261025/receipt.json`.

### Spatial risk and count sequence control (2026-10-25)

Paired spatial-block loss covariance gives a Student t approximation to the
probability that each local configuration has the lowest expected validation
risk. This is an experimental observation potential, not a calibrated
biological likelihood. Probabilities are summed across shapes with the same
count before exact sequence decoding with the previous offspring and birth
model. No temporal weight was tuned. The diagnostic supports up to three
distinct risk alternatives and raises for more; it never truncates candidates.
Fixed-count regions retain their original minimum-energy shape.

Five risk checks and two probability aggregation checks pass, in addition to
repeating the five existing count-model checks. All 29 variable-count regions
are included and every feasible group count is independently forced through
the sequence decoder to check its objective. Prediction geometry is sealed
before GT evaluation. Raw TIFF texture descriptors are then recomputed for
the selected shapes and neighbors, followed by the main fixed-geometry linker
across all 40 frames. This is not a fresh native detection run.

The f16 extra introduced by the earlier own-track control disappears. Prefix
f1-32 matches 515/515 known centers with no misses or extras under all three
criteria, excluding five Unknown observations. Lineage returns to 492 TP,
2 FP and 1 FN edges; divisions are 17 TP, 1 FP and 0 FN, retaining the formal
f16-to17 GT disagreement. Extension f33-40 gives 221/225 with four misses and
one extra under GT ellipsoid matching, 222/225 with three misses and no extras
under fixed18, and 218/225 with seven misses and four extras under neighbor
matching. Fixed18 misses are at f35-37. Extension lineage remains unverified.

Approximate matched ellipsoid IoU uses the same deterministic Sobol sampling:
prefix median is 0.659985 and extension median 0.718719. The prefix is slightly
worse than the retained exported result (0.665886); f37 also gains a miss even
though extension aggregate center errors improve. Consequently this is kept
as a separate candidate, not a stable replacement. Independent spatial-block
and region assumptions, candidate multiplicity, fixed proposal geometry and
incorrect template history remain limitations. No neural training, production
algorithm change, stable YAML replacement or overwrite of the user's review
CSV follows. Evidence is in
`../validation/spatial_risk_sequence_20261025/receipt.json`.

### Remaining candidate coverage and loss attribution (2026-10-25)

Post-seal diagnosis separates missing proposals from rejected proposals. All
14 missing-observation cases across the three matching criteria were inspected.
The fixed18 misses at f35-37 each already have a nearby candidate, at calibrated
distances 0.190, 2.399 and 3.909 respectively. Replacing just their interaction
region with the available higher-count configuration restores that frame to
zero fixed18 misses and extras without a center containment conflict. These
GT-informed counterfactuals are diagnostic only, never predictions or exports.

All 65 original option energies across 29 variable-count regions were reproduced
from raw TIFF. Validation losses were partitioned into the missed GT ellipsoid,
other known GT ellipsoids, Unknown ellipsoids, and their exterior. The disjoint
contributions sum to each original loss. Ellipsoid exterior is not necessarily
pure background: halos, uncertain boundaries and unannotated signal remain.

At f35, the higher-count alternative improves loss in the missed ellipsoid by
0.09872 in total-mean contribution, but loses 0.04703 in other known cells and
0.08239 outside GT. At f36 the corresponding changes are -0.02947, +0.02544 and
+0.15558. Exterior accounts for 90.8% and 94.8% of these sampled regions. At
f37, the loss increase is dominated by other known cells (+0.03901), despite
an improvement at the missed cell (-0.01821). Incremental complexity terms
are only 0.00378, 0.00278 and 0.00641 respectively; the fitted image term itself
already prefers fewer bodies. Gaussian loss includes fitted variance, so its
improvement is not equivalent to a smaller squared residual: f36 squared error
inside the missed ellipsoid actually rises from 12.42 to 13.10 after target
normalization in the higher-count alternative.

This evidence does not justify simply reweighting foreground, removing count
penalties, or accepting candidates using GT. It motivates testing whether each
alternative's geometry and brightness template can be fitted consistently,
instead of comparing fixed shapes with unequal fitting errors. Predictions,
stable presets and the user's review CSV remain unchanged. Source hashes,
per-option diagnostics and validation checks are indexed in
`../validation/remaining_candidate_loss_20261025/receipt.json`.

### Radius fitting numerical control (2026-10-25)

A mechanistic ablation allows each body one isotropic log-radius adjustment,
fitted independently on each training fold with nonnegative brightness gains
and a free offset. Validation pixels do not participate in fitting. The same
MDL expression includes the additional radius parameters. A unit-variance
Gaussian log-radius prior prevents unbounded scaling; this is an explicit
modelling assumption, not a biological calibration. Centers, orientations and
anisotropic ratios remain fixed, so this is not full geometry refinement.

Four synthetic radius checks cover recovery, validation-target isolation,
brightness-unit invariance and two-fold scoring. Four additional checks on an
integer synthetic volume with linear interpolation compare BFGS and Powell,
recover the known radius, and check validation isolation. Repeated execution
of the first four checks is not counted as additional tests.

The BFGS real-data control was deliberately interrupted after repeated numerical
precision-loss reports. Its saved snapshot contains five complete regions and
ten options, of which only two have both folds converged. These failed fits
are not accepted as valid results. A Powell probe on the first chronological
variable-count region converges for both alternatives and retains the original
single-body preference: fitted objectives are about 0.90324 and 1.01789. This
one-region check does not establish stability on the remaining data.

The full Powell control over all 29 regions finished with all 65 alternatives
and 130 fold fits converged. Several local count preferences changed, but
this does not constitute complete detection or lineage improvement. The
control is not promoted. Source hashes, stopped-run evidence, numerical
checks and final control results are recorded in
`../validation/radius_template_fit_20261025/receipt.json`.


## Solid ellipsoid contact and local fitting (2026-10-25)

The previous assignment rule only rejects center containment. It does not
exclude intersecting interiors when both centers remain outside the other
body. The retained f1-40 export has 18 such pairs in 17 frames. At f35,
cell_00046 and cell_00039 intersect over roughly one third of each body; the
latest f35 manual reference has no intersecting pairs. The older f1-32 GT
itself has two mildly intersecting pairs, so exact reproduction of every GT
ellipsoid and strict nonintersection are not identical validation targets.

`ellipsoid_contact.py` evaluates full solid contact with the Perram-Wertheim
function, concavity bounds and a separating-plane witness. It does not sample
only center lines or surface points. `contact_refinement.py` uses these
directions to constrain image-based radius fitting, including every candidate
pair and each fixed outside body. Neither module changes stable defaults.
Fifteen geometric and fitting tests passed, including analytic contact,
affine invariance, an active overlap constraint and heldout target isolation.

A GT-free f35 diagnostic compared all three existing local configurations.
The main source implementation selected three bodies over either two-body
configuration, then refitted radii on all local pixels. Only afterward was
the candidate compared with the requested 1210 version of f35 GT: all three center criteria
matched 27/27 with zero missing and extra, and the whole frame had zero true
intersections. This is a local geometry result with fixed surrounding bodies,
not a rerun of the full lineage. The three affected volumes remain about
1.615, 0.476 and 2.064 times their GT volumes; center recovery is not shape
completion. Fixed centers, orientations and axis ratios remain a limitation.
The existing review CSV and stable YAML were not replaced.

Reproducible artifacts, source hashes and detailed post-seal metrics are in
`../validation/contact_refinement_20261025/receipt.json`; the separate full
contact audit is in `../validation/ellipsoid_contact_20261025/receipt.json`.

A subsequent control fitted all three physical principal radii independently,
with the same contact constraints and extra parameters counted in MDL. It
also selected three bodies and matched all 27 centers without intersections.
However, lower image cost did not consistently improve shape: IoU of the
three affected cells was approximately 0.585, 0.315 and 0.269; the small
bright cell grew to 2.855 times its GT volume. Mean IoU over all 27 matched
cells was 0.678. This control is not promoted as a new best shape result.
GT is an approximate manual ellipsoid reference, so exact overlap is not
required, but these local discrepancies remain too large to call repaired.
The existing template's Gaussian window extends beyond the displayed solid
shell; image fit quality must not be equated with accurate solid boundaries.

The full Powell numerical control has now terminated successfully: all 29
regions, 65 alternatives and 130 fold fits converged. These are unconstrained
radius comparisons, not new complete segmentations. Several local body-count
preferences changed, including new two-body preference at f8 and three-body
preference at f15; f35 prefers three bodies but f37 still prefers one. Thus
optimizer convergence does not resolve reliable counting or shape accuracy.
Final results and all changed local preferences are preserved in the radius
validation receipt; the stable preset and exported full run remain unchanged.

### Global contact selection and complete sequence check

`contact_configurations.py` chooses whole configurations with the same parent
and incoming-link equalities as the discrete solver. It checks all selected
solid bodies, adds exclusions for conflicting configurations, and solves
again. Invalid event sizes are rejected: a division must contain exactly two
children. Infeasibility and time limits are reported, without silently dropping
an individual body or relaxing a contact check. Competing configurations may
have different counts; contact constraints alone do not guarantee recall.
Near tangency is explicitly reported within numerical tolerance, rather than
claimed as a formal exact-arithmetic separation proof.

Successful radius fits can have tiny SLSQP constraint violations. Violations
no worse than the optimizer's stated tolerance receive an analytic inward
correction to the same support planes; amplitudes and objective are then
recomputed. Larger violations remain failed fits. The correction introduces
no biological distance or dataset-specific gap. The contact, fitting and
global-selection modules have 22 focused tests; their current source hashes
and test scope are in `../validation/contact_selection_20261025/receipt.json`.

The complete f1-40 regression reuses sealed brightness and temporal proposals.
All frames are selected again with recursive predicted history, followed by
texture recomputation and full fixed-geometry relinking. Regions containing
intersecting bodies or different count alternatives are refitted uniformly;
unaffected factors are reused. This is a rerun of the changed processing
stages, not a fresh execution of the native detector. It uses no human GT
for fitting or choosing configurations. Offline templates, mandatory support
coverage and candidate-dependent event normalization remain limitations.
Final GT evaluation must be performed only after sealing the entire sequence.

The complete run is now sealed and evaluated. All 7,499 solid-body pairs across
40 frames pass the numerical contact check. Prefix f1-32 matches 515/515 known
GT observations under all three center criteria, excluding five Unknown
observations, but has one new extra at f16. Mean matched ellipsoid IoU changes
from 0.65150 to 0.64597. Explicit lineage scoring changes from 492 TP, 2 FP,
1 FN to 491 TP, 4 FP, 2 FN. All 17 annotated binary divisions are recovered;
there is a new false f15-to-f16 division in addition to the previously disclosed
f16-to-f17 annotation disagreement. Ten GT connections remain unscorable due
to identity gaps. No claim of completely correct lineage is justified.

For f33-40, the GT-ellipsoid and fixed-distance criteria now match 225/225
with zero missing or extra; the neighbor-relative criterion has one mismatch
at f33. There is no reliable lineage GT for this extension. At f35, the current
1259 reference matches all 27 centers; mean ellipsoid IoU is 0.6814, with the
three difficult local bodies at about 0.541, 0.282 and 0.414. Counting and
contact improved, but their size estimates remain imperfect. Therefore this
run is a review candidate, not a new stable YAML or a regression-free release.

`../export_hayes_studio_review.py` exports a sealed sequence using only schema
and calibration from the reference CSV. It preserves predicted relationships,
uses explicit family colors and leaves every observation unreviewed. The
installed Studio importer roundtrip preserved all 746 bodies and 736 edges
under two display calibrations. The user-requested f1-40 CSV was replaced
after archiving the prior bytes; no frame splicing or GT shape substitution
was used. Results, publication hashes, known limitations and supplemental
input provenance are indexed in
`../validation/contact_full_sequence_20261025/receipt.json`.
