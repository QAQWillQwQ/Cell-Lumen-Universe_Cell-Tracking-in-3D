# Cell Universe Split-Decision Model Migration Plan

Date: 2026-07-16

## 1. Objective

Replace the brittle part of the current division-recognition rule system with a
learned, pair-specific division score while preserving the existing Cell Lumen
candidate generator, Cell Universe optimizer, and all verified legacy behavior
as selectable fallbacks.

The first model must answer this precise question:

> Given parent `p`, proposed daughters `a` and `b`, the image evidence, and a
> short temporal context, how likely is `(p -> a, p -> b)` to be a true division?

It must not initially attempt to:

- predict all YAML parameters;
- replace Cell Lumen detection;
- replace candidate generation with an end-to-end neural tracker;
- delete the current split implementation;
- use sparse, unannotated Biohub cells as negative labels.

## 2. Verified Current-Code Baseline

The following are static code-audit results, not estimates of biological
accuracy:

- `CellLumenConfig` spans `includes/ConfigTypes.hpp:1566-6481` and currently
  contains 1,476 YAML-mapped fields: 257 booleans, 1,217 numeric fields, and two
  vector/string fields.
- `Frame::trySplitCellPhased` is declared at `includes/Frame.hpp:235` with 222
  formal parameters. Of those, 213 are Cell Lumen proposal/config arguments.
- Its implementation spans `src/Frame.cpp:3148-10298`, or 7,151 source lines.
  A lexical scan finds 205 `if` statements, 17 `else if` statements, and 67
  early `return` sites. These counts include validation, control flow, and
  diagnostics; they must not be interpreted as a percentage of pure Gate code.
- `bioCheckDaughters` adds hard checks for daughter radius, size ratio,
  combined volume, single-daughter volume, buried centers, separation, and
  neighbor bridging (`src/Frame.cpp:2119-2251`).
- The caller passes the large flattened config list from
  `src/CellUniverse.cpp:16997`, receives a scalar `costDiff`, and commits the
  split immediately when `costDiff < 0` at `src/CellUniverse.cpp:17385-17389`.
- Existing proposal evidence is already richer than the final binary decision.
  `BridgeSplitProposal` contains current/future support, parent persistence,
  neighbor conflict, intensity, voxel count, geometry, and rescue fields
  (`includes/Frame.hpp:46-89`).
- Candidate graph logging already exists in `src/CellUniverse.cpp:364-439`, but
  it is not yet a complete, versioned training record for every evaluated and
  rejected split candidate.

The architectural problem is therefore not simply "too many if statements."
Candidate generation, feature extraction, candidate optimization, acceptance,
case-specific rescue, mutation, and rollback are coupled inside one very large
function. A model cannot safely replace the Gates until those responsibilities
are separated.

## 3. Target Architecture

```text
Cell Lumen + legacy proposal sources
               |
               v
     high-recall split candidates
       (p, a, b, source, masks)
               |
               v
  deterministic evidence extraction
   geometry / signal / cost / time
               |
       +-------+--------+
       |                |
       v                v
 legacy policy    learned policy
  (unchanged)      P(division)
       |                |
       +-------+--------+
               |
          mode selector
    legacy / shadow / assist / model
               |
               v
  short-window graph optimization
               |
               v
       commit stable decisions
```

The learned model is a decision component, not a replacement for the image
physics. Cell Lumen continues to produce high-recall candidates and
biologically meaningful measurements. The model learns how those measurements
interact across datasets and time.

## 4. Required Code Separation

### 4.1 New data structures

Add `includes/SplitDecisionTypes.hpp` with three versioned records.

