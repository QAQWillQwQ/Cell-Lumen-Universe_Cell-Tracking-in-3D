# Pavac Cell Lumen archive audit

Audit date: 2026-08-09

## Completion result

The first active-history organization pass is complete. No algorithm source,
YAML parameter value, Human GT file, or detection output was changed. Existing
output directories were not moved. No real TIFF or synthetic TIFF was created.

The catalog contains 375 experiment YAML files. Three flattened compatibility
entries are additionally preserved in `01_best_history`, giving 378 physical
YAML files in the archive. Verification-only symbolic links are not counted as
experiments.

| Category | Experiment YAML | Purpose |
| --- | ---: | --- |
| `01_best_history` | 8 | Historical best snapshots |
| `01_best_history` compatibility entries | 3 | Flattened entry copies, excluded from experiment total |
| `02_early_mid` | 50 | Pos1 early and middle tuning |
| `03_f149_sequence` | 70 | Sequential f149 tuning |
| `04_f149_tests` | 64 | Focused f149 tests |
| `05_audits` | 13 | Candidate and cleanup audits |
| `06_live_tests` | 12 | Connected-body live tests |
| `07_pos0_center` | 40 | Pos0 center recovery |
| `08_pos7&8` | 33 | Pos7/8 recall and density tuning |
| `09_unified&pos5` | 39 | Unified routing and Pos5 experiments |
| `10_original_lowQ` | 24 | Original low-quality experiments |
| `11_shape` | 22 | Connected support and PCA shape work |
| **Experiment total** | **375** | Compatibility entries excluded |
| **Physical YAML total** | **378** | Experiment total plus three entries |

## Filename and path preservation

The four renamed categories retain every original YAML basename and version
identifier. Comparison with the Git version before organization produced:

- `08_pos7_pos8` to `08_pos7&8`: 33/33 files present, 0 YAML byte mismatch.
- `09_unified` to `09_unified&pos5`: 39/39 files present, 0 YAML byte mismatch.
- `10_original_low_quality` to `10_original_lowQ`: 24/24 files present, 0 YAML byte mismatch.
- `ShapeAudit_20260801` to `11_shape`: 18/18 tracked historical YAML files present, 0 YAML byte mismatch. Four later untracked YAML files are also retained, giving 22 current shape YAML files.

All main indexes use the new category paths. The only old folder names left are
the four intentional old-to-new rows in `ORGANIZATION_LOG.md`.

## Dependency and link integrity

The callable Pavac config graph, including compatibility entry paths and
excluding verification aliases, contains 372 `base_config` edges. Broken
edges: 0.

Three baseline compatibility links preserve existing Pos1 paths:

1. `../Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`
   points to `01_best_history/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`.
2. `../Pos1/CellLuminate_DensityTailRouting_08042026.1313.yaml`
   points to `01_best_history/CellLuminate_DensityTailRouting_08042026.1313.yaml`.
3. `../Pos1/CellLuminate_RecallDensityShape_08042026.1204.yaml`
   points to `01_best_history/CellLuminate_RecallDensityShape_08042026.1204.yaml`.

All five YAML verification aliases, all three output verification aliases, and
all three Pos1 compatibility links resolve successfully: 11/11 valid.

## YAML to output evidence

`ACTIVE_YAML_OUTPUT_MANIFEST.csv` inspects 104 active-stage YAML files.

- 31 YAML files have an exact persistent `run.log` mapping.
- Those mappings cover 115 exact output leaf directories.
- 39 frame rows include `gt`, `detected`, `matched`, `missing`, and `extra`
  copied from saved validation records.
- 73 YAML files remain explicitly `unmapped`.
- No current temporary-only mapping exists.

The complete 73-item list is in `ACTIVE_YAML_COVERAGE.md`. Its category split
is exact:

| Unmapped group | Count | Reason |
| --- | ---: | --- |
| Current or renamed standalone entries | 6 | No mounted run log names the exact current filename; separately verified aggregate entries remain in `VERIFIED_ACTIVE_RESULTS.csv` where applicable |
| `08_pos7&8` | 7 | No exact persistent or current temporary run log found |
| `09_unified&pos5` | 36 | No exact persistent or current temporary run log found |
| `10_original_lowQ` | 24 | Original experiments were temporary and their run directories are no longer present |
| **Total** | **73** | No path or metric reconstructed from memory |

`unmapped` does not assert that an experiment was never run. It states only
that the currently mounted evidence cannot prove an exact YAML-to-output link.

## Verified result scope

`VERIFIED_ACTIVE_RESULTS.csv` stores nine aggregate evidence rows. The two main
persisted active results are:

- Unified v002: 30 frames, 1124/1124 matched, 0 missing, 103 extra under the
  saved 18-pixel, Z-scale-4 validation rule.
- Pos7/8 v040: 9 frames, 270/270 matched, 0 missing, 13 extra under the saved
  18-pixel, Z-scale-4 validation rule.

These numbers are tied to saved validation files and exact output directories.
The current `🟣LowQualityTailRoute_08082026.1822.yaml` remains unmapped because
its temporary output was not preserved with a matching run log and validation
record. No remembered original-data result was written into a filename.

## Index integrity

- `OUTPUT_INDEX.csv`: 396 rows; every non-empty current YAML target exists.
- `RESULTS_INDEX.csv`: 159 rows; every non-empty config target exists.
- `ACTIVE_YAML_OUTPUT_MANIFEST.csv`: 188 rows; every YAML target exists, every
  persistent output target exists, and every listed validation record exists.
- Old category references in the eight active indexes: 0.
- Intentional old-to-new history references in `ORGANIZATION_LOG.md`: 4.

## Remaining evidence gaps

The archive organization is complete, but evidence cannot be recreated for the
73 unmapped YAML files without their original run directories. Future runs
should save `run.log`, `initial.csv`, and the post-run validation report under a
persistent output directory. `refresh_active_manifest.py` can then refresh the
mapping without changing any result or YAML parameter.
