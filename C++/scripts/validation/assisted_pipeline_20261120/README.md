# Studio assisted sessions

The Studio Algorithm Monitor controls the algorithm through
`scripts/assisted_pipeline.py`. Studio contains the UI, existing 3D editor and
notifications. Segmentation and scientific decisions stay in the algorithm
repository. The currently selected engine is the complete mixed implementation:
native Cell Lumen brightness detection, Python perturbation and assignment,
scene reviews, and the eight downstream refinement stages. It does not use the
incomplete native development entry as a replacement for those eight stages.

## Execution and review boundary

An automatic first frame is segmented and exported before a second image can
affect it. Its eight temporal stages are explicitly marked not applicable:
there is no preceding frame yet. Each later transition runs all eight stages
(`temporal`, `joint`, `texture`, `family`, `transient`, `supported`, `ownership`,
`evidence`), final boundary integration and final volume review before the CSV
is considered complete.

The workflow is **incremental full mixed**, not a claim of numerical equivalence
to an offline batch run. Downstream refinements operate on one transition at a
time. Scene persistence also receives the accepted earlier observations,
including distinct birth observations and ancestor links, with identities
mapped to the current seed. Historical TIFFs and accepted CSVs are hash bound.
Earlier or future GT is not silently used to choose an inferred answer. An
explicit initial reviewed CSV is copied only through the requested start frame.

Assisted mode creates `request.json` and exits with code 42 when it detects a
near tie between topologies, unresolved image evidence, unusual volume,
disappearance of a known identity, or incomplete division. The current result
is still an algorithm proposal. It is not the next frame's input until the user
confirms an edited or unchanged copy. Automatic mode records the same evidence
but accepts algorithm proposals without this ordinary review barrier. Known
incompatible human classes always block propagation.

A missing object is represented by its previous position and identity. A
review log that cannot be associated reliably with an exported object requests
a whole-frame inspection; it does not declare every visible cell incorrect.
Red annotations mean suspicion, not confirmed biological error.

## Durable protocol

Run `prepare --config CONFIG --cpp-root CPP`, then `run --session SESSION`.
Studio supplies dataset paths, range and optional reviewed CSV in a
`cell_universe_assisted_v1` configuration. The template is
`config/experimental/Cell_illuminate_AssistedFrameReview_20261120.yaml`.
Studio's Engine YAML selector accepts that assisted preset or the bound full
pipeline YAML directly. Assisted presets supply review defaults; explicit
session choices override them. Cyclic wrappers and unrelated engine schemas
are rejected before starting inference.

`status.json` contains state, stage, frame, accepted frame, and request. A request
contains a unique run and request ID, exact draft CSV hash, accepted prefix
hash, frame, raw image directory and issues. Approval uses:

```
approve --session SESSION --request-id ID --source-sha256 SHA --csv EDITED
```

Approval rejects stale requests, future frames, duplicate identities,
nonpositive or nonfinite geometry, altered earlier geometry, changed prior
connections, incomplete daughter pairs and connections between human confirmed
normal cells and abnormal light bodies. Cosmetic CSV serialization changes are
allowed. Original accepted prefix row values are restored when stitching the
edited current frame into a new immutable accepted CSV. Algorithm guesses of
abnormality do not become human facts or hide geometry alarms.

`pause --session SESSION` asks the worker to finish the active transition and
stop at a saved boundary. It does not kill the algorithm halfway through a
review. A global operating-system lock permits one heavy assisted engine at a
time across Studio windows. Waiting workers can be paused. A separate session
lock prevents simultaneous approval and computation. Model or resource errors
fail the transition; they never release an unfinished frame as completed.

The source snapshot is shared by all transitions in a session. Scientific
outputs, original drafts, accepted revisions, review reasons and hashes remain
under external experiment storage. Completed sessions copy the accepted CSV to
the selected delivery path without overwriting an existing different result.
No inference accuracy claim is attached to automatic acceptance.