```cpp
enum class SplitDecisionMode {
    Legacy,
    Shadow,
    Assist,
    Model,
    WindowGlobal
};

struct SplitCandidateKey {
    int frame = -1;
    std::string parent;
    int candidateA = -1;
    int candidateB = -1;
    std::string source;
};

struct SplitCandidateEvidence {
    int schemaVersion = 1;
    SplitCandidateKey key;

    // Dataset/image context.
    float voxelSizeXUm = 1.0f;
    float voxelSizeYUm = 1.0f;
    float voxelSizeZUm = 1.0f;
    float localSnr = 0.0f;
    float localDensity = 0.0f;
    float boundaryDistanceParentRadii = 0.0f;

    // Parent state.
    float parentAgeFrames = 0.0f;
    float parentVolume = 0.0f;
    float parentElongation = 1.0f;
    float parentBrightness = 0.0f;
    float parentMotionUm = 0.0f;

    // Pair geometry, normalized by physical units or parent size.
    float daughterSeparationUm = 0.0f;
    float daughterSeparationParentRadii = 0.0f;
    float midpointDriftUm = 0.0f;
    float axisAlignmentCosine = 0.0f;
    float daughterOverlapFraction = 0.0f;
    float parentDistanceBalance = 0.0f;

    // Conservation and image evidence.
    float combinedVolumeParentFraction = 0.0f;
    float largestDaughterVolumeParentFraction = 0.0f;
    float daughterVolumeBalance = 0.0f;
    float combinedSignalParentFraction = 0.0f;
    float daughterSignalBalance = 0.0f;
    float bridgeValleyRatio = 0.0f;
    float bridgeGapWidthUm = 0.0f;
    float edgeBrightnessRobustZ = 0.0f;

    // Optimizer evidence.
    float imageCostGainFraction = 0.0f;
    float overlapCostParentFraction = 0.0f;
    float totalCostGainFraction = 0.0f;
    float maxRefitDriftUm = 0.0f;

    // Temporal evidence.
    int futureBothDaughtersSupported = 0;
    int futureMissingDaughterCount = 0;
    int futureParentPersists = 0;
    float daughterContinuationScore = 0.0f;
    float parentPersistencePenalty = 0.0f;
    float neighborClaimPenalty = 0.0f;
};

struct SplitDecision {
    float probability = 0.0f;
    float logit = 0.0f;
    float uncertainty = 1.0f;
    bool outOfDistribution = false;
    bool selected = false;
    std::string policy;
    std::string explanation;
};
```

The final implementation may add fields, but fields must never silently change
meaning. Every CSV/Parquet row and model artifact must carry `schemaVersion`.

### 4.2 Split the current function by responsibility

Keep `trySplitCellPhased` as a compatibility wrapper while extracting:

1. `generateSplitCandidates(...)`
2. `optimizeSplitCandidateGeometry(...)`
3. `extractSplitCandidateEvidence(...)`
4. `evaluateLegacySplitPolicy(...)`
5. `evaluateLearnedSplitPolicy(...)`
6. `commitOrRollbackSplit(...)`

The first refactor is behavior-preserving. `evaluateLegacySplitPolicy` must
execute the same checks, in the same order, with the same defaults and return
the same result as the current code.

### 4.3 Replace the 213-argument interface

Introduce grouped config objects while retaining an adapter from the old call:

```cpp
struct SplitCandidateConfig;
struct SplitEvidenceConfig;
struct LegacySplitPolicyConfig;
struct LearnedSplitPolicyConfig;
struct SplitWindowConfig;
```

This is not a request to remove YAML fields. During migration, old YAML keys map
into `LegacySplitPolicyConfig`; current datasets therefore remain reproducible.

## 5. What Remains Hard and What Becomes Learned

### 5.1 Keep as hard invariants

Hard rejection should be limited to conditions that indicate an invalid graph
or physically impossible representation:

- non-finite coordinates, radii, costs, or probabilities;
- daughter centers outside the valid image volume;
- non-positive/degenerate radii;
- edges that move backward in time;
- duplicate node identity or conflicting candidate ownership;
- graph topology constraints selected for the experiment, such as no merge and
  no more than two children;
- mutually exclusive masks/candidates selected simultaneously;
- a very permissive absolute displacement bound used only to prevent impossible
  links, expressed in micrometers.

### 5.2 Convert to features or soft scores

The following current decision categories should not remain independent final
yes/no Gates once the model is validated:

- elongation thresholds and split-attempt probability;
- daughter size ratio;
- combined and single-daughter volume fractions;
- daughter overlap and center-inside checks;
- short-axis alignment;
- midpoint drift and refit drift;
- brightness and edge-dim thresholds;
- valley/no-valley and bridge-gap thresholds;
- image-cost, overlap-cost, and adaptive total-cost thresholds;
- local-density threshold adjustments;
- parent persistence, neighbor claims, and future-window rescues;
- named exception families such as one-real-daughter, weak-window,
  no-valley-overlap, seed-Z-column, and internal-texture rescue paths.

