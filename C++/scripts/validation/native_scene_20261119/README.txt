Native scene evidence migration, 2026-11-19

Scope
The optional C++ library and CLI implement fixed-geometry image evidence, not the whole tracking pipeline. The native scorer and TIFF reader do not invoke Python. Python remains the differential reference used by tests.

Completed here: shared-ROI voxel design, streamed QR, nonnegative least squares, block cross-validation, residual and BIC metrics, three background models times two body templates, six-model comparison, identical-geometry identity ambiguity, dominance rejection proof validation, bounded grayscale TIFF loading and per-model timing.

Still outside this module: generating or perturbing candidate ellipsoids, global candidate assignment, temporal history and lineage decisions, experiment scheduling, checkpoints and complete CSV export. Existing mixed-pipeline runs and stable Studio presets are unchanged.

Build and dependencies
Configure the C++ project with CELLUNIVERSE_BUILD_NATIVE_SCENE=ON (default OFF). Build only scene_evidence_review, scene_evidence_test, scene_numerics_test, scene_math_driver and scene_image_io_driver with one job. Keep the build and TMPDIR on T9.
The validated macOS backend is /opt/anaconda3/lib/libopenblas.dylib; numerical operations use the same backend as the Python reference. Selecting another backend requires repeating parity tests.
TIFF headers and library must both be version 4.7 or later. Validated paths: /opt/homebrew/opt/libtiff/include and /opt/homebrew/opt/libtiff/lib/libtiff.dylib. Eigen is used for containers and supporting arithmetic. No OpenCV library is linked into the scene CLI.
Core compilation disables floating-point contraction. Do not enable fast-math.

Interface
Run scene_evidence_review INPUT.yaml. The example in config/experimental/NativeSceneEvidenceDevelopment_20261119.yaml compares two recorded Pos3 f47 candidate scenes against the original TIFF. It is a development fixture, not a full algorithm preset or a frame-specific algorithm rule. It is not a replay of every proposal in the original tracking run. No GT geometry or category labels are loaded.
Image input accepts a grayscale TIFF, or a little-endian float64 volume with explicit ZYX shape. Spacing is XYZ. Relative image paths resolve against the request file. TIFF axes, sample types, compression and metadata are checked; unsupported or damaged inputs fail explicitly.
image_input_limit_bytes must be a positive integer if present. Its default is 512 MiB. The separate options.memory_budget_bytes bounds estimated scorer arrays and excludes the caller image. These are module allocation budgets, not a total-process RAM guarantee.
The CLI writes a YAML report to stdout. Successful comparisons, including genuine needs_review results, exit zero. invalid_input, resource_limit and fit_failed exit nonzero; failures must not be accepted as a completed tracking result. Output write failures also exit nonzero.
Optional timing_output writes a new sidecar path. It reports image reading, algorithm wall time and individual model times. Model times are included in algorithm time; output serialization is excluded. An existing timing file is not overwritten.
A selected comparison requires all six models. An early rejection is allowed only with a recorded counterexample and a verifiable list of models not needed to disprove the required dominance; it never fabricates a winning selection.

Reproduction
tests/scene_math_parity.py compares mathematical kernels.
tests/scene_image_io_parity.py checks native TIFF transport.
tests/scene_evidence_parity.py takes BINARY SCRIPTS OUTPUT, optionally --real INPUT.yaml and --timing. SCRIPTS is the repository C++/scripts directory. All generated images and reports belong on T9.
tests/prepare_scene_real_fixture.py can reconstruct the phase-preserving cropped f47 fixture from recorded before, after and replay JSON files. The full-TIFF development YAML is retained separately.
tests/scene_cli_contract.py tests process exit and output failure contracts without filling a real disk.
The receipt binds tests, source, dependencies and evidence by SHA256. Numerical tolerances are recorded and decision fields are compared exactly. Passing these checks establishes module equivalence for the tested cases, not complete tracking correctness or proof of no defects.
