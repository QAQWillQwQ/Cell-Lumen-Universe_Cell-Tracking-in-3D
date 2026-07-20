# Experiment audit: 6bba_0e7c0d07

All nine YAML files in this directory have a selected structured evaluation in
`CONFIG_RENAME_AUDIT.csv`. EXP060-EXP063 reused the selected EXP053, EXP057,
and EXP059 settings to prove reproducibility; they did not create four new
parameter files.

The filename metric for a reused YAML is its direct ablation result. The audit
table explicitly notes later reproduction runs so a combination-stage result
is never attributed to a single branch configuration.

The frozen standalone pipeline is under `../../Best/6bba_0e7c0d07/`. It
contains both pruned foreground branches, merge rules, temporal geometry, and
the final digest without depending on these archived files.