They remain available to the legacy policy and are logged as evidence. They are
only removed from the authoritative learned path after shadow validation.

## 6. Model Definition

### 6.1 Prediction unit

One row is one proposed event `(p, a, b, context)`, not one daughter and not one
frame. This is the pair-specific division potential missing from a uniform
division penalty.

The candidate set for a parent/frame also includes a `NO_SPLIT` option. The
model must distinguish:

- real division with the correct daughter pair;
- real division but wrong daughter pair;
- no division;
- unresolved/unknown because annotation is sparse.

### 6.2 First model family

Start with two tabular baselines:

1. regularized logistic regression for calibration and feature auditing;
2. gradient-boosted decision trees for nonlinear interactions.

Do not start with a 3D CNN. The current system already computes high-value
geometry, brightness, bridge, cost, and temporal features, while the number of
independent annotated embryos is currently too small for a robust large neural
model.

Only add a small 3D patch encoder after the tabular model plateaus. Its embedding
would describe parent/daughter/bridge crops and be concatenated with the
deterministic evidence; it would not replace the evidence or graph constraints.

### 6.3 Training objective

Use grouped, event-balanced training:

- binary calibrated loss for `true division pair` versus `not this pair`;
- a grouped ranking loss among candidates belonging to the same parent/frame;
- hard-negative mining from candidates that legacy rules accepted incorrectly
  or nearly accepted;
- explicit sample weights so thousands of easy no-split frames do not dominate
  rare division events.

For a group `G(p,t)`, the deployment decision compares the best division score
against the learned `NO_SPLIT` score. A single global probability threshold is
not sufficient when several daughter pairs compete.

### 6.4 Calibration and inference

The model must output a calibrated probability/logit and uncertainty, not only
a class label. Use held-out Platt or isotonic calibration and report Brier score
and expected calibration error.

The initial C++ inference path should support a native linear model loaded from
a small versioned artifact. Nonlinear model inference can be added behind an
optional build flag, for example `CELLUNIVERSE_ENABLE_ONNX`, so legacy builds do
not acquire a mandatory runtime dependency.

## 7. Label Construction Without Leakage

### 7.1 C. elegans lineage GT

Use the lineage columns in
`config/C.elegans developing embryo/C.elegans_initial/ground_truth/` to identify
parents with two children. For each annotated parent event:

1. replay candidate generation without GT access;
2. match proposed daughter centers to the two annotated children in physical
   coordinates;
3. mark a candidate positive only when both daughters match and parent identity
   is correct;
4. keep all alternative pairs for that same event as hard negatives;
5. mark annotated non-division parent/frame groups as `NO_SPLIT`.

### 7.2 Biohub GEFF

The local Biohub audit found:

- 199 train volumes and 199 paired GEFF graphs;
- 133,318 annotated nodes versus 4,725,117 estimated total nodes;
- an annotation fraction of about 2.82%;
- only two independent embryo identities (`44b6` and `6bba`).

Therefore Biohub is positive-unlabeled data for this purpose:

- use only annotated parents with two annotated outgoing edges as known
  division positives;
- use candidates conflicting with those fully annotated events as local hard
  negatives;
- do not label an unannotated visible cell or edge as false;
- preserve `unknown` as a third label state excluded from ordinary negative
  loss;
- evaluate embryo-disjoint: train on one embryo and validate on the other,
  then reverse.

The official 7 micrometer matching distance may be used as one evaluation
tolerance, but training should retain continuous center error and report
sensitivity at stricter tolerances rather than hiding all errors inside one
binary radius.

### 7.3 Dataset independence

Never randomly split adjacent frames or FOVs from the same embryo between train
and validation. They are strongly correlated and would inflate apparent
generalization. Group by embryo first, then by complete lineage event.

Current local data is sufficient to build and debug the pipeline, but not to
claim a universal checkpoint: Biohub contributes two embryos and the current
C. elegans lineage contributes another highly related developmental sequence.
Before a generalization claim, add independent species, microscopes, labeling
schemes, SNR levels, and voxel anisotropies, for example selected Cell Tracking
Challenge datasets with usable lineage GT.

## 8. Runtime Modes and Safety Switches

All new behavior is opt-in. Defaults remain legacy.

