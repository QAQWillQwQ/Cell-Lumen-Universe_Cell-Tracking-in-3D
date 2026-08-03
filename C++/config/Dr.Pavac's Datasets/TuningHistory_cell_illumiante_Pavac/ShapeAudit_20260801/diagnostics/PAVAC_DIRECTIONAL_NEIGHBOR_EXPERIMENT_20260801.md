# Direction-aware neighbor constraint experiment, 2026-08-01

This is an offline design experiment. It did not read GT during fitting and did not change C++, YAML, Cell Lumen outputs, or Human CSV files.

## Method

The experiment starts from the saved stable connected support result with the neighbor guard disabled. It uses the exact current Cell Lumen overlap definition: a pair passes when `center distance >= 0.8 * (radius i toward j + radius j toward i)`, which means at most 20% center-line overlap. Every axis is bounded to at least 40% of its no-guard radius.

The current guard gives each conflicting cell one uniform scale for A, B, and C. The directional solver instead minimizes the total squared log change of individual axes under the same pair constraints. Because the derivative of an ellipsoid's center-line radius is largest for axes that contribute to the neighbor direction, the solver shortens those axes first and leaves perpendicular axes closer to their image fit.

A floor-limited pair is geometrically impossible to bring below 20% overlap even with all relevant axes at 0.4. Those pairs are solved to the closest floor-limited geometry and still reported as unresolved.

## Exact reproduction check

Before testing the new solver, the script independently reproduced the current simultaneous uniform scale from each no-guard CSV and compared it with the saved uniform20 CSV. This verifies the paths and the physical formula.

| Frame | Maximum relative radius difference, reproduced vs saved uniform20 |
| --- | ---: |
| pos1_f002 | 0.00000007 |
| pos0_f086 | 0.00000012 |
| pos0_f107 | 0.00000011 |
| pos1_f149 | 0.00000020 |

## Whole-GT shape and physical overlap

A, B, C and volume are median output/GT ratios. RMS is the median per-cell RMS log-axis error. Frame 2 uses the established 18 scaled-pixel center tolerance; frames 86 and 107 use 10; frame 149 uses 18. Centers are identical across the three variants. Pair counts use a 0.00001 numerical tolerance because radii saved to CSV can move an exactly solved 20% pair to 20.00001% after reloading.

| Frame | Variant | N | A | B | C | Volume | RMS | >20% pairs | >30% pairs | Changed cells |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| pos1_f002 | no_guard | 10 | 1.038 | 0.947 | 0.636 | 0.617 | 0.311 | 4 | 3 | 0 |
| pos1_f002 | uniform20 | 10 | 1.038 | 0.947 | 0.582 | 0.617 | 0.366 | 1 | 1 | 5 |
| pos1_f002 | directional20 | 10 | 1.038 | 0.947 | 0.624 | 0.617 | 0.366 | 1 | 1 | 4 |
| pos0_f086 | no_guard | 80 | 1.388 | 1.268 | 1.161 | 1.897 | 0.302 | 5 | 4 | 0 |
| pos0_f086 | uniform20 | 80 | 1.348 | 1.252 | 1.148 | 1.842 | 0.302 | 1 | 1 | 9 |
| pos0_f086 | directional20 | 80 | 1.365 | 1.267 | 1.147 | 1.842 | 0.303 | 1 | 1 | 8 |
| pos0_f107 | no_guard | 98 | 1.017 | 1.015 | 0.989 | 1.071 | 0.164 | 10 | 6 | 0 |
| pos0_f107 | uniform20 | 98 | 0.988 | 1.005 | 0.971 | 0.992 | 0.178 | 1 | 1 | 17 |
| pos0_f107 | directional20 | 98 | 1.001 | 1.010 | 0.973 | 0.992 | 0.166 | 1 | 1 | 17 |
| pos1_f149 | no_guard | 273 | 1.039 | 0.964 | 1.029 | 1.041 | 0.346 | 85 | 70 | 0 |
| pos1_f149 | uniform20 | 273 | 0.959 | 0.892 | 0.961 | 0.812 | 0.363 | 9 | 9 | 141 |
| pos1_f149 | directional20 | 273 | 1.019 | 0.961 | 0.991 | 0.902 | 0.363 | 9 | 9 | 135 |

## Conservative manual-shape targets

Primary contains the 22 demonstrated manual resize targets from frames 86 and 107. Secondary contains frame-2 M011 and the 9 nondefault frame-149 M ellipsoids.

| Target set | Variant | N | A | B | C | Volume | RMS |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| primary | no_guard | 22 | 1.551 | 1.397 | 0.907 | 1.780 | 0.351 |
| primary | uniform20 | 22 | 1.511 | 1.397 | 0.842 | 1.727 | 0.365 |
| primary | directional20 | 22 | 1.551 | 1.397 | 0.842 | 1.727 | 0.365 |
| secondary | no_guard | 10 | 1.034 | 0.876 | 0.998 | 1.032 | 0.185 |
| secondary | uniform20 | 10 | 0.847 | 0.716 | 0.897 | 0.646 | 0.275 |
| secondary | directional20 | 10 | 1.032 | 0.780 | 0.897 | 0.812 | 0.287 |

## Directional scale behavior

