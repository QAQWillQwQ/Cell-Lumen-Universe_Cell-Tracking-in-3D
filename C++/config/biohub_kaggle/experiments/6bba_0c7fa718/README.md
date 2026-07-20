# Experiment audit: 6bba_0c7fa718

All 26 YAML files in this directory have a selected structured evaluation in
`CONFIG_RENAME_AUDIT.csv`. The table records the former filename, current
filename, exact output directory, frame interval, candidate mode, candidate
count, estimated-count difference, and sparse-GEFF recall.

EXP002-EXP016 are 0-19 ablations, so `estimated_nodes=2730` is the 20/100
proportional share of the full 13,650 metadata estimate. EXP022-EXP034 cover
0-99 and use the full estimate. `ExtraEst` is not a false-positive count.

The frozen production result is EXP036, not an additional tuning YAML. Its
standalone entry is under `../../Best/6bba_0c7fa718/` and reproduces
704/704 sparse-GEFF recall with 19,768 candidates.