```yaml
cell_lumen:
  split_decision:
    mode: legacy              # legacy | shadow | assist | model | window_global
    enabled: false
    model_path: ""
    feature_schema_version: 1
    log_all_candidates: false
    ood_fallback_to_legacy: true
    uncertainty_fallback_threshold: 0.25
```

Modes:

| Mode | Authoritative decision | Purpose |
|---|---|---|
| `legacy` | Existing Gate/cost system | Reproduce all current results. |
| `shadow` | Existing system | Log model score, uncertainty, and disagreements without changing cells. |
| `assist` | Hard invariants plus legacy acceptance; model ranks competing candidates | Low-risk first influence on output. |
| `model` | Hard invariants plus calibrated learned policy | Replace soft Gate chain after validation. |
| `window_global` | Window graph optimizer using learned node/link/division logits | Final intended architecture. |

Each output must record config hash, Git commit, feature schema, model checksum,
decision mode, and whether fallback occurred.

## 9. Pair-Specific Potential in the Time Graph

For candidate parent `p` and daughters `a,b`, introduce binary variables:

```text
x_pa = choose temporal edge p -> a
x_pb = choose temporal edge p -> b
q_pab = choose this exact two-daughter division pair

q_pab <= x_pa
q_pab <= x_pb
q_pab >= x_pa + x_pb - 1
```

If the calibrated model gives division probability `P_pab`, add a clipped
log-odds potential to the objective:

```text
division_potential(p,a,b) = log(P_pab / (1 - P_pab))
objective += q_pab * division_potential(p,a,b)
```

This is materially different from a uniform division penalty. The score can be
high for a pair with conserved volume, a real bridge valley, balanced daughters,
and independent future continuation, while remaining low for two internal
brightness peaks inside one persistent parent.

Use an 8-16 frame optimization window with 3-5 overlapping frames. Only commit
events that have left the overlap. This converts future support from a local
exception Gate into ordinary evidence participating in one consistent graph
decision.

## 10. Out-of-Distribution Protection

A model can fail on a sufficiently different microscope, cell size, marker,
noise profile, or voxel geometry. The system must detect rather than conceal
that risk.

For every dataset, compute a fingerprint containing:

- voxel spacing and anisotropy;
- robust intensity percentiles and local SNR;
- estimated object radius distribution in micrometers;
- density and nearest-neighbor distribution;
- boundary/crop fraction;
- motion distribution;
- feature-distribution distance to training embryos.

If the fingerprint or model ensemble indicates OOD:

1. keep candidate generation high-recall;
2. reduce learned-policy authority;
3. fall back to legacy or emit a review-required state;
4. log the event for future active learning.

Predicting 1,476 YAML values is not the recommended solution. Many parameter
sets can produce the same output, the mapping is discontinuous, and there are
too few independent datasets to identify all values. Dataset-scale parameters
such as physical voxel size, intensity normalization, and approximate object
radius should be estimated analytically; semantic split decisions are the
appropriate learned target.

## 11. Validation Protocol

### 11.1 Metrics

Evaluate at three layers:

Candidate layer:

- true daughter-pair recall before any decision policy;
- recall at top K model-ranked candidates;
- candidate count and runtime per parent/frame.

Division layer:

- division precision, recall, and F1;
- false splits per 1,000 tracked cell-frames;
- daughter-center error in micrometers;
- Brier score and expected calibration error;
- worst-embryo result, not only pooled average.

Graph layer:

- node and edge precision/recall;
- lineage edge Jaccard or the benchmark's official graph metric;
- division-event Jaccard;
- identity switches and broken lineages;
- total runtime and peak memory.

### 11.2 Required ablations

Compare:

1. frozen legacy system;
2. model ranking only;
3. learned local decision;
4. learned decision plus temporal features;
5. learned pair potential plus window-global optimization;
6. the same variants without Cell Lumen-specific bridge/conservation evidence.

The final ablation tests whether the proposed Cell Lumen evidence adds value
beyond a generic tracker.

### 11.3 Promotion gates

Do not promote from one mode to the next unless:

- behavior-preserving refactor reproduces the frozen baseline exactly;
- candidate recall is high enough that missed true daughters are not being
  blamed on the decision model;
- improvement appears on held-out embryos/datasets, not only training frames;
- worst-dataset precision/recall does not regress materially;
- probability calibration is usable;
- OOD fallback and model-missing fallback are tested;
- legacy mode remains selectable and unchanged.

## 12. Concrete Implementation Milestones

