# Biohub Cell Lumen Tuning Journal - 2026-07-16

## Goal

Improve high-recall Cell Lumen center detection on frames 000-019 of
`train/6bba_0c7fa718` while preserving all established datasets and entry
points.  Missing cells are the first priority; duplicate and weak-image
candidates are reduced only after recall evidence is protected.

## Safety Rules

- Keep existing Cell Lumen behavior unchanged unless a dataset YAML explicitly
  enables an opt-in switch.
- New C++ switches default to `false` in the configuration type.
- Do not add frame-number, sample-name, or ground-truth-coordinate conditions.
- Keep Biohub parameters in a dedicated Biohub YAML.
- Run the same 20-frame benchmark after every meaningful parameter or code
  change; never judge a change from one attractive frame.
- Cell Lumen inference receives only image pixels and YAML parameters.  GEFF is
  read by a separate downstream evaluator and is never passed to inference.

## Ground-Truth Limitation

Biohub GEFF is sparse.  This sample contains only 8-13 annotated centers per
frame during frames 000-019, although the images contain many more cells.
Therefore an unmatched GEFF node proves a false negative, but a candidate with
no GEFF match is not automatically a false positive.  Candidate pruning must
also use image evidence, temporal persistence, held-out embryos, and the
competition metric.

Raw GEFF coordinates are voxel indices.  Official distances use physical
spacing `z=1.625`, `y=x=0.40625 um/voxel`; the existing Cell Lumen equivalent
anisotropy is `z_scaling=4.0`.

## Experiment 001 - Frozen Baseline

- Config: `C++/config/biohub_kaggle/BIOHUB_KAGGLE_SHADOW_BASELINE.yaml`
- Frames: 000-019
- Candidate mode: primary seeded-watershed split candidates
- Output: `0716_goal_baseline_v001_f000_019`
- Status: inference completed for all 20 frames.
- Metrics: pending downstream sparse-GT and temporal audit.

### Baseline result

- Shadow primary candidates: 3,232 across 20 frames.
- Sparse GEFF matches at 7 um: 212 / 223 (95.07%).
- Unmatched sparse nodes: 11.

## Experiments 002-004 - Center Seed Blend (Invalid Shadow-Layer Test)

- Intended values: `0.0`, `0.5`, and `1.0` versus baseline `0.1`.
- Effective values were confirmed in the C++ logs.
- Shadow output was identical for all four runs: 3,232 candidates, 212 / 223
  sparse matches, and identical unmatched node IDs.
- **Do not interpret this as evidence that center blending is ineffective.**
  The final `cells` vector applies `seededWatershedCenterSeedBlend`, while the
  shadow exporter reconstructs connected-component centers without that blend.
  The experiment targeted one output layer and evaluated another.
- Corrective action: add and use a separate `--cell-lumen` final-CSV range
  runner, record an aggregate output SHA-256, and repeat the comparison.

## Experiments 005-006 - Dense Local Seeds

- Changed the equivalent-XY hard exclusion from 10 to 6, the wider seed range
  from 20 to 14, and normalized valley drop from 1.0 to 0.05.
- Shadow sparse matches increased only from 212 to 213 / 223.
- Candidate count increased from 3,232 to 4,035 (+24.8%).
- Result: this broad global relaxation has poor recall-per-candidate efficiency
  and is not promoted as the next baseline.

## Machine-Learning Replacement Track

Every experiment will retain per-candidate geometry, intensity, local evidence,
temporal support, and sparse-GT match outcomes.  These tables can later train a
calibrated candidate/link model without replacing the deterministic high-recall
proposal stage.  Validation must be split by embryo, never by adjacent frames.

## Experiments 007-009 - Final-Center and Tiny-Artifact Isolation

- EXP007 disabled final local center refinement.  Final CSV recall was
  201 / 223 with 3,069 candidates; disabling refinement did not recover the
  baseline misses.
- EXP008 disabled the tiny-artifact filter.  Final CSV recall increased to
  213 / 223 with 3,232 candidates.  This demonstrated that a downstream size
  filter was removing valid weak candidates.
- EXP009 combined no tiny-artifact filter with no final refinement.  Recall
  fell to 212 / 223, so center refinement remains useful and is retained.

