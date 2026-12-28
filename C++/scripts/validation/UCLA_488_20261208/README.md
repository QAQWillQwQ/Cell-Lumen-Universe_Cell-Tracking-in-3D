# UCLA 488 | 2026-12-08 | Field checkpoint through frame 54

Search key `UCLA_488_20261208`. This is a field execution checkpoint for one
acquisition at the Shah lab. The preset was marked `development_not_verified_stable`.
The experiment did not score accuracy against independent ground truth.

## Recovery anchors

* [CellUniverse 245856c](https://github.com/QAQWillQwQ/Cell-Lumen-Universe_Cell-Tracking-in-3D/commit/245856c558d14de5be3ca6b796b11a0f1ea63d39) under `C++`
  and [Studio 196472f](https://github.com/QAQWillQwQ/Cell-Universe-Studio/commit/196472f9ee8445eb5a03e2ac9eb0d8a12c11bc0f) under
  `algorithms/FullPipeline/engine` both contain all 109 matching source, preset
  and binary files of the resumed engine. The field runtime came from Studio.
  These are content matches to later commits, not claims that HEAD was clean
  at acquisition time. The UI and the entire Python environment were not frozen.
* The 12:49 session `session_20261208_124953_488_seeded_79f8bc5d` used the
  five annotations in `1_5cells t9 12082026.1246.csv` for frame 1 and accepted
  frames 2 through 6. Its frame 7 worker raised `GeometryOutsideImage`.
  Only `scripts/hayes_tracking/scene_borrowed.py` differed between snapshots.
  Its earlier bytes match that one file in main commit `1d26114`.
* At 13:26, `session_20261208_132636_488_from6_4be2bf1b` used the identical
  frame 6 CSV as its boundary. The new code records and rejects an assignment
  whose proposed geometry falls outside the image. Incomplete assignments are
  discarded. Frame 7 was processed. No frame was skipped.
* The resumed run accepted 7 through 54 and paused during work on 55. The
  target was 80. The 53 successful transitions across both runs passed their
  execution gates. These automatic acceptances do not establish biological accuracy.
  The original review copy covers frames 1 through 53 only. It differs from
  the automatic checkpoint CSV and is not the frame 54 recovery input.

## Exact configuration

The selected preset is
[Cell_illuminate_TemporalOwnershipReview_20261207.1939.yaml](../../../config/Algorithm_Yaml/Cell_Universe_Full_Pipline/Current_Best/Cell_illuminate_TemporalOwnershipReview_20261207.1939.yaml).
Use the compatibility URI in `receipt.json` for replay. The field run used
automatic acceptance, `incremental_full_mixed`, incremental temporal reference,
one worker, decisions trace and a 120 second solver limit. X, Y and Z were
relative units of 1, 1 and 6.46. No absolute micrometre value is implied.

The preset names `TemporalOwnershipReview_20261207.1939.yaml` and
`JointEvidenceReviewDevelopment_20261207.1939.yaml`. Studio generated
`config/experimental/acquisition/{baseline,native}.yaml` and seven rebound
profiles under `config/experimental/dispatch`. The default Z spacing of 4
was replaced by 6.46. The final `T9/baseline/brightness_config.yaml` has its
own hash. Using the original G2 config alone does not reproduce detection.

The baseline optimizes shapes with ROI multiplier 1.5, 4096 screen voxels,
steps 0.20 and 0.08, minimum axis 0.5 and search multiplier 2.5. Motion and
volume weights are 0.01 each. Extra body penalty is 0.03, birth cost 0.60,
disappearance cost 1.05 and unobserved penalty 0.15. The exact optimization
map and fingerprints are in [receipt.json](receipt.json).

## Execution map

Paths below are relative to the frozen engine's `scripts` directory unless noted.
This map follows dispatch, transition commands, manifests, source and stage gates.
The inventory is not a function trace of every optional branch.

| Part | Files and settings |
| --- | --- |
| Session and dispatch | `assisted_pipeline.py`, `run_cell_universe_pipeline.py`, `pipeline_voxel_calibration.py`, `full_pipeline_review.py`, `prepare_reviewed_boundary.py` |
| Actual baseline worker | `assisted_pipeline_scene.py` combines accepted history with the transition for scene review, using `hayes_scene_review_runtime.py`, `hayes_reviewed_baseline_runtime.py` and `hayes_hierarchy_runtime.py` |
| Detection | `acquisition_native_detector.py` and `hayes_native_brightness_retry.py` call `../runtime/cell_lumen_g2_expanded108_s300r300/native/celluniverse --cell-lumen`. The executable is pinned by hash. See `src/main.cpp` and `src/CellLumen.cpp` in the main repository for the current source entry points. The executable hash, not a fresh rebuild, identifies the field binary. |
| Baseline and geometry | Native brightness only. The baseline manifest records ML disabled and zero future GT reads. The brightness override disables the neural controller, fine topology V2 and prior cluster collapse. All 53 predicted frames had one recorded native attempt each. Tracking helpers include `hayes_tracking/{regions,proposals,assignment,hierarchy,scene_borrowed,scene_dropout}.py`. |
| Downstream order | `hayes_temporal_runtime.py`, `hayes_joint_runtime.py`, `hayes_texture_runtime.py`, `hayes_family_pose_runtime.py`, `hayes_transient_runtime.py`, `hayes_supported_center_runtime.py`, `hayes_ownership_runtime.py`, `hayes_evidence_runtime.py` |
| Finalization | `hayes_reviewed_boundary_runtime.py`, `final_volume_review.py`, `full_pipeline_quality.py`, `export_hayes_studio_review.py`, `export_reviewed_extension.py` |

## Verify or recover

Run the verifier from this directory with the shared Studio Python. It checks
the current checkout by default. Pass `--engine` to check a separate checkout
at the pinned commit. Keep this verifier and receipt available outside that
checkout, since the pinned commit predates them.

```sh
O='/Volumes/T9/🦠Cell Universe/🟣Output'
A="$O/1️⃣🧪Experiment🔬/UCLA_488_20261208_checkpoint"
PY="$O/⎔Cell_Universe_Studio_App_Biuld/Required_Build_Resources/Python_3.12_Studio_And_Algorithms/bin/python"
D='/Volumes/T9/🦠Cell Universe/💿Data/PAVAK_2026/newCellData_PavacLabMeeting_12082026/488_1'
"$PY" -B verify.py --tiffs "$D" --archive "$A/UCLA_488_20261208_f001_f054.zip" \
    --profiles "$A/profiles_$(date +%Y%m%d_%H%M%S)"
```

The optional profile check creates a new directory and verifies the ten derived
YAML files without launching inference. The ZIP holds selected local evidence,
including both snapshots, original review CSV, accepted CSVs, logs and per-frame
receipts. It excludes TIFF pixels and is kept off GitHub. The original manual
seed is beside the ZIP. The moved session is at
`/Volumes/T9/🦠Cell Universe/🟣Output/🟣session_20261208.1326_488`.
Historical manifests and absolute links still refer to the original locations.
Preserve them unchanged. Open the relinked review CSV to inspect frames 1 to 53.
For a new continuation from the last checkpoint, explicitly select the new TIFF
folder and `Accepted cell CSVs/T9 cells through frame 0054 - revision 0048 - 73e07e8159bf.csv`
as the boundary, confirm the ratio and choose a fresh output folder.