### M0 - Freeze and inventory (1-2 engineering days)

Deliverables:

- immutable baseline configs and output manifests for verified C. elegans runs;
- split-decision snapshot tests for representative true split, false split,
  no-valley, one-real-daughter, and future-rescue cases;
- static inventory mapping every final Gate/reason to a feature or hard
  invariant.

Exit criterion: baseline can be rerun and compared automatically.

### M1 - Behavior-preserving extraction (3-5 days)

Files:

- add `includes/SplitDecisionTypes.hpp`;
- add `src/SplitCandidateEvidence.cpp`;
- add `src/LegacySplitDecisionPolicy.cpp`;
- reduce `trySplitCellPhased` to orchestration while retaining an old-call
  adapter;
- add unit tests under `tests/`.

Exit criterion: legacy output, accepted split set, costs, and rejection reasons
match the frozen baseline.

### M2 - Complete candidate telemetry (2-4 days)

Extend candidate logging so every candidate, including early rejects, records:

- raw evidence before any Gate;
- post-refit evidence;
- legacy accept/reject and exact reason;
- final selected candidate;
- future-window evidence;
- config/Git/schema identifiers.

Use Parquet for training artifacts and CSV only for human inspection.

Exit criterion: an event can be replayed from its log without parsing console
text.

### M3 - GT label builder (3-5 days)

Add scripts:

- `scripts/export_split_training_table.py`;
- `scripts/label_celegans_split_candidates.py`;
- `scripts/label_biohub_sparse_split_candidates.py`.

Exit criterion: label audit reports positive, hard-negative, no-split, and
unknown counts by embryo and verifies that no event crosses a data split.

### M4 - Calibrated tabular baseline (3-5 days)

Add:

- grouped logistic and GBDT training;
- feature importance and ablation report;
- held-out calibration;
- versioned model manifest and checksum.

Exit criterion: model beats simple cost/threshold baselines on held-out events
and identifies where legacy/model disagree.

### M5 - Shadow deployment (3-7 days of representative runs)

Enable `mode: shadow` only in dedicated YAML files. Run full C. elegans and
Biohub training subsets. Inspect all high-confidence disagreements and label
candidate-generation failures separately from decision failures.

Exit criterion: no behavior change in shadow mode and a reviewed disagreement
report exists.

### M6 - Assist and learned-local modes (3-5 days)

First let the model rank candidates while legacy remains authoritative. Then,
if validation passes, let the model replace soft final Gates while hard
invariants remain.

Exit criterion: held-out division F1 and graph quality improve without a
material worst-dataset regression.

### M7 - Window-global optimizer (1-2 weeks)

Add pair-specific `q_pab` potentials to the existing planned Ultrack/ILP shadow
path or a compatible graph optimizer. Use overlap windows and delayed commit.

Exit criterion: ambiguous close-daughter versus two-internal-peak cases improve
because competing hypotheses are resolved with temporal evidence, not because
another frame-specific rescue Gate was added.

Approximate one-engineer duration: four to six weeks for M0-M7, assuming the
current build and GT replay paths remain available. M0-M5 are the minimum useful
research milestone; M7 is the intended full architecture.

## 13. Immediate Next Action

Start M0 and M1, not model training. The first code change should add the
versioned evidence and policy interfaces behind `mode: legacy`, then move one
Gate family at a time into `LegacySplitDecisionPolicy` with equivalence tests.

Recommended extraction order:

1. daughter geometry and overlap;
2. bridge/valley/edge brightness;
3. volume and size checks from `bioCheckDaughters`;
4. image/overlap/total cost evidence;
5. future-window and neighbor-conflict evidence;
6. one-real/no-valley/internal-texture rescue families.

This order first exposes stable physical measurements, then untangles the most
case-specific exception logic. No old branch is deleted until the learned path
has passed held-out validation and legacy equivalence remains available.

## 14. Research Position

The defensible innovation is not "using machine learning for tracking." It is:

> Cell Lumen generates high-recall multi-shape candidates and explicit
> biophysical division evidence; a calibrated pair-specific model learns how
> that evidence interacts; a temporal graph optimizer selects a globally
> consistent lineage under uncertainty.

This is a hybrid algorithm/model method. It preserves interpretable brightness,
shape, conservation, and bridge evidence while removing the need to encode each
new failure case as another permanent Gate.