## Experiments 010-011 - Boundary-Peak Coverage

- EXP010 added an opt-in switch that allows local watershed peaks on all image
  boundaries.  Final CSV recall reached 218 / 223 with 3,810 candidates.
- Failure geometry showed the recovered targets were near lateral x/y crop
  boundaries, not the z-stack shell.
- EXP011 refined the switch to include only lateral boundary peaks.  It kept
  the same 218 / 223 final recall while reducing the candidate count to 3,530.
- New C++ switches default to `false`; only Biohub YAML enables the lateral
  behavior.  Established datasets remain unchanged.
- EXP011 is the best conservative final-CSV output so far: five misses and a
  proportional node-count excess estimate of approximately +800 over frames
  000-019.

## Experiments 012-015 - Weak Candidate Upper Bound

The GEFF metadata estimates 13,650 node-time detections over all 100 frames.
For candidate-burden comparisons only, a uniform 20-frame share is 2,730.
This proportional estimate is not a per-frame ground truth and is not used by
inference.

| Experiment | Change | Sparse GT | Miss | Candidates | ExtraEst~ | Decision |
|---|---|---:|---:|---:|---:|---|
| EXP012 | seed percentile 70 | 220/223 | 3 | 3,807 | +1,077 | Preferred temporal-rescue base |
| EXP013 | EXP012 plus seed-centered final output | 215/223 | 8 | 3,805 | +1,075 | Reject |
| EXP014 | EXP012 plus zero valley drop | 221/223 | 2 | 5,209 | +2,479 | Highest recall, excessive pool |
| EXP015 | EXP014 plus closer seeds | 221/223 | 2 | 7,908 | +5,178 | Strictly dominated; reject |

`ExtraEst~` is the candidate count minus a proportional share of the full
sample estimate.  It is not a false-positive count.  Shadow outputs deliberately
contain mutually exclusive segmentation hypotheses, and the competition's node
over-prediction penalty applies to the final selected graph across all frames.

EXP015 produced 2,699 more candidates than EXP014 without recovering another
sparse GT node.  Global seed relaxation is therefore frozen.  The remaining
EXP014 misses are:

- t018, GT 19000613, `(z,y,x)=(44,215,168)`
- t019, GT 20000654, `(z,y,x)=(44,211,147)`

The same biological trajectory has valid weak candidates at t017 and t020.
Linear interpolation between those image-derived endpoints falls within the
official 7 um radius at both missing frames.  This supports a generic,
default-off temporal gap hypothesis rather than another global threshold
reduction.  GEFF coordinates remain downstream evaluation data only.

### EXP012 Default Final-Center Control

The first EXP012 result above evaluated shadow connected-component centers.
EXP013 was not an equivalent final-output test because it forced
`seededWatershedCenterSeedBlend=1.0`.  A required control therefore ran EXP012
unchanged through the standard `--cell-lumen` final CSV entry point, preserving
the default center refinement.

- Sparse GT: 221 / 223 (99.10%).
- Misses: 2, at t018 and t019 on the same weak trajectory.
- Candidates: 3,805.
- Proportional `ExtraEst~`: +1,075.
- Output: `0716_final_exp012_low_threshold_default_center_f000_019`.

This result strictly dominates EXP014 at the measured recall: it matches the
same 221 sparse nodes with 1,404 fewer candidates.  It is now both the highest
recall final output and the preferred current version.  EXP012 shadow remains
the feature-rich candidate source for the temporal gap-rescue stage.

## Runtime Finding

The apparent 11-minute EXP011 wall time was not an 11-minute detector runtime.
Per-frame C++ logs remained approximately 2-3 seconds.  Most delay came from
external T9 I/O waiting and adapter/evaluation work; every frame and manifest
ultimately reported `PASS`.

## Non-Destructive Result Index

Run:

```bash
python3 C++/scripts/organize_biohub_tuning_outputs.py \
  --root '/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/🟣Biohub_Kaggle_Data' \
  --geff '/Volumes/T9/🦠Cell Universe/💿Data/Biohub - Cell Tracking During Development/_archive/biohub-cell-tracking-during-development/train/6bba_0c7fa718.geff' \
  --sample-name 6bba_0c7fa718 \
  --index-name _RESULT_INDEX_6bba_0c7fa718_0717
```

