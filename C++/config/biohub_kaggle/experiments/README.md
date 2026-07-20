# Biohub experiment configuration archive

Experiment YAMLs are grouped by sample and named as:

```text
EXP###_Miss#_ExtraEst+N_method_or_outcome.yaml
```

`Miss` is the number of unmatched sparse GEFF centers at the official 7 um
matching radius. `ExtraEst` is candidate count minus the metadata node-count
estimate, proportionally scaled for partial frame intervals. It is a workload
proxy, not a measured false-positive count, because GEFF annotations are
sparse.

Each sample directory contains `CONFIG_RENAME_AUDIT.csv`. That table is the
authoritative old-name to new-name mapping and records the exact structured
evaluation selected for the filename. When one YAML was reused by later
pipelines, the filename uses its own direct ablation result; downstream reuse
is documented separately and does not overwrite the original attribution.

Only the YAMLs under `../Best/<sample-id>/` are frozen production entries.
Archived experiment YAMLs remain executable for reproducibility, but are not
production dependencies.
