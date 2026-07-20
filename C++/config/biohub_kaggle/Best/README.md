# Frozen Biohub BEST configurations

Each dataset directory contains exactly one frozen production YAML. Filename
format:

```text
dataset_Best_EXP###_Miss#_Extra##.##Pct_method.yaml
```

`Extra##.##Pct` is `(candidate_count - estimated_number_of_nodes) /
estimated_number_of_nodes * 100`. It measures candidate burden relative to the
metadata estimate; it is not a false-positive percentage because GEFF labels
are sparse.

Historical experiment configurations remain under `../experiments/`.