The generated `_RESULT_INDEX_6bba_0c7fa718_0717` directory contains result-ranked symbolic
links, `RESULTS_INDEX.csv`, `README.md`, and `INDEX_MANIFEST.json`.  Original
run directories and logs are not moved because evaluation manifests contain
absolute paths.  Markers identify:

- `⭐◆`: highest measured frames 000-019 recall and best final-CSV output
  (EXP012 with default final-center refinement).
- `⚜️`: preferred candidate-pool base for targeted temporal rescue (EXP012).
- `✅`: all available sparse GT centers matched in the evaluated interval.

## EXP016: Future-Supported Temporal Gap Hypotheses

Config:

```text
C++/config/biohub_kaggle/experiments/6bba_0c7fa718/EXP016_Miss0_ExtraEst+1130_temporal_gap_first20_ceiling.yaml
```

Implementation:

```text
C++/scripts/build_biohub_temporal_gap_candidates.py
```

EXP016 keeps the 3,805 EXP012 final centers unchanged and adds a separate
post-detection hypothesis layer.  GEFF is not accepted by or imported into the
generator.  A one- or two-frame gap is proposed only when:

1. The permissive left endpoint is mutual-nearest to a previous-frame endpoint
   within 7 um.
2. The permissive right endpoint is mutual-nearest to a following-frame
   endpoint within 7 um.
3. Both endpoints are more than 7 um from the conservative EXP011 output but
   are represented within 4 um in the EXP012 final output.
4. Endpoint motion is at most 10 um per elapsed frame.
5. Every interpolated frame is at least 10 um from existing EXP012 final
   centers.
6. Generated centers in the same frame are deduplicated within 2 um.

The complete frames 000-021 context reproduced the exploratory result exactly:

| Metric | EXP012 final | EXP016 candidate pool |
|---|---:|---:|
| Base centers | 3,805 | 3,805 |
| Accepted endpoint pairs | 0 | 37 |
| Added temporal hypotheses | 0 | 55 |
| Total centers/hypotheses | 3,805 | 3,860 |
| Sparse GEFF matched | 221 / 223 | 223 / 223 |
| Sparse-GT recall | 99.10% | 100.00% |

The two EXP012 misses are one trajectory gap, not two independent failures.
Pair 35 links weak candidate 172 at t017 to weak candidate 275 at t020.  Its
interpolated centers are 4.655 um from sparse GT 19000613 at t018 and 4.379 um
from sparse GT 20000654 at t019, both inside the official 7 um radius.

EXP016 increases the candidate pool by only 1.45%, but the 55 additions are
still hypotheses.  `223/223` establishes candidate recall; it does not prove
precision, final graph correctness, or Kaggle score.  The next stage must score
and select these nodes jointly with temporal edges instead of submitting every
interpolation.

