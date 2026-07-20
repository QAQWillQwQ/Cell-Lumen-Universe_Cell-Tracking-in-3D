# Biohub sample 6bba_0e7c0d07

## Final entry

Use only this YAML for the frozen final candidate pipeline:

```text
6bba_0e7c0d07_Best_EXP063_Miss0_Extra158.00Pct_pruned_boundary_temporal_geometry_repro.yaml
```

It contains both foreground branches, merge settings, temporal-geometry
settings, expected candidate counts, and the frozen candidate digest. Run it
through `C++/scripts/run_biohub_candidate_pipeline.py`.

Validate the complete entry and all required read-only inputs without creating
new candidate files:

```bash
/opt/anaconda3/envs/napari/bin/python \
  C++/scripts/run_biohub_candidate_pipeline.py \
  --config C++/config/biohub_kaggle/Best/6bba_0e7c0d07/6bba_0e7c0d07_Best_EXP063_Miss0_Extra158.00Pct_pruned_boundary_temporal_geometry_repro.yaml \
  --sample-zarr '/Volumes/T9/🦠Cell Universe/💿Data/Biohub - Cell Tracking During Development/_archive/biohub-cell-tracking-during-development/train/6bba_0e7c0d07.zarr' \
  --shadow-root '/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/🟣Biohub_Kaggle_Data/0717_exp040_transfer_6bba_0c7fa718_yaml_to_6bba_0e7c0d07_f000_099/6bba_0e7c0d07/cell_lumen_shadow' \
  --base-final-root '/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/🟣Biohub_Kaggle_Data/0717_exp042_transfer_temporal_motion_6bba_0e7c0d07_f000_099/6bba_0e7c0d07/temporal_motion_candidate_cells' \
  --output-dir '/private/tmp/biohub_6bba_0e7c0d07_pipeline_validate' \
  --geff '/Volumes/T9/🦠Cell Universe/💿Data/Biohub - Cell Tracking During Development/_archive/biohub-cell-tracking-during-development/train/6bba_0e7c0d07.geff' \
  --validate-only
```

Remove `--validate-only` and select a new, nonexistent output directory for a
full independent run. The runner refuses to overwrite an existing directory,
creates per-stage logs/config snapshots, verifies every frozen candidate
count, verifies the final location-independent SHA-256 digest, and optionally
runs GEFF evaluation only after inference has finished.

## Historical experiment configs

Historical EXP045-EXP059 YAMLs now live under
`../../experiments/6bba_0e7c0d07/`. Their `CONFIG_RENAME_AUDIT.csv` preserves
the old path, new path, selected direct run, and measured result. They are not
dependencies of this final entry and must not be selected for a normal final
run.

Old output manifests remain immutable and therefore still contain the former
absolute config paths. Use the rename audit as the authoritative translation
instead of editing historical manifests.
