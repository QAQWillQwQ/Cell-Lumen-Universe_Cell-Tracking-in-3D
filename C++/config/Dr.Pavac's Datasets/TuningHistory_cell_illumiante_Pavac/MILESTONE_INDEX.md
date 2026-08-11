# Pavac Cell Lumen 里程碑索引

更新日期：2026-08-09

本文件只标记有可靠实验输出或明确历史价值的参数。`⚜️` 表示当前最佳，`🟣` 表示曾经跨过关键门槛的历史里程碑。没有可靠运行记录的历史 YAML 不根据文件名猜测结果。

外置硬盘输出根目录：

`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset`

## 2026-08-09 活动阶段证据入口

- `VERIFIED_ACTIVE_RESULTS.csv` 只收录已有验证文件证明的结果。
- `ACTIVE_YAML_OUTPUT_MANIFEST.csv` 记录新阶段 YAML 与 `run.log` 的精确对应。
- `ACTIVE_YAML_COVERAGE.md` 列出没有持久化输出证据的 YAML。
- `00_verified_links` 提供带 `GT/Miss/Extra` 的只读别名，原始 YAML 文件名与版本号不变。

当前 original 低质量交付 YAML 是
`../Original_LowQuiality_Dataset/Cell_illuminate_yaml/🟣LowQualityTailRoute_08082026.1822.yaml`。
挂载输出中尚未找到它的精确 `run.log + initial.csv + validation` 组合，因此本索引不根据对话记忆填写中心数字。它保持 `unmapped`，等待持久化证据补齐。

## ⚜️ 2026-08-04 当前最佳

现在不存在一个对所有 Pavac 数据集共用且会被继续覆盖的“唯一 YAML”。为避免修复 Pos8 时静默改变 Pos7，入口按数据集拥有：

| 数据集 | 可直接调用的入口 | SHA256 | 已验证结果 |
| --- | --- | --- | --- |
| Pos0、Pos1 | `../Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml` | `841a1a4dcd80060f61ecd78049695722b92e812bc161b18db00d911977400f08` | 21 帧，854/854，0 missing，92 unmatched；当前二进制输出与 v019 冻结 CSV 21/21 byte-identical |
| Pos7 | `../Pos7/⚜️CellLuminate_GeneralizedRecallShape_08042026.0147.yaml` | `fba1d72f372d15adc300061092572f6fe84cd11f606302d068f1fe8994e9f576` | 4 帧，56/56，0 missing，5 unmatched |
| Pos8 | `../Pos8/⚜️CellLuminate_GeneralizedRecallShape_08042026.0147.yaml` | `b92da3d22b6a50b168558356e44640cf36bb1d9f681e2ab200826aed040b9fc3` | 5 帧，214/214，0 missing，8 unmatched |
| 倾斜长椭球审核 | `11_shape/PAVAC_v037_shape_stable_support_v021_long_axis_first_20260803.yaml` | `3bbc2dcff6cb4141d6d71fbdcf5f4bc0a6cebfe3babb01ca5fb2fa98bb7d9597` | Pos7 f33：25 个细胞中 21 个非零旋转；15/15 个显著长椭球长轴通过独立像素审核 |

合并中心结果：30 个当前 GT 帧、1,124 个 GT 中心、1,124 matched、0 missing、105 unmatched detections。去除明确未完成的 Pos1 frame 149 后为 29 帧、849/849、0 missing、43 unmatched。匹配规则为一对一、18 scaled pixel、Z scale 4、dense fraction 0，并使用最大匹配数内的最小总距离配对。

最终 C++ 二进制 SHA256：

`1626e46be0a89d3e5e1efd389f25463a2c9519da7c0e6ce43a54b2897f544751`

Pos7/Pos8 直接回归证据：

`Regression/20260804_pos78_dataset_owned_yaml_direct_all9`

Pos0/Pos1 与 C. elegans 兼容性证据：

`Regression/20260804_legacy_pos0_pos1_current1626e46b_all21`

Pos7/Pos8 入口都只继承冻结的 Pos1 独立参数，并在自己的文件中完整重复适配开关。新算法开关在代码默认值中全部为 `false`，只有数据集 YAML 明确启用才影响流程。

### 2026-08-04 关键实现里程碑