Audit output:

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/🟣Biohub_Kaggle_Data/0716_exp016_temporal_gap_hypotheses_f000_019
```

It contains immutable candidate CSVs, all accepted endpoint pairs, selected
bridge nodes, SHA-256 input/output digests, the no-GT-inference flag, per-frame
evaluation tables, and three-axis audit previews.

## Frames 000-099: High-Recall Candidate Freeze

The 100-frame extension did not relax a global Cell Lumen threshold.  Each
remaining miss was first characterized against image brightness, foreground
coverage, local peak response, density, and neighboring-frame motion.  Four
independent, default-off hypothesis stages were then added.  Their cumulative
effect is recorded below; GEFF remained a downstream evaluator and was never
accepted by any generator.

| Experiment | Added evidence | Candidates | Sparse GT | Miss | ExtraEst~ |
|---|---|---:|---:|---:|---:|
| EXP017 | EXP012 final-center baseline | 12,250 | 673 / 704 | 31 | -1,400 |
| EXP018 | segmentation shadow control | 12,296 | 676 / 704 | 28 | -1,354 |
| EXP027 | local image peaks with temporal support | 15,265 | 690 / 704 | 14 | +1,615 |
| EXP031 | multi-frame motion-supported peaks | 19,590 | 701 / 704 | 3 | +5,940 |
| EXP034 | residual foreground-lobe coverage | 19,749 | 703 / 704 | 1 | +6,099 |
| EXP035 | trajectory-guided dropout peak | 19,768 | 704 / 704 | 0 | +6,118 |
| EXP036 | independent full reproducibility run | 19,768 | 704 / 704 | 0 | +6,118 |

EXP035 and EXP036 are byte-identical at the candidate-file level:

```text
81c811777f1c8cbaa99d6baa42095aa0b27393ed70a3dcfc327bc8e8ac9976ca
```

The frozen sample-specific configuration is:

```text
C++/config/biohub_kaggle/Best/6bba_0c7fa718/6bba_0c7fa718_Best_EXP036_Miss0_Extra44.82Pct_dropout_peak_repro.yaml
```

Its shared parent keeps every rescue switch disabled.  The sample YAML enables
only the calibrated stages, so C. elegans and other Biohub samples do not
silently inherit this behavior.

### Candidate Burden and Selection

The 19,768 rows are a high-recall hypothesis pool, not a proposed final Kaggle
node graph.  The GEFF metadata estimates 13,650 true node-time detections, so
the raw pool is 1.448 times the estimate.  The additional 6,118 rows cannot be
called false positives because GEFF is sparse and several rows are deliberate
mutually exclusive hypotheses.

EXP039 tested all 24 rescue-source priorities and 12 cross-source NMS radii.
The largest radius retaining 704/704 was 5.0 um:

| Radius | Selected pool | Sparse GT | Miss | Decision |
|---:|---:|---:|---:|---|
| 5.0 um | 19,332 | 704 / 704 | 0 | Safe but only 436 rows removed |
| 5.5 um | 19,291 | 703 / 704 | 1 | Reject |

Therefore local deduplication has reached its evidence-backed limit.  The
EXP036 pool remains the frozen recall reference, while final node-count control
must come from a temporal graph/ILP selector instead of wider local suppression.

### Ultrack Shadow Control

EXP037 completed Ultrack segmentation, linking, and CBC optimization for frames
000-004, but its optional exhaustive parent-daughter feature audit was stopped
after producing roughly 460,000 rows.  The core output was preserved.  EXP038
repeated the same core run with the optional audit explicitly disabled and
finished normally; both runs produced byte-identical `tracks.csv` files.

- selected nodes: 678 over five frames;
- estimated five-frame share: 682.5;
- sparse GEFF matched: 40 / 45;
- misses: 5, one consistent dim trajectory across all five frames.

This control shows that original Ultrack can constrain node count close to the
metadata estimate, but cannot replace Cell Lumen's dim-cell rescue on this
sample.  The next selector should preserve Cell Lumen's high-recall candidates
while using global temporal consistency to choose the final graph.

The current non-destructive result index is:

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/🟣Biohub_Kaggle_Data/_RESULT_INDEX_0717
```

It gives every evaluated run a `Miss`, `ExtraEst~`, `F1~NA`, `Recall`, and
candidate-count name without moving the source directory or invalidating
absolute manifest paths.

## Sample 6bba_0e7c0d07: Transfer, Failure Analysis, and Freeze

The first sample's frozen YAML was transferred unchanged before any new
calibration. EXP040 matched 180/209 sparse centers, proving that the pipeline
transferred but also exposing 29 sample-specific misses. Each following change
was isolated behind a sample YAML or a default-off postprocessor. No generator
accepts GEFF input.

