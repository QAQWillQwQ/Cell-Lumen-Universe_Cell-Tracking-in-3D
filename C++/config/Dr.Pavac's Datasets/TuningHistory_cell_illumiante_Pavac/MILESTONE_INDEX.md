# Pavac Cell Lumen 里程碑索引

更新日期：2026-08-03

本文件只标记有可靠实验输出或明确历史价值的参数。`⚜️` 表示当前最佳，`🟣` 表示曾经跨过关键门槛的历史里程碑。没有可靠运行记录的历史 YAML 不根据文件名猜测结果。

外置硬盘输出根目录：

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset`

## ⚜️ 当前最佳

### 独立 YAML

可直接调用：

`../Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

历史归档副本：

`01_best_history/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

两个文件的 SHA256 均为：

`cd37fa3e82954bc7f0bc498f56a0a0675513134097a039b30029baced33598d2`

独立 YAML 不含 `base_config`。它与 v019 参数链递归解析后的配置完全相等。

### 完整运行输出

`Regression/⚜️20260801_v037_shape_v019_mutual_density_transfer_all21_GT854_Miss0_Extra92`

验收结果：21 个 GT 帧，854 个 GT 中心，854 matched，0 missing，92 unmatched detections。验收规则为一对一匹配、18 个缩放像素、Z 比例 4、dense fraction 0。

重要证据边界：上述 21 帧日志直接记录的是 v019 参数链。独立 YAML 是随后将该参数链完整展开得到的文件，并通过解析后逐字段相等检查；没有伪造为“独立 YAML 直接跑过 21 帧”。

形体结果：在 22 个高可信人工缩放目标上，旧方案的 A/B/C 中位比为 1.657/1.509/0.974，体积中位比 2.596，RMS 对数轴误差 0.443。当前 v019 为 1.344/1.211/0.758，体积中位比 1.087，RMS 0.317。XY 和总体体积明显改善，但 Z 半径仍偏小，尤其 Pos0 frame 107。

## 🟣 历史里程碑

| 阶段 | YAML | 对应实际输出 | 可靠结论 |
| --- | --- | --- | --- |
| 早中期起点 | `01_best_history/🟣POS1_best_20260728.0705.yaml` | `Pos1_output/02_early_mid/🟣20260728_0705_early_mid_milestone_runs` | 第一套在 Pavac 前期和中期较稳定的独立参数；不是最终零漏检版本。 |
| frame 149 召回 | `01_best_history/🟣POS1_best_20260729.2224.yaml` | `Pos1_output/🟣20260729_frame149_final_best_2224_GT275_Miss0_Extra62` | frame 149 在 18 像素规则下首次达到 275/275，0 missing；GT 明确未完成，62 unmatched 不等于 62 个已证实假阳性。 |
| 全局中心基础 | `01_best_history/🟣POS1_best_20260730.2113.yaml` | `Pos1_output/🟣20260730_v135_deep_overlap_peak_guard_regression_GT594_Miss0_Extra90` 与 `Pos0_output/🟣20260730_v135_deep_overlap_peak_guard_regression_GT82_Miss0_Extra8` | 当时全部 676 个已知 GT 中心零漏检，合计 98 unmatched。 |
| 连通亮团里程碑 | `01_best_history/🟣POS1_best_20260731.0218.yaml` | `Pos1_output/🟣20260731_final_standalone_v142_regression_GT319_Miss0_Extra7`、`Pos0_output/🟣20260731_final_standalone_v142_regression_GT82_Miss0_Extra3`、`Pos1_output/🟣20260731_final_standalone_v142_f149_GT275_Miss0_Extra62` | 676/676，0 missing，72 unmatched。frame 25 达到 18/18、0 extra。 |
| 密度拥有谷值 | `01_best_history/🟣CellLuminate_DensityOwnedValley_08012026.2106.yaml` 与 `ShapeAudit_20260801/🟣PAVAC_v037_shape_stable_support_v014_density_owned_valley_directional20_20260801.yaml` | `Regression/🟣20260801_v037_shape_v014_density_owned_valley_all21_GT854_Miss0_Extra124` | GT 扩展到 21 帧、854 个中心后仍保持零漏检；unmatched 从 v011 的 169 降到 124。 |
| Pos0 自适应中心基础 | `07_pos0_center/center_stage_sweep_20260731/🟣POS0_v037_center_density055_to150_zero_miss_20260801.yaml` | `Diagnostics/🟣20260801_v037_density055_to150_zero_miss` | 通过图像密度自动调节候选召回和中心移动范围，成为后续 21 帧统一参数的中心基础。 |
| 稳定连通支撑形体 | `ShapeAudit_20260801/🟣PAVAC_v037_shape_stable_support_v011_wide_midpoint_directional20_20260801.yaml` | `Regression/🟣20260801_v037_shape_v011_wide_midpoint_directional20_all21_GT854_Miss0_Extra169` | 第一套完整 21 帧、零漏检且启用稳定三维支撑形体的回归。 |
| 分离证据传递 | `ShapeAudit_20260801/🟣PAVAC_v037_shape_stable_support_v018_density_owned_valley_mutual_separation_transfer_20260801.yaml` | `Regression/🟣20260801_v037_shape_v018_mutual_separation_transfer_all21_GT854_Miss0_Extra97` | 保持 854/854 的同时，把 unmatched 从 124 进一步降到 97。 |
| 最佳参数链 | `ShapeAudit_20260801/🟣PAVAC_v037_shape_stable_support_v019_density_owned_valley_mutual_density_transfer_20260801.yaml` | 与上面的 `⚜️` 完整输出相同 | 将拥有谷值证据限制到足够密集的图像区域，得到当前 0 missing、92 unmatched 的最好平衡。 |

## 没有被提升为里程碑的实验

- `PAVAC_v037_shape_stable_support_v017_density_owned_valley_mutual_evidence_transfer_20260801.yaml` 在 18 像素规则下仍有 1 missing，因此不标记。
- `PAVAC_v037_shape_stable_support_v020_full_pca_phase1_20260801.yaml` 是实验版本。它没有改善 22 个高可信人工形体目标，因此不标记为最佳或里程碑。
- 其余历史 YAML 保留原始版本号与名称。没有可靠结果记录时，索引不会猜测 missing 或 extra。

