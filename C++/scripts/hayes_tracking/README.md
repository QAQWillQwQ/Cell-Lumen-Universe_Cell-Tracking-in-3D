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
