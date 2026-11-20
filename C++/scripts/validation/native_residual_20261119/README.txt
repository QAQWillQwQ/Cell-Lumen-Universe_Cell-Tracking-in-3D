Native residual and perturbation component migration, 2026-11-19

Scope
Domain constructs one fixed ROI and normalization, evaluates sampled or full
pixel residuals, checks numerical geometry limits, and reports each cost term.
The pull library preserves the original translation, axis scaling and rotation
order, the strict 1e-12 improvement rule, and full ROI seed fallback.
TraceSink receives every original decision; cancellation and output exceptions
propagate. The CLI is a small verification interface, not an invocation to
launch for every candidate in a real experiment.

Build
Enable CELLUNIVERSE_BUILD_NATIVE_RESIDUAL. The target shares scene_evidence_core
and the verified OpenBLAS backend with native scene evidence. Tests and builds
belong on T9. No active mixed runtime or frozen experiment was replaced.

Validation
33 request groups cover 175 candidate scores, 108 individual perturbations and
9 complete pulls with 216 trial attempts. The real-data subset is 12 fixed
candidate evaluations from two Pos3 frame 95 parents. It uses verified cropped
ROIs and does not replay full-frame tracking. The complete pulls are synthetic
uncropped images. Discrete validity, voxel counts, metadata, event order and
acceptance decisions match exactly; floating values use the receipt tolerance.
Cases include both sides of the 1e-12 decision threshold and exact seed fallback.
8 CLI contracts reject arithmetic overflow, invalid scalar types, insufficient
ROI or trace resources, and output failures instead of reporting success.

Resource scope
Image decoding and ROI scratch each have a separate 512 MiB default ceiling.
The verification CLI also bounds retained trace at 64 MiB using conservative
node accounting. These are not a total process RSS guarantee; caller geometry,
metadata and event construction are separate. Production library callers can
stream trace events. No supported image region is silently dropped to fit RAM.

Remaining integration work
Candidate generation, global assignment and temporal lineage review remain in
Python. Native stage timing has not yet been connected to the production timing
recorder. Whole pipeline parity and biological GT accuracy are not established
by these component tests. The development YAML is an external small synthetic
fixture request, not a portable stable Studio preset or a full pipeline YAML.