| 阶段 | 参数/代码入口 | 可靠结论 |
| --- | --- | --- |
| code 6 失败兜底 | `seededWatershedFallbackWhenPercentileEmptyEnabled` | Pos7 f3、Pos8 f6 从无有效连通域异常改为正常退出；只在全部 percentile 分支为空时复用已有 seeded watershed |
| 暗小近邻召回 | `finalZProfileRescuePeakPairEvidenceEnabled` | 以双峰平衡、峰距和谷显著性作为图像证据，恢复 Pos8 f5 的近邻子细胞；没有读取 GT |
| 密度保护 | `signalDensityDisableFinalZProfileRescueAtBlend` 与 dense FCB ratio | 通过实时信号密度关闭拥挤帧的稀疏救援并收紧合并距离；没有按帧编号硬编码 |
| 长轴优先 PCA | v021 | 长轴稳定但横截面两个轴不稳定时保留可信方向，并以等横轴的体积保持椭球表达不确定性 |
| Studio 物理到体素几何 | `physical_ellipsoid_to_raw_coordinates` | 修复旋转椭球在 Z 非等距体素下不能只缩放 C 半径的问题；完整协方差变换后再分解 |

## ⚜️ 2026-08-01 Pos0/Pos1 历史最佳

### 独立 YAML

可直接调用：

`../Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

历史归档副本：

`01_best_history/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`

两个文件在 2026-08-01 验收时的 SHA256 均为：

`cd37fa3e82954bc7f0bc498f56a0a0675513134097a039b30029baced33598d2`

2026-08-04 为该独立 YAML 增加了默认关闭路径的显式 opt-in（用于仅在所有 percentile 结果为空时修复 code 6），因此当前文件 SHA 已变为上表的 `841a...`。在当前二进制上直接重跑 21 帧后，21 个中心 CSV 仍与这套 v019 历史输出逐字节一致。

独立 YAML 不含 `base_config`。2026-08-01 版本与 v019 参数链递归解析后的配置完全相等；当前版本只在此基础上显式启用了新的空-percentile 安全兜底，且 21 帧实际输出没有变化。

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
| 密度拥有谷值 | `01_best_history/🟣CellLuminate_DensityOwnedValley_08012026.2106.yaml` 与 `11_shape/🟣PAVAC_v037_shape_stable_support_v014_density_owned_valley_directional20_20260801.yaml` | `Regression/🟣20260801_v037_shape_v014_density_owned_valley_all21_GT854_Miss0_Extra124` | GT 扩展到 21 帧、854 个中心后仍保持零漏检；unmatched 从 v011 的 169 降到 124。 |
| Pos0 自适应中心基础 | `07_pos0_center/center_stage_sweep_20260731/🟣POS0_v037_center_density055_to150_zero_miss_20260801.yaml` | `Diagnostics/🟣20260801_v037_density055_to150_zero_miss` | 通过图像密度自动调节候选召回和中心移动范围，成为后续 21 帧统一参数的中心基础。 |
| 稳定连通支撑形体 | `11_shape/🟣PAVAC_v037_shape_stable_support_v011_wide_midpoint_directional20_20260801.yaml` | `Regression/🟣20260801_v037_shape_v011_wide_midpoint_directional20_all21_GT854_Miss0_Extra169` | 第一套完整 21 帧、零漏检且启用稳定三维支撑形体的回归。 |
| 分离证据传递 | `11_shape/🟣PAVAC_v037_shape_stable_support_v018_density_owned_valley_mutual_separation_transfer_20260801.yaml` | `Regression/🟣20260801_v037_shape_v018_mutual_separation_transfer_all21_GT854_Miss0_Extra97` | 保持 854/854 的同时，把 unmatched 从 124 进一步降到 97。 |
| 最佳参数链 | `11_shape/🟣PAVAC_v037_shape_stable_support_v019_density_owned_valley_mutual_density_transfer_20260801.yaml` | 与上面的 `⚜️` 完整输出相同 | 将拥有谷值证据限制到足够密集的图像区域，得到当时 0 missing、92 unmatched 的最好平衡；当前仍是 Pos0/Pos1 冻结基线。 |

## 没有被提升为里程碑的实验

- `PAVAC_v037_shape_stable_support_v017_density_owned_valley_mutual_evidence_transfer_20260801.yaml` 在 18 像素规则下仍有 1 missing，因此不标记。
- `PAVAC_v037_shape_stable_support_v020_full_pca_phase1_20260801.yaml` 是实验版本。它没有改善 22 个高可信人工形体目标，因此不标记为最佳或里程碑。
- 其余历史 YAML 保留原始版本号与名称。没有可靠结果记录时，索引不会猜测 missing 或 extra。
