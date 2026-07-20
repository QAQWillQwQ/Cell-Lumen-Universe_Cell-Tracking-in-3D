# Biohub Kaggle Adapter

## Verified local dataset

The local competition bundle was audited at the Zarr chunk and GEFF graph
levels on 2026-07-16.

- Training: 199 independent samples and 199 paired GEFF graphs.
- Visible test: 4 samples. These are public examples copied from training and
  are replaced by a hidden test set during a Kaggle notebook rerun.
- Embryo prefixes in the local training bundle: `44b6` (71 samples) and `6bba`
  (128 samples).
- Every image sample is uint16 TZYX with shape `(100, 64, 256, 256)`.
- Voxel scale is `(t, z, y, x) = (1.0, 1.625, 0.40625, 0.40625)`.
- One frame therefore covers about `104 x 104 x 104 um` physically.
- Training GEFF contains sparse centroid-time nodes and lineage edges. It does
  not contain masks, radii, sphere geometry, ellipsoid geometry, or dense cell
  shapes.

The 199 fields of view are not a supplied whole-embryo mosaic. Sample metadata
contains a scale transform only. It has no global translation, spatial origin,
absolute time offset, tile index, or cross-sample graph edges. The eight-digit
suffix in each sample name is an opaque hexadecimal sample identifier, not a
coordinate. Image registration could be explored as a separate research task,
but the delivered data cannot be deterministically stitched into a complete
embryo volume.

## Python environment

Use a Python environment with Zarr v3 support. The verified local environment
is:

```bash
PY=/opt/anaconda3/envs/ultrack-celluniverse/bin/python
```

The base Anaconda `python3` currently has no `zarr` package and must not be
used for the Zarr adapter.

## Inspect and audit

```bash
$PY C++/scripts/biohub_kaggle_adapter.py info SAMPLE.zarr
$PY C++/scripts/biohub_kaggle_adapter.py audit DATASET_ROOT
```

`audit` verifies image chunk counts, paired GEFF array shapes, edge endpoints,
and forward-time edge direction. The local bundle passed these checks.

## Lossless TIFF visualization

One Biohub frame is one 3D ZYX volume. Exporting a frame does not flatten it
into a 2D image:

```bash
$PY C++/scripts/biohub_kaggle_adapter.py export-range SAMPLE.zarr \
  --split train \
  --first-frame 0 \
  --last-frame 19 \
  --output-dir TIFF_ROOT
```

The output is uint16 lossless Deflate OME-TIFF. The adapter writes physical
voxel sizes into OME metadata and verifies that every exported TIFF is exactly
pixel-identical to the decoded Zarr frame.

The first verified export is:

```text
TIFF_ROOT/train/44b6_0113de3b/
```

It contains frames `t000` through `t019` and a
`TIFF_EXPORT_MANIFEST.json` file.

To export the same interval for every visible train and test sample:

```bash
$PY C++/scripts/biohub_kaggle_adapter.py export-dataset DATASET_ROOT \
  --output-dir TIFF_ROOT \
  --splits train test \
  --first-frame 0 \
  --last-frame 19 \
  --min-free-gib 60 \
  --resume
```

The deterministic layout is:

```text
TIFF_ROOT/{train|test}/{exact source Zarr stem}/
  {exact source Zarr stem}_ZYX_uint16_lossless_deflate_tNNN.tif
  TIFF_EXPORT_MANIFEST.json
```

`BIOHUB_TIFF_EXPORT_INDEX.csv` and `.json` at `TIFF_ROOT` map every output
directory back to its absolute source Zarr path. Resume mode decodes and
compares existing TIFFs to Zarr pixel-for-pixel before skipping them. New
files are written to a partial path, verified, and atomically renamed, so an
interrupted write cannot be mistaken for a completed TIFF.

## Cell Genesis Studio smoke test

Start the development application:

```bash
conda activate napari
cd /Users/wangyiding/CellUniverse/Cell_Genesis_Studio
PYTHONPATH=src python -m celluniverse_napari_app.local_app
```

In the application:

1. Choose **Open TIFF folder** and select the exported sample directory.
2. Select frame `t000`.
3. Choose this config:
   `C++/config/biohub_kaggle/BIOHUB_KAGGLE_SHADOW_BASELINE.yaml`.
4. Run **Auto Detect(Cell Lumen)**.

The verified `44b6_0113de3b` frame 0 smoke test produced 115 legacy-filtered
editable cells. The high-recall shadow path retained 156 primary candidates.
This proves format and runtime compatibility, not tracking accuracy. The only
sparse GEFF point at frame 0 was more than the official 7 um matching radius
from the nearest current candidate, so this initial inherited configuration is
not yet a competitive Biohub detector.

## Stream Zarr through Cell Lumen

The production adapter does not need a permanent TIFF copy. It decodes one
time chunk, invokes the existing opt-in C++ shadow command, records the source
Zarr and timepoint, and then deletes the transient TIFF:

```bash
$PY C++/scripts/biohub_kaggle_adapter.py run-shadow SAMPLE.zarr \
  --output-dir OUTPUT_ROOT \
  --celluniverse C++/build/celluniverse \
  --config C++/config/biohub_kaggle/BIOHUB_KAGGLE_SHADOW_BASELINE.yaml \
  --first-frame 0 \
  --last-frame 1
```

Temporal pair feature extraction can later return to the recorded Zarr pixels.
The verified two-frame test produced 6,401 parent/daughter-pair rows. Of these,
473 new temporal-neighborhood rows sampled their bridge intensity directly
from Zarr after the transient TIFF had been deleted.

## Storage

The 203 visible samples contain 20,300 3D frames. Uncompressed uint16 TIFF
would require exactly 170,288,742,400 bytes (158.59 GiB). A 15-frame lossless
Deflate benchmark projected about 91.93 GB (85.62 GiB) on average, with a broad
sample-dependent projection of about 72.55-111.95 GB. This is too close to the
available disk capacity to be safe. Keep Zarr as the canonical dataset and
export only short visualization windows.

## Kaggle runtime target

The local `C++/build/celluniverse` file is a macOS ARM64 Mach-O executable.
Kaggle executes Linux x86_64 binaries, so the local executable cannot run in a
submission notebook. Recompile the same C++ source for Linux x86_64 and package
the resulting ELF executable, compatible shared libraries, config, and adapter
scripts as a Kaggle Dataset input. Building it in a `linux/amd64` container or
Ubuntu CI before submission is more reproducible than spending notebook time
compiling offline.
