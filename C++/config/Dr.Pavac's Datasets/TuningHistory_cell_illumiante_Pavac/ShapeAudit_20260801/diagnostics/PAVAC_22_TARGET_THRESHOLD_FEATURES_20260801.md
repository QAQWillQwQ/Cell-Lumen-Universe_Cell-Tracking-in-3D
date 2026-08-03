# Pavac 22 target local threshold evidence, 2026-08-01

This is a read-only diagnostic. Human CSV files were used only after detection for shape error measurement.

## Result

High threshold has lower RMS error for **16/22** targets; standard threshold is better for **6/22**.

The saved logs do not contain the exact ellipsoid immediately before the stable-support pass. Therefore `old_a/b/c` and the normalized neighbor distance use the closest saved pre-experiment baseline available: v028 for frame 86 and v009 for frame 107. They are useful proxies, not exact same-run internal inputs.

## Group feature overlap

| Feature | High preferred median [min, max] | Standard preferred median [min, max] |
| --- | ---: | ---: |
| meanI | 85.047 [66.083, 218.510] | 236.838 [79.072, 505.130] |
| top10MinusShell | 124.029 [74.652, 609.676] | 229.493 [106.245, 782.672] |
| segmentation_voxels | 2829.500 [1536.000, 7004.000] | 2083.000 [1090.000, 4445.000] |
| stable_support_voxels_standard | 1869.500 [874.000, 7751.000] | 1000.000 [444.000, 2295.000] |
| support_ratio_high_over_standard | 0.543 [0.392, 0.785] | 0.683 [0.471, 0.755] |
| support_standard_over_old_volume | 0.612 [0.252, 1.653] | 1.783 [0.513, 3.156] |
| old_volume_proxy | 3301.918 [1200.359, 8271.506] | 514.711 [140.699, 4473.123] |
| nearest_distance_scaled_px | 32.359 [19.262, 39.426] | 15.672 [1.976, 29.959] |
| nearest_normalized_distance_old_directional | 1.079 [0.694, 1.581] | 0.935 [0.111, 1.113] |
| high_c_shrink_relative_to_xy | 1.022 [0.928, 1.206] | 0.972 [0.835, 1.029] |

## Best one-feature thresholds on these 22 cells

These are descriptive in-sample thresholds, not validated rules. With only 22 selected cells, apparent accuracy can overfit.

| Feature | Apparent accuracy | Rule for high threshold | Misclassified targets |
| --- | ---: | --- | --- |
| old_volume_proxy | 21/22 (95.5%) | >= 1127 | SPIMA_t086_cell_008 |
| meanI | 20/22 (90.9%) | <= 143.4 | SPIMA_t086_cell_008, SPIMA_t086_cell_030 |
| nearest_distance_scaled_px | 20/22 (90.9%) | >= 18.21 | SPIMA_t086_cell_008, SPIMA_t107_cell_073 |
| nearest_normalized_distance_old_directional | 19/22 (86.4%) | >= 0.9745 | SPIMA_t086_cell_009, SPIMA_t107_cell_073, SPIMA_t107_cell_092 |
| stable_support_voxels_standard | 19/22 (86.4%) | >= 838.5 | SPIMA_t086_cell_008, SPIMA_t086_cell_019, M001 |
| support_standard_over_old_volume | 19/22 (86.4%) | <= 1.492 | SPIMA_t086_cell_008, SPIMA_t086_cell_019, SPIMA_t086_cell_030 |
| top10MinusShell | 19/22 (86.4%) | <= 213.3 | SPIMA_t086_cell_008, SPIMA_t086_cell_030, SPIMA_t107_cell_049 |
| high_c_shrink_relative_to_xy | 18/22 (81.8%) | >= 0.897 | SPIMA_t086_cell_019, SPIMA_t107_cell_056, SPIMA_t107_cell_073, M001 |
| segmentation_voxels | 17/22 (77.3%) | >= 1313 | SPIMA_t086_cell_008, SPIMA_t086_cell_019, SPIMA_t107_cell_056, SPIMA_t107_cell_073, SPIMA_t107_cell_092 |
| support_ratio_high_over_standard | 17/22 (77.3%) | <= 0.7127 | SPIMA_t086_cell_008, SPIMA_t086_cell_030, SPIMA_t086_cell_051, SPIMA_t107_cell_073, SPIMA_t107_cell_092 |

## Evidence-based conclusion

A strong candidate separator exists in this small audit: `old_volume_proxy` reaches 21/22. It still requires held-out frame validation before runtime use.

## Cross-frame check for the apparent old-size separator

- Train on pos0_f086, test on pos0_f107: 5/6 correct; errors: SPIMA_t107_cell_049.
- Train on pos0_f107, test on pos0_f086: 14/16 correct; errors: SPIMA_t086_cell_008, SPIMA_t086_cell_019.

The combined 21/22 size split is therefore not a clean held-out result. The exact pre-support ellipsoid was not logged, the proxy is itself an older algorithm output, and target preference is imbalanced by frame (14/16 high in frame 86 but only 2/6 high in frame 107). Old local size is the strongest lead, but it is not yet safe as a hard runtime gate.

A safer next design is to evaluate both connected supports and choose using multi-level stability, boundary contact, centroid drift, and neighbor feasibility together. The choice should remain image-only and default off until held-out GT frames confirm it.

Detailed cell data: `PAVAC_22_TARGET_THRESHOLD_FEATURES_20260801.csv`.