| Frame | Conflict pairs | Floor-limited pairs | Changed cells | Median changed A/B/C scales | Minimum A/B/C scales | Solver fallbacks |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| pos1_f002 | 4 | 1 | 4 | 0.590/0.528/0.694 | 0.400/0.400/0.400 | 0 |
| pos0_f086 | 5 | 1 | 8 | 0.987/0.997/0.710 | 0.400/0.400/0.400 | 0 |
| pos0_f107 | 10 | 1 | 17 | 0.970/0.994/0.893 | 0.400/0.400/0.400 | 0 |
| pos1_f149 | 85 | 9 | 135 | 0.990/0.989/0.671 | 0.400/0.400/0.400 | 0 |

## M011 and frame-149 secondary targets

| Frame | GT cell | Variant | A | B | C | Volume | RMS |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| pos1_f002 | M011 | no_guard | 1.152 | 1.151 | 0.853 | 1.131 | 0.147 |
| pos1_f002 | M011 | uniform20 | 1.152 | 1.151 | 0.853 | 1.131 | 0.147 |
| pos1_f002 | M011 | directional20 | 1.152 | 1.151 | 0.853 | 1.131 | 0.147 |
| pos1_f149 | M018 | no_guard | 1.042 | 0.802 | 0.847 | 0.707 | 0.162 |
| pos1_f149 | M021 | no_guard | 0.852 | 0.863 | 0.769 | 0.566 | 0.197 |
| pos1_f149 | M025 | no_guard | 1.027 | 0.890 | 1.358 | 1.241 | 0.190 |
| pos1_f149 | M038 | no_guard | 0.701 | 0.372 | 0.450 | 0.117 | 0.762 |
| pos1_f149 | M057 | no_guard | 0.835 | 0.904 | 1.055 | 0.796 | 0.123 |
| pos1_f149 | M064 | no_guard | 1.303 | 1.046 | 1.176 | 1.603 | 0.181 |
| pos1_f149 | M082 | no_guard | 1.509 | 0.769 | 1.155 | 1.341 | 0.294 |
| pos1_f149 | M094 | no_guard | 1.226 | 1.050 | 0.941 | 1.211 | 0.126 |
| pos1_f149 | M110 | no_guard | 0.859 | 0.776 | 1.399 | 0.932 | 0.259 |
| pos1_f149 | M018 | uniform20 | 0.682 | 0.525 | 0.554 | 0.198 | 0.551 |
| pos1_f149 | M021 | uniform20 | 0.341 | 0.345 | 0.308 | 0.036 | 1.107 |
| pos1_f149 | M025 | uniform20 | 0.757 | 0.656 | 1.000 | 0.496 | 0.292 |
| pos1_f149 | M038 | uniform20 | 0.280 | 0.149 | 0.180 | 0.008 | 1.652 |
| pos1_f149 | M057 | uniform20 | 0.835 | 0.904 | 1.055 | 0.796 | 0.123 |
| pos1_f149 | M064 | uniform20 | 1.303 | 1.046 | 1.176 | 1.603 | 0.181 |
| pos1_f149 | M082 | uniform20 | 0.950 | 0.484 | 0.727 | 0.334 | 0.459 |
| pos1_f149 | M094 | uniform20 | 1.226 | 1.050 | 0.941 | 1.211 | 0.126 |
| pos1_f149 | M110 | uniform20 | 0.859 | 0.776 | 1.399 | 0.932 | 0.259 |
| pos1_f149 | M018 | directional20 | 1.041 | 0.784 | 0.553 | 0.452 | 0.370 |
| pos1_f149 | M021 | directional20 | 0.341 | 0.345 | 0.308 | 0.036 | 1.107 |
| pos1_f149 | M025 | directional20 | 1.024 | 0.602 | 1.229 | 0.758 | 0.316 |
| pos1_f149 | M038 | directional20 | 0.280 | 0.149 | 0.180 | 0.008 | 1.652 |
| pos1_f149 | M057 | directional20 | 0.835 | 0.904 | 1.055 | 0.796 | 0.123 |
| pos1_f149 | M064 | directional20 | 1.303 | 1.046 | 1.176 | 1.603 | 0.181 |
| pos1_f149 | M082 | directional20 | 1.505 | 0.767 | 0.717 | 0.828 | 0.341 |
| pos1_f149 | M094 | directional20 | 1.226 | 1.050 | 0.941 | 1.211 | 0.126 |
| pos1_f149 | M110 | directional20 | 0.859 | 0.776 | 1.399 | 0.932 | 0.259 |

## Objective judgement

Directional primary-target RMS is 0.365, compared with 0.365 for uniform20 and 0.351 with no guard.

Among the 22 primary targets, directional20 is materially better for 1, worse for 1, and effectively unchanged for 20 relative to uniform20. The largest primary regression is pos0_f086 SPIMA_t086_cell_009 with RMS +0.094.

Among the 10 secondary targets, directional20 is materially better for 2, worse for 1, and effectively unchanged for 7. The largest secondary regression is pos1_f149 M025 with RMS +0.024.

**Worth implementing behind a default-false YAML switch for a real C++ regression test, but not as a replacement.** It reaches the same unresolved physical-pair counts as uniform20 with less collateral volume loss, and every component solved without falling back. The target result is mixed rather than universally better, so the saved uniform mode must remain available.

Even if implementation is recommended, this experiment does not authorize replacing the current guard. The safe next step is an opt-in switch followed by the same four-frame and prior-dataset regression suite.

Detailed summary: `PAVAC_DIRECTIONAL_NEIGHBOR_SUMMARY_20260801.csv`

Per-target records: `PAVAC_DIRECTIONAL_NEIGHBOR_TARGETS_20260801.csv`
