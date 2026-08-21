# Drosophila Melanogaster CellLumen Tuning

This folder stores dataset-specific YAMLs and helper scripts for raw CellLumen tuning only.

Current constraints:

- Do not modify C++ source for this tuning pass without explicit permission.
- The 2026-08-21 zero-miss-first outputs are under
  `/Volumes/T9/🦠Cell Universe/🟣Output/Drosophila_ZeroMissFirst_20260821`.
- Use `CELLUNIVERSE_CELL_LUMEN_SKIP_TIFF=1` during parameter sweeps to avoid large preview TIFF output.

Current representative-frame probe:

- `config_drosophila_cell_lumen_v017_fine_scale_deep_valley_probe.yaml`
- Full protocol, hashes, comparison and promotion gate:
  `ZERO_MISS_FIRST_EXPERIMENT_LOG_20260821.md`
- It is not a best config until all 100 sequence/frame combinations pass.

Dataset notes from initial inspection:

- Sequences: `01` and `02`, frames `0..49`.
- Raw frame shape: `125 x 603 x 1272`, `uint16`.
- TIFF metadata implies approximate `z_scaling: 5.0`.
- GT TRA labels are sparse center markers, not full cell volumes. Each sampled label has exactly `75` voxels.
- A detection unmatched to sparse TRA must not be counted automatically as a
  biological extra; visible raw nuclei outside the tracked subset still exist.
- `01_GT/TRA/man_track.txt`: 189 tracks, all `0..49`, all parent `0`.
- `02_GT/TRA/man_track.txt`: 203 tracks, all `0..49`, all parent `0`.
- Therefore explicit GT lineage divisions in the provided TRA files: `0`.