| Experiment | Main change | Candidates | Sparse GT | Miss | Decision |
|---|---|---:|---:|---:|---|
| EXP040 | first-sample YAML transfer | 16,668 | 180/209 | 29 | transfer baseline |
| EXP041 | temporal local peaks | 20,781 | 184/209 | 25 | retain |
| EXP042 | motion-supported peaks | 27,388 | 190/209 | 19 | stable base |
| EXP043 | single-center foreground lobes | 27,789 | 190/209 | 19 | no gain |
| EXP044 | dropout peaks | 27,815 | 190/209 | 19 | no gain |
| EXP045 | multi-center foreground lobes | 36,123 | 193/209 | 16 | useful |
| EXP046 | 4 um coverage, 7 um novelty | 30,241 | 190/209 | 19 | reject |
| EXP047 | 4/3 um high-recall coverage | 116,548 | 205/209 | 4 | recall probe only |
| EXP048 | center-cap control | 36,137 | 193/209 | 16 | cap not limiting |
| EXP049 | unpruned 4 um foreground pool | 56,557 | 205/209 | 4 | useful but large |
| EXP050 | merge 4 and 7 um pools | 65,089 | 206/209 | 3 | useful but large |
| EXP051 | temporal geometry | 77,799 | 208/209 | 1 | boundary miss remains |
| EXP052 | boundary projection | 78,384 | 209/209 | 0 | first recall ceiling |
| EXP053 | pruned 4 um pool | 44,965 | 203/209 | 6 | compact branch |
| EXP054 | pruned 7 um pool | 31,088 | 191/209 | 18 | compact branch |
| EXP055 | merge pruned pools | 48,602 | 204/209 | 5 | compact base |
| EXP056 | pruned temporal geometry | 57,645 | 208/209 | 1 | one boundary miss |
| EXP057 | selective small boundary lobe | 31,359 | 193/209 | 16 | restores boundary evidence |
| EXP058 | compact merge plus boundary lobe | 48,869 | 206/209 | 3 | final compact base |
| EXP059 | compact temporal geometry | 57,964 | 209/209 | 0 | best operating point |
| EXP060 | independent 4 um branch rerun | 44,965 | n/a | n/a | byte-identical |
| EXP061 | independent boundary branch rerun | 31,359 | n/a | n/a | byte-identical |
| EXP062 | independent merge rerun | 48,869 | n/a | n/a | byte-identical |
| EXP063 | independent final rerun | 57,964 | 209/209 | 0 | frozen final |

### Evidence for the Final Boundary Exception

The sole EXP056 miss was sparse center t067 `(43,250,228)`. An image-derived
candidate already existed at `(42.6015,238.1941,230.8631)`, 4.977 um from that
center, but its cropped foreground component had only 38 voxels and was
rejected by the 300-voxel output floor. It was not recovered by lowering a
global threshold.

The final default-off exception accepts a small component only when all of the
following image/candidate facts hold: at least 32 voxels, within 8 um of a
lateral crop boundary, mean intensity at least 1000, uncovered foreground
extent at least 8 um, two-sided temporal support, and mixed lobe/baseline
support. This restores the measured cropped-boundary failure mode while
leaving the ordinary component floor unchanged.

### Frozen Second-Sample Result

The complete EXP060-EXP063 rerun reproduced EXP059 exactly. All 100 candidate
CSV files are byte-identical and the location-independent digest is:

```text
18fd5c685d33d5161acfecd1baaff9d8a41664c4446878ce9e0b5d27862276c9
```

Final measured facts:

- sparse GEFF recall: 209/209 (100%);
- candidates: 57,964;
- metadata node estimate: 22,467;
- candidate minus estimate: +35,497;
- candidate-to-estimate ratio: 2.579962;
- GEFF used by inference: false;
- legacy outputs modified: false.

The frozen sample-specific pipeline is:

```text
C++/config/biohub_kaggle/Best/6bba_0e7c0d07/6bba_0e7c0d07_Best_EXP063_Miss0_Extra158.00Pct_pruned_boundary_temporal_geometry_repro.yaml
```

It records both pruned foreground branches, their 0.5 um merge, final temporal
geometry stage, expected counts, and reproducibility hash. The 57,964 rows are
still a high-recall hypothesis pool rather than a Kaggle submission. Temporal
graph/ILP selection must reduce mutually competing candidates toward the
22,467-node estimate.

The final immutable output is:

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/🟣Biohub_Kaggle_Data/0717_✅_exp063_Miss0_EstCountPlus35497_Recall1.000_pruned_boundary_temporal_geometry_repro_6bba_0e7c0d07_f000_099
```

Its dedicated non-destructive index is generated with:

```bash
python3 C++/scripts/organize_biohub_tuning_outputs.py \
  --root '/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/🟣Biohub_Kaggle_Data' \
  --geff '/Volumes/T9/🦠Cell Universe/💿Data/Biohub - Cell Tracking During Development/_archive/biohub-cell-tracking-during-development/train/6bba_0e7c0d07.geff' \
  --sample-name 6bba_0e7c0d07 \
  --index-name _RESULT_INDEX_6bba_0e7c0d07_0717
```
