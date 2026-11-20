# Native history module validation

The native library preserves contact scene choice, persistent scene choice,
coefficient support checks, and traversal of observed historical identities.
It does not replace candidate generation, scene construction, the frame
scheduler, or final CSV delivery. Existing mixed runs remain unchanged.

`policy_validation.json` binds 48 contact decisions, 27 persistent decisions,
and 38 historical traversal cases to the original Python sources. All 113
requests matched exactly. The separate traversal test executable uses captured
callbacks only to verify traversal; the production CLI does not accept fake
basin scores. Native contracts also cover input and output independence,
malformed history, and propagation of image IO and allocation failures.

`cli_validation.json` binds 16 additional production CLI checks. Two of these
load real generated TIFF stacks, traverse frame 2 then frame 1, and compare the
complete audit with the original Python implementation. The remaining checks
reject invalid budgets, insufficient memory, absent historical frames, absent
TIFF files, nonboolean feature flags, invalid coefficient dimensions, integer
count overflow, and failed output writes. Relative TIFF paths resolve against the
request file, and unrelated frames are not loaded.

The `history` operation receives `lineage`, `frame`, `parents`, `indices`,
`spacing`, optional `observed_division_endpoints`, and an `images` mapping from
frame strings to `{ "tiff": "path" }`. It caches at most one decoded image.
`image_input_limit_bytes` must be a positive integer and defaults to 512 MiB.
That limit covers the decoded TIFF and bounded loading workspace; the basin
workspace and other process memory are separate. Resource failures return
nonzero and must never be interpreted as absence of historical separation.

The native basin kernel has its own source and validation receipt under
`../native_basin_20261119`. `receipt.json` lists promoted source hashes and
reference Python hashes. Repository integration is verified separately from
the external development binaries used for these module comparisons.
