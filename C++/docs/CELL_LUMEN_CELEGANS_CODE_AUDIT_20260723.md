# Cell Lumen（C. elegans 默认 profile）代码与 YAML 审计

审计日期：2026-07-23  
审计对象：`C++/config/C.elegans developing embryo/Concentrated/C_elegans_DensityAuto_Best.yaml`  
默认 profile：`F001_084_cell_lumen_v107_density_guarded_no_miss`  
主要实现：`C++/src/CellLumen.cpp`、`C++/src/main.cpp`、`C++/includes/ConfigTypes.hpp`

## 0. 结论先行

1. **Cell Lumen 不是细胞追踪算法。**它在一张 3D 体数据（一个时间帧）内产生一组高召回的候选中心、半径和亮度统计。帧间匹配、细胞移动、分裂、谱系、随机优化和物理规则属于 Cell Universe，均不在本报告的 Cell Lumen 流程内。
2. 该 YAML 的 standalone `--cell-lumen` 实际加载顶层 wrapper 指定的默认 profile，即 `F001_084_cell_lumen_v107_density_guarded_no_miss.expanded_config`。**standalone 路径不会在 4 个 density profile 之间逐帧切换**；动态 density-profile switching 是完整 Cell Universe 运行路径的能力。
3. 但是 Cell Lumen 内部还存在一个与上述 profile switching 不同的 `inferDatasetProfile(imageFile)` 路径名识别器。输入路径含 `FLUO-N3DH-CE` 时会令 `activeProfile.label=celegans_embryo`。本 YAML 又显式覆盖了主要 seed/dedup 参数，所以这一步对本 profile 的主要数值影响有限，但它证明 standalone Cell Lumen 并非完全没有任何 dataset-specific 逻辑。
4. C. elegans 默认 profile 的实际候选链为：

   `raw TIFF → primary seeded-watershed variant → 12 组 raw-percentile connected-component 候选 → density switch 选回 primary watershed → LowRescue 再跑一次更宽松的 watershed → 5 px 去重 → XY 局部亮度质心修正 → 正向 Z-column 修正 → bright-pair midpoint rescue（有 count gate）→ initial-prior cluster collapse → post-collapse Z-peak split（有 count gate）→ Z-profile rescue → CSV`

5. `percentile candidate`、`LowRescue`、`final...` 后处理和 `initialPrior...collapse` 全都直接位于 `CellLumen::detectCellsInVolume()` 内，因此在现有代码结构下它们确实属于 Cell Lumen 候选检测器，而不是 Cell Universe 主跟踪流程。
6. **Seeded watershed 不是本项目发明的理论。**当前实现也不是 Vincent–Soille immersion watershed 或 OpenCV `cv::watershed` 的照搬，而是项目自写的 3D marker-controlled competitive priority region growing（可称 watershed-inspired / seeded-watershed variant）。
7. 从源码与 Git 历史看，没有发现第三方 watershed 源码、`cv::watershed` 调用、`ported from`、论文伪代码移植说明或外部版权头。最稳妥的判断是：**代码实现是 bespoke/self-written；组成它的基础理论大多是 prior art；精确 priority、failure-conditioned rescue/collapse 顺序以及 guards 是最可能的组合性贡献。**
8. 当前任务环境无法访问 Google Scholar、PubMed、Crossref、DOI、IEEE Xplore、OpenAlex 等学术入口。因此本报告末尾的论文与 DOI 是“待联网逐篇复核清单”，不是本轮已完成的全球 novelty search。

## 1. 审计边界：什么属于 Cell Lumen，什么不属于

### 1.1 本报告纳入 Cell Lumen 的标准

只要逻辑在以下 standalone 调用链中执行，就纳入 Cell Lumen：

```text
main.cpp --cell-lumen
  -> loadConfig(...)
  -> CellLumen(config, outputDir)
  -> CellLumen::buildInitialCsvForFrame(inputTif, csvOutput)
  -> loadCellLumenRawStack(...)
  -> CellLumen::detectCellsInVolume(...)
  -> saveInitialCsv(...)
```

因此，下列操作属于 Cell Lumen：

- 原始 TIFF page stack 读取；
- 数据集路径标签推断；
- local contrast / DoG-like band-pass；
- percentile threshold、connected components；
- marker/local-maximum 提取；
- 自定义 seeded-watershed-style priority growth；
- LowRescue；
- 单帧候选评分与选择；
- 单帧的 merge、refine、collapse、Z rescue；
- 候选中心、半径、亮度统计和 initial CSV 输出。

### 1.2 明确排除的 Cell Universe 主算法

以下行为不在 `detectCellsInVolume()` 的 standalone 调用链中：

- 上一帧到下一帧的 identity assignment；
- motion prediction；
- division proposal / daughter assignment；
- lineage tree；
- Cell Universe 的随机扰动和目标函数优化；
- fusion center prior 如何与现存 Cell Universe cells 匹配；
- temporal repair；
- 生物物理规则对完整谱系的约束；
- 顶层 YAML 的 runtime density profile selector 在不同时间段切换完整 profile。

尤其需要注意：YAML 的 `cell_lumen:` 块里含有大量 `fusion...` 参数。它们虽然在 YAML 层级上位于 `cell_lumen` 下，却由 Cell Universe 消费 Cell Lumen 证据时使用，**不是 standalone Cell Lumen 亮度候选生成流程**。不能因为 YAML 的缩进就把它们写进 Cell Lumen 方法节。

### 1.3 三个容易混淆的词

- `final...`：表示 **Cell Lumen 检测器尾部的单帧后处理**，不是整套 Cell Universe 的最终结果。
- `initialPrior...`：表示读取一份 initial CSV 来估算最初 4 个细胞的典型间距，用这个尺度控制当前帧候选 collapse；它不是主算法 initialization，也不进行 tracking。
- `density switch`：`detectCellsInVolume()` 内还有一个“在 percentile candidates 和 watershed candidates 之间选择”的 count gate；它与顶层 4-profile runtime density selector 是两件不同的事。

## 2. YAML 到实际运行配置的解析

### 2.1 顶层 wrapper

该文件不是普通单 profile YAML，而是：

```yaml
unified_density_profile_yaml:
  default_profile: F001_084_cell_lumen_v107_density_guarded_no_miss
profiles:
  F001_084_cell_lumen_v107_density_guarded_no_miss:
    expanded_config: ...
```

`loadConfig()` 发现此结构后，会 clone 默认 profile 的 `expanded_config` 作为当前 `BaseConfig`，同时保存 runtime profiles 供完整主流程以后选择。

### 2.2 standalone 为什么不会自动切 profile

`main.cpp --cell-lumen` 完成 `loadConfig()` 后直接构造一个 `CellLumen` 并执行一帧；它没有调用 Cell Universe 的 runtime density selector。因此：

- 用此 YAML 单独运行 `--cell-lumen` 时，始终从 early profile 开始；
- YAML 中 f085–120、f121–170、f170+ 的 profile 不会因为输入文件帧号自动替换当前 config；
- 完整 Cell Universe 路径才会依据 frame/live-cell/median-NN 规则切换 profile。

### 2.3 Cell Lumen 自己的 path-name profile

`CellLumen::buildInitialCsvForFrame()` 又调用 `inferDatasetProfile(imageFile)`：

- 路径含 `fluo-n3dh-ce` 时：`label=celegans_embryo`；
- 默认 `effectiveZScaling=config.simulation.z_scaling=7`；
- CE label 会设置若干 dataset defaults；
- 随后 YAML 的显式 `minHighSeedVoxels=18`、`seedMergeDistance=22`、`seedSplitSeparation=32`、`dedupDistance=18` 覆盖相应 defaults。

论文中应如实说明这个路径识别器，或者在通用化版本中将它移除/改为基于图像统计的自动估计，否则不宜把现状描述为“dataset-agnostic”。

### 2.4 当前工作树快照警告

审计时 `ConfigTypes.hpp` 和 `CellLumen.cpp` 含用户尚未提交的 A549 相关改动，新增了：

- `seededWatershedConnectedBasinMergeEnabled`，默认 `false`；
- `seededWatershedDistanceCoreCenterEnabled`，默认 `false`。

C. elegans YAML 没有设置这两个 key，因此它们在本报告对应流程中均为关闭状态，不改变 CE 既有路径。本报告没有修改这些源文件。

## 3. 输入、单位与坐标

### 3.1 输入

- TIFF/TIFF stack 用 OpenCV `imreadmulti(..., IMREAD_ANYDEPTH | IMREAD_COLOR)` 读取；
- 3 channel page 转灰度；
- 每张 slice 转 `CV_32F`；
- standalone 检测使用 raw values，日志明确打印 `mode=no_preprocess`；
- preview 的归一化仅用于可视化，不是检测输入。

### 3.2 坐标

- `x`、`y` 以原图像 pixel 为单位；
- 内部 `z_scaled = z_slice * 7`；
- 所有 3D 距离通常使用 `(dx, dy, 7*dz)`；
- 输出 CSV 时再用 `zForCsv = centerScaled.z / 7`；
- `zCenterOffsetScaled=3`，相当于 `3/7 ≈ 0.4286` 个 raw slice 的固定中心偏移。

这个 anisotropic scaling 会直接改变 seed suppression、grow radius、nearest distance、merge/collapse 和 Z rescue 的几何意义，不是纯显示参数。

## 4. 完整实际流程

```mermaid
flowchart TD
    A["Raw 3-D TIFF frame (float32, no preprocessing)"] --> B["Infer path-based dataset label and z scale"]
    B --> C["Primary custom marker-controlled priority growth"]
    B --> D["12 raw-intensity percentile CC candidates"]
    C --> E["Watershed candidates + biological priors"]
    D --> F["Score and select best percentile set"]
    E --> G["Count-gated selector"]
    F --> G
    G --> H["For CE: select primary watershed for percentile count 1..10000"]
    H --> I["LowRescue: second looser watershed pass"]
    I --> J["5 px duplicate merge"]
    J --> K["Local raw-intensity XY centroid refine; Z frozen"]
    K --> L["Positive-only Z-column refine"]
    L --> M["Bright pair midpoint rescue when count 35..90"]
    M --> N["Initial-spacing cluster collapse when count 1..63"]
    N --> O["Post-collapse local Z-peak add-only split when count 20..52"]
    O --> P["Positive-shift Z-profile rescue"]
    P --> Q["Rename, CSV, preview outputs"]
```

### 4.1 Primary stage A：逐 Z slice 的局部对比体

对于原始 slice `I_z(x,y)`：

```text
S_z = Gaussian2D(I_z, sigma_signal=4)
B_z = Gaussian2D(I_z, sigma_background=14)
C_raw,z = max(S_z - B_z, 0)
N = nonzero_percentile(C_raw over entire stack, 99.5%)
C_z = clamp(C_raw,z / N, 0, 1)
```

事实边界：

- 这是对每个 Z slice 单独执行的 2D Gaussian difference；不是 3D Gaussian；
- 可称 DoG-like / band-pass local contrast；
- 不能把它写成 LoG detector，也没有 automatic scale selection；
- 99.5% nonzero percentile 是整 stack 的 normalization reference。

### 4.2 Primary stage B：seed threshold 与 foreground mask

```text
T_seed = max(0.08, nonzero_percentile(C, 82.5%))
T_mask_raw = max(0.025, nonzero_percentile(C, 94%))
T_mask = min(T_mask_raw, 0.95 * T_seed)
```

由于 94th percentile 通常不小于 82.5th percentile，CE 配置里 `T_mask` 在大多数正常帧会被最后一行压到 `0.95*T_seed`。因此 `seededWatershedMaskPercentile=94` 看似是“更严格 foreground”，但实际常被 clamp 覆盖。它仍应保留在方法描述中，因为极端 floor/分布情况下可能改变结果。

### 4.3 Primary stage C：3×3×3 local maxima 与 seed 去重

1. 扫描 `C >= T_seed` 的体素；
2. 与 26 个邻居比较，邻居严格大于当前值才否决当前点；相等平台可能产生多个 maxima；
3. 默认不纳入第一/最后 Z slice，也不纳入四周最外层 XY pixel；
4. peaks 按 normalized contrast 从高到低排序；相同值按 `z,y,x` 稳定排序；
5. 最多保留 650 seeds；
6. 使用 scaled 3D distance：

   - 距已接纳 seed `<=10`：无条件丢弃较弱 peak；
   - 距离 `(10,20]`：沿两 peak 之间的 3D 直线采样最低值；仅当
     `min(peak1,peak2)-line_min >= 1.0` 时保留两者；
   - 距离 `>20`：可共同保留。

因为 `C` 已截断到 `[0,1]`，`minValleyDrop=1.0` 是极严格条件：在 10–20 区间，几乎只有两峰之间降到接近 0 且较弱峰接近 1 才能同时存活。因此这一参数在 CE 中的实际作用接近“20 scaled pixels 内强力压峰”，而不只是普通 valley check。

### 4.4 Primary stage D：距 foreground 边界的 3D 距离图

foreground 定义为 `C >= T_mask`。

- 找出所有 6-neighbor 意义下接触背景/图像外部的 foreground voxels，距离设为 0；
- 用 min-priority Dijkstra 向内部传播；
- XY 一步代价为 1；Z 一步代价为 7；
- 得到 `D_boundary(x)`。

这不是精确 Euclidean distance transform，而是 anisotropic 6-neighbor graph/geodesic distance。它在 priority 中奖励位于亮 foreground 厚实内部的体素。

### 4.5 Primary stage E：竞争式 26-neighbor priority growth

所有 seeds 同时进入一个 max-priority queue。seed `s` 竞争体素 `x` 的 priority：

```text
P(x,s) = 0.1 * D_boundary(x)
       + 1.0 * C(x)
       - 0.01 * d_scaled(x,s) / 30
```

生长约束：

- 只进入 `C(x) >= T_mask` 的体素；
- `d_scaled(x,s) <= 30`；
- 使用 26-neighbor 扩张；
- 全局 priority 最大的 node 先出队；
- 体素第一次被某个 seed pop 到时便永久获得该 label；后来的 seed 不能改写；
- tie breaking 是 deterministic 的：priority、seed index、z、y、x。

与经典 watershed 的差异：

- 没有模拟水位从低到高的 immersion；
- 没有显式 watershed ridge/dam label；
- 所有合格体素按 first-arrival 归给某一个 seed；
- priority 不是单独的梯度或 topographic height，而是 distance-to-boundary、local contrast 与 seed distance 的线性组合。

所以最准确名称为：

> custom 3-D marker-controlled competitive priority region growing, used as a seeded-watershed-inspired detector

而不应写成“we invented seeded watershed”或“we implemented the classical watershed transform”。

### 4.6 Primary stage F：basin 体积门槛与中心/半径

默认 basin 最小体素数为 2600。先统计满足 2600 的 basin 数：

- 若该数量 `<100`：继续使用 2600；
- 若该数量 `>=100`：把门槛放宽为 800。

这是一个基于当前帧候选密度的 discontinuous qualification rule。

每个 basin 的基础中心：

```text
center_component = 0.7 * contrast_excess_weighted_centroid
                 + 0.3 * unweighted_voxel_centroid
center_final = 0.9 * center_component + 0.1 * original_seed
```

其中 `contrast_excess` 权重为 `max(C-T_mask, 1e-4)`。原始 raw intensity 只累计为 `meanIntensity`；中心权重使用 normalized contrast excess。

当前 CE 没有开启尚未提交的 `distanceCoreCenter`，所以不会用 distance-core centroid 替代上述中心。

半径不是 PCA 拟合，而是由：

- bounding-box XY/Z half extents；
- scaled voxel volume 对应的 equivalent sphere radius；
- fill ratio；
- axis/equivalent-radius agreement；
- `radiusInflationScale=1.05`

混合而成，最后 clamp 到：

```text
major: [18,52]
b:     [17,52] 且 <= major
minor: [14,46] 且 <= major
```

### 4.7 Primary stage G：single-frame biological priors

这里的 `BioPriors` 仍属于 Cell Lumen。它只检查当前候选的图像/几何证据，不做谱系或物理模拟。

每个候选会计算内部 brightness 与外围 shell：

- shell inner scale = 1.05；
- shell outer scale = 1.35；
- `top10MinusShell = candidate top-10%-intensity mean - shell mean`；
- `meanMinusShell = candidate mean - shell mean`。

当前门槛：

- center scaled Z 在 `[45,195]`；
- `top10MinusShell >= 35`；
- `meanMinusShell >= -5`；
- biological tiny rule 只有在 **`voxelCount<500` 且 component span radius `<0.7×16=11.2` 同时成立**时才按这一分支拒绝；它不是任一条件单独触发；
- sparse field `<=20` candidates 时，若 `voxels<=1800`、`top10<=125` 且 `mean<=55`，可作为 tiny artifact 拒绝；
- biological near-duplicate merge 启用，基础距离 1；
- 仅在 cell count 125–160 且 near-pair/count ratio 至少 0.32 时，将 near-duplicate merge distance 提高到 10.5。

### 4.8 Parallel stage：12 组 raw-intensity percentile connected components

尽管最终通常选 watershed，代码仍完整计算：

```text
99.20, 99.15, 99.10, 99.05, 99.00, 98.95,
98.90, 98.60, 98.30, 98.00, 97.70, 97.40
```

对每个 `p`：

```text
T_high = raw stack percentile(p)
T_low  = 0.5 * T_high
```

然后：

1. 在 raw volume 上分别提取 `T_low` 与 `T_high` 的 3D connected components；
2. high component 至少 18 voxels；
3. low component 至少 500 voxels，且其 bounding box 必须包含一个 strong high seed center；
4. 多 seed low component 可执行 local seeded split；
5. seed merge、dedup、satellite prune、fragment merge；
6. 再执行同一套 biological priors。

`fragmentMergeEnabled=true`，但 `fragmentMergeMaxInputCells=40`；输入候选超过 40 时该 fragment merge 分支跳过。

CE 的 adaptive rules：

- strong high seeds `<180`：seed merge 22，dedup 18/radius scale 0.6；
- 180–299：seed merge 16，dedup 5.8/radius scale 0.3；
- `>=300`：seed merge 7，dedup 1.2/radius scale 0.06。

候选集合基础评分：

```text
score = 0.42*N
      + 0.20*median_major
      + 0.020*median(top10MinusShell)
      + 0.010*median(meanMinusShell)
      - 2.50*N_minor_at_floor
      - 1.25*N_very_small
      - 3.00*N_very_large
      - 0.05*N_near_pairs
      - 1.75*N_flattened
      - 1.25*N_tiny_fragments
      - 22*mean_voxel_penalty
```

另加 threshold preference：

```text
+ 10.25 * (p - 99.0)
```

并在特定 count 条件下，如果相对第一组候选增长超过 `1.03`，施加权重 500 的二次 overgrowth penalty。

### 4.9 为什么实际仍选择 primary watershed

本 profile：

```yaml
seededWatershedPreferOverPercentile: false
seededWatershedPreferBaseCountMin: 1
seededWatershedPreferBaseCountMax: 10000
```

代码先选出分数最高的 percentile set；若其数量在 1–10000，则用 primary watershed candidates 覆盖它。因此绝大多数正常 CE 帧最终 baseline 都来自 watershed。

重要边界情况：`bestCells.empty()` 的异常检查发生在这个覆盖之前。因此如果所有 percentile sets 都为空，即使 watershed 非空，当前代码仍可能先抛出 `CellLumen found no valid connected components...`。也就是说 percentile branch 在结构上仍不是完全可删除的旁路。

普通 `seededWatershedRescueEnabled=false`，所以 normal rescue 不执行。

### 4.10 LowRescue：第二遍更宽松的同一 detector

`LowRescue` 不是 queue 的一个特殊状态，而是临时替换参数后，**完整重新调用一次 `detectCellsBySeededWatershed()`**：

```text
seed percentile: 82.5 -> 70
minimum basin voxels: 2600 -> 800
min seed distance: 20
close seed distance: 10
min valley drop: 1
```

YAML 没写 base-count gate；C++ defaults 为 `min=-1,max=-1`，故本 profile 每帧都允许执行 LowRescue。

LowRescue 后处理：

1. 对每个 baseline center，收集 24 scaled pixels 内所有 low candidates；按 candidate voxel count 加权重新定位 center；
2. 低候选先用 soft gates 进入 single-link cluster：
   - voxel count 至少 `800/2=400`；
   - `top10MinusShell >= 65-8=57`；
   - cluster link distance = 20；
3. 合并 cluster 后按“离现有 baseline 最远”优先排序；
4. 真正新增时必须：
   - voxel count `>=800`；
   - `top10MinusShell>=65`；
   - 到所有已接纳候选距离 `>28`；
   - 每帧最多加 20。

因此 LowRescue 同时执行两种作用：

- 用宽松检测结果修正已有 primary centers；
- 在较远位置补 primary missed candidates。

### 4.11 Final duplicate merge

距离 `<=5` 的 candidates 依遍历顺序合并：

- center 按 voxel count 加权；
- radii 取各轴最大值；
- voxel count 相加；
- brightness/box 更新；
- 重新计算 shell statistics。

### 4.12 Final local refine

对每个 candidate：

- 取 scaled radius 28 的局部 3D sphere；
- 求其中 raw intensity 75th percentile；
- 使用 `max(raw-threshold,0)+1e-3` 为权重求亮体素质心；
- XY blend=1.0；
- `finalLocalRefineZBlend=0.0`，所以这一步 **完全不移动 Z**；
- refine 后再次合并距离 `<=5` 的 duplicates。

### 4.13 正向 Z-column refine

在 cluster collapse 之前执行；count gate 为 1–90：

- XY radius 12；
- Z half-window = 42 scaled units，约等于 6 raw slices；
- 每个 slice 收集 XY disk 内 raw values，求 median 与 70th-percentile cutoff，再求 cutoff 以上 pixels 的均值；`sliceScore=max(topMean-median,0)`；
- 候选 slice score 至少为最佳 slice score 的 35%；
- 最终 Z proposal 使用保留 slices 的 `sliceScore²` 加权位置均值；
- 最大移动 32 scaled units；
- blend=1；
- `PositiveOnly=true`：只允许向更大的 scaled Z 移动。

这一步的业务目的不是一般意义上的“找最近亮层”，而是修正 CE 早期候选常被拉向较低 Z 的特定偏差。

### 4.14 Bright-pair midpoint rescue

仅在当前 candidate count 35–90 时执行：

- 枚举中心距离 34–48 的 pair；
- 检查 pair midpoint 的局部图像证据；
- `top10MinusShell>=55`；
- 新候选各轴半径为 pair 对应两半径均值的 0.85；
- added candidates 之间至少相隔 18；
- 最多加 4。

当前 `MinExistingDistance=-1`，因此不存在独立的“距原 candidates 至少多少”的 positive gate；pair geometry 本身提供位置约束。

### 4.15 Initial-prior cluster collapse

启用范围：candidate count 1–63；minimum cluster size 2。

initial CSV 只用于估算 spacing：

1. 加载 4 个 initial centers；
2. 对每个 center 计算最近邻；
3. 排序后取 `nearestDistances[size/2]`，即偶数样本时取 upper median；
4. 当前文件得到约 `208.643` scaled pixels；
5. 乘 `linkScale=0.18` 得约 `37.56`；
6. clamp 到 `[24,34]`，最终 link distance = 34。

因此在当前 initial file 下，initial coordinates 不会令 link distance 超过 34；若 CSV 缺失/解析失败，fallback 也为 fixed collapse link 34。它目前主要承担“启用 initial-prior mode”的语义作用，而不是提供一个随这 4 个具体坐标变化的数值。

collapse 规则：

- 使用 `<=34` 的 single-link connectivity 形成 groups；
- group count 若大于 25，跳过整次 collapse；
- 在 input count 55–63 时，如 group diameter guard 触发（最大 diameter >64），跳过整次 collapse；
- individual group 最大 diameter 64；
- slab valley guard 启用：跨 pair 中央区域取横截面 tube/slabs，cross radius 6，每 slab 至少 3 voxels；若中央 slab 相对两端明显变暗（max ratio 0.85），阻止把两个真实细胞连成一个；
- simple line valley guard 关闭；
- density-shape、density-centroid、moment-radii 启用：在 padded local box 内使用 frame raw-intensity 93.5th percentile threshold 形成 support，中心用 density centroid，半径约为各轴标准差的 `2.2×`；
- two-lobe density guard 关闭；
- ambiguous addback 在 pre-collapse count 26–63 启用：group diameter 至少 24、成员距 merged centroid 至少 10、`top10MinusShell>=45`，每 group 最多回加 1，全帧最多回加 8。

这一步正是为什么早期一颗大而不均匀的 C. elegans nucleus 内多个 bright peaks 最后可能变成一个候选中心。它是 Cell Lumen 的图像候选 consolidation，不是 Cell Universe 的 lineage merge。

### 4.16 Post-collapse Z-peak split

启用，但仅在 collapse 后 count 20–52 时执行：

- add-only；
- 最多加 8；
- parent major radius 至少 18；
- XY radius 22；
- raw-intensity quantile 0.76；
- secondary peak score 至少 primary 的 42%；
- scaled Z separation 16–58；
- 优先 local 3D centroid；
- candidate radius scale 0.82。

该步骤用于避免 collapse 把 XY 接近但 Z 分开的两个真实中心永久压成一个。

### 4.17 Final Z-profile rescue

所有 candidate counts 均可执行：

- XY radius 22；
- Z half-window 42 scaled units；
- raw quantile 0.76；
- secondary slice score 至少主峰 72%；
- 只考虑正向 Z shift 8–42；
- 到现有 candidate 至少 6；
- base max-added=4；
- evidence boost 可将上限提高到 12，要求 priority ratio 至少 0.55；
- radius scale=0.9；
- shift priority weight=-1，使较小的合法 shift 在其他证据相近时更优。

### 4.18 当前关闭、因此不应写入“实际执行流程”的 branches

| Branch | CE effective state |
|---|---:|
| Fine-shape mask model/export | off |
| Local-max seed branch in percentile detector | off |
| Normal seeded-watershed rescue | off |
| Connected-basin watershed merge（当前未提交实验开关） | off/default |
| Distance-core center（当前未提交实验开关） | off/default |
| Boundary/local-lateral seed inclusion | off/default |
| Final weak-satellite filter | off |
| Sparse isolated floor filter | off/default |
| Generic cluster-centroid recall rescue | off |
| Generic fixed cluster collapse | off；由 initial-prior mode 取代 |
| Post-collapse Z-column refine | off |
| Final low-density artifact filter | off |
| Final dominated-duplicate filter | off |
| Initial density two-lobe guard | off |
| Initial simple line-valley guard | off |

## 5. Seeded watershed 到底起多大作用

### 5.1 在当前 CE 配置里的定性答案

它是**主候选来源，而不是边缘辅助功能**：

- primary baseline 来自 seeded-watershed variant；
- percentile branch 虽完整计算，但 count gate 几乎总会选回 watershed；
- LowRescue 又使用同一个 watershed engine 跑第二遍；
- 因而进入 final merge/refine/collapse 前的候选，原则上全部来自 watershed 两次调用。

但不能说“最终 CSV 就是 watershed segmentation”：后续 center refine、Z refine、midpoint rescue、cluster collapse、ZPeak/ZProfile rescue 会移动、合并或新增候选，最终数量与 primary basins 可差很大。

### 5.2 一个历史运行的数量例子（仅用于解释，不等于当前精确复现）

早期 f000 的旧日志曾显示大致：

```text
primary local maxima 38329
-> capped seeds 650
-> basins >=2600: 25
-> after biological priors: 24
percentile best: 5
-> density switch selects watershed: 24
LowRescue raw basins >=800: 383
-> after priors: 258
-> clustered: 60
-> added: 6
candidate count: 30
-> local refine/post merge: 29
-> initial-prior collapse: 5
-> Z-profile rescue: 9
```

之后完整 Cell Universe fusion 可能再把 9 个候选用于形成约 4 个 tracking cells；那一步不属于 Cell Lumen。

此日志来自早期配置快照；当前 YAML 后来加入 ambiguous addback 等规则，所以只能证明“各阶段作用量级”，不能冒充 2026-07-23 当前代码的重跑结果。

## 6. Seeded watershed 的直白解释

假设一张 3D 图里两颗贴在一起的细胞形成一个连续亮团：普通 threshold 只能得到“一大坨”。

1. 先在亮团里插两面旗子，旗子就是两个 local maxima seeds；
2. 让两支队伍从各自旗子同时向外占领亮团；
3. 更亮、更处在物体厚内部、而且离本队旗子不太远的 voxel 先被占领；
4. 两队在中间相遇时，某 voxel 谁先拿到就归谁；
5. 最终一坨亮区域被分成两个 seed-owned basins。

当前代码比“水从山谷往上灌”的经典 watershed 更像“带优先级的抢地盘”。`watershed` 这个词描述的是 marker-controlled competition 的思想来源；真正决定 Cell Lumen 行为的是它自定义的 priority、foreground mask、grow radius、seed suppression 和后续 consolidation。

## 7. 原创性审计：能说什么，不能说什么

### 7.1 四级分类

#### A. 明确 prior art，必须引用，不能认领理论原创

- Gaussian smoothing；
- Difference of Gaussians / band-pass local contrast；
- percentile/global intensity threshold；
- connected components；
- local maxima markers；
- minimum-distance/NMS-like peak suppression；
- distance transform；
- marker-controlled watershed；
- seeded region growing / priority-queue growth；
- intensity-weighted centroid；
- nearest-distance merge/dedup；
- 1D peak finding；
- tracking-by-detection 的“先逐帧检测，再跨帧关联”框架；
- 3D fluorescent nuclei detection 与 embryonic lineage reconstruction。

#### B. 项目定制实现，可如实写为 “we used/defined”，不宜单独宣称新理论

- per-slice `Gaussian_sigma4 - Gaussian_sigma14` + negative clamp + stack nonzero q99.5 normalization；
- `q82.5/floor` seed threshold 与 `q94/floor` mask，再以 `0.95*T_seed` clamp；
- 10/20 双距离加 line-minimum valley 的 seed suppression；
- anisotropic 6-neighbor boundary-distance map；
- `0.1*D_boundary + C - 0.01*d_seed/30` 的精确 priority；
- first-arrival ownership 与 deterministic tie break；
- 2600→800 的 count-triggered basin qualification；
- 0.7 weighted + 0.3 geometric，再 0.1 seed blend 的中心式；
- `top10MinusShell` 的精确定义与 gates；
- 12-percentile 候选评分式；
- fixed sequence of merge/refine/collapse/rescue。

#### C. 最可能形成论文贡献的组合，仍需系统检索与消融

- 以 zero-miss/high-recall 为目标的 conservative primary + full second-pass LowRescue；
- 把 distance-to-boundary、local contrast 与 seed distance 放入同一 3D competitive priority，并配合 anisotropic geometry；
- density-adaptive basin-size relaxation；
- failure-conditioned 处理策略：早期大核多内峰时 collapse，高密度时跳出 collapse；
- initial-spacing-clamped single-link collapse + slab valley guard + density centroid/moment radii + ambiguous addback；
- positive-only Z-column correction 与 post-collapse ZPeak/ZProfile rescue 的组合；
- “允许 extras、优先保证不漏”的候选生成决策政策，而非最终 segmentation accuracy-only 优化。

#### D. 当前绝对不能宣称

- “我们发明了 seeded watershed”；
- “第一个基于亮度的细胞中心检测算法”；
- “第一个 3D embryo nuclei detector/tracker”；
- “所有算法完全原创”；
- “完整复现了某一篇论文”（源码证据不支持）；
- “世界上从未有人用过相同组合”（尚未完成数据库和专利检索）；
- 给出一个看似精确的“原创百分比”。理论 primitive、代码实现和系统组合无法用同一个有意义的百分比加权。

### 7.2 源码 provenance 能证明什么

Git 历史显示：

- `f0a430fb`（2026-05-23）出现 marker-guided detector 的主要原型；
- `eb135c1`（2026-05-24）进一步加入/调整 marker watershed、distance transform、adaptive min voxels 与 LowRescue；
- 代码中未见 `cv::watershed`；
- 未见第三方代码头、论文伪代码移植注释、`adapted from`/`ported from` 说明。

这支持“本仓库实现看起来是独立编写的自定义实现”，但 Git 不能证明数学/学术 novelty，也不能证明作者从未受某论文思想影响。

### 7.3 推荐的论文表述

安全、准确：

> We developed a custom three-dimensional marker-controlled competitive region-growing detector inspired by watershed flooding and seeded region growing. Markers were extracted as local maxima from a band-pass-like local-contrast volume. Within a permissive foreground mask, labels were propagated using a global max-priority queue whose priority combined anisotropic distance to the foreground boundary, local contrast, and distance from the originating marker. This procedure is not an implementation of the classical immersion watershed transform; the contribution lies in the custom priority, qualification policy, and failure-conditioned high-recall rescue and consolidation framework.

更短的 contribution statement：

> The contribution is not the watershed principle itself, but a high-recall candidate-generation and consolidation policy that combines anisotropic three-dimensional competitive growth, density-adaptive qualification, a gated low-threshold rescue pass, and dataset-aware post-detection controls.

## 8. 待联网复核的经典论文/DOI 清单

以下元数据来自高置信经典书目信息和代码概念比对，但**本轮没有逐篇打开出版社页面**。提交论文前应在 Crossref、PubMed、Web of Science、Scopus、Google Scholar、IEEE Xplore 与专利数据库逐一核对题名、作者、年份、卷页、DOI 和方法细节。

### 8.1 Watershed、marker control、region growing、distance transform

1. Beucher, S.; Lantuéjoul, C. *Use of Watersheds in Contour Detection* (1979). 常被视为图像 watershed 的早期来源；无标准 DOI。待核入口：<https://people.cmm.minesparis.psl.eu/users/beucher/wtshed.html>
2. Meyer, F.; Beucher, S. *Morphological Segmentation*. Journal of Visual Communication and Image Representation 1(1), 21–46 (1990). <https://doi.org/10.1016/1047-3203(90)90014-M>
3. Vincent, L.; Soille, P. *Watersheds in Digital Spaces: An Efficient Algorithm Based on Immersion Simulations*. IEEE TPAMI 13(6), 583–598 (1991). <https://doi.org/10.1109/34.87344>
4. Meyer, F. *Topographic Distance and Watershed Lines*. Signal Processing 38(1), 113–125 (1994). <https://doi.org/10.1016/0165-1684(94)90060-4>
5. Adams, R.; Bischof, L. *Seeded Region Growing*. IEEE TPAMI 16(6), 641–647 (1994). <https://doi.org/10.1109/34.295913>
6. Rosenfeld, A.; Pfaltz, J. L. *Sequential Operations in Digital Picture Processing*. JACM 13(4), 471–494 (1966). <https://doi.org/10.1145/321356.321357>
7. Borgefors, G. *Distance Transformations in Digital Images*. CVGIP 34(3), 344–371 (1986). <https://doi.org/10.1016/S0734-189X(86)80047-0>
8. Vincent, L. *Morphological Grayscale Reconstruction in Image Analysis: Applications and Efficient Algorithms*. IEEE TIP 2(2), 176–201 (1993). <https://doi.org/10.1109/83.217222>
9. Soille, P. *Morphological Image Analysis*, 2nd ed. (2003). <https://doi.org/10.1007/978-3-662-05088-0>

“seeded watershed 原论文”并非只有一个无争议答案：watershed transform、marker-controlled morphology 与 seeded region growing 是相互关联但不同的文献谱系。方法节至少应同时引用 Vincent–Soille（经典 immersion）、Meyer/Beucher（marker/topographic morphology）和 Adams–Bischof（seeded priority growth）。就当前代码结构而言，Adams–Bischof 的 priority-queue seeded region-growing 思想比逐水位 immersion 更接近。

### 8.2 Gaussian/DoG、blob/spot、threshold 与 centroid

10. Marr, D.; Hildreth, E. *Theory of Edge Detection* (1980). <https://doi.org/10.1098/rspb.1980.0020>
11. Lindeberg, T. *Feature Detection with Automatic Scale Selection* (1998). <https://doi.org/10.1023/A:1008045108935>
12. Crocker, J. C.; Grier, D. G. *Methods of Digital Video Microscopy for Colloidal Studies* (1996). <https://doi.org/10.1006/jcis.1996.0217>
13. Otsu, N. *A Threshold Selection Method from Gray-Level Histograms* (1979). <https://doi.org/10.1109/TSMC.1979.4310076>
14. Canny, J. *A Computational Approach to Edge Detection* (1986). <https://doi.org/10.1109/TPAMI.1986.4767851>
15. Cheezum, M. K.; Walker, W. F.; Guilford, W. H. *Quantitative Comparison of Algorithms for Tracking Single Fluorescent Particles* (2001). <https://doi.org/10.1016/S0006-3495(01)75884-5>
16. Smal, I. et al. *Quantitative Comparison of Spot Detection Methods in Fluorescence Microscopy* (2010). <https://doi.org/10.1109/TMI.2009.2025127>

注意：Canny 是双阈值/hysteresis 的一般先例，不代表 LowRescue 复现 Canny；Lindeberg/LoG 是 blob scale-space 先例，不代表当前 per-slice DoG 等于 LoG detector。

### 8.3 细胞/核分割、seeded watershed 与 fluorescence 应用

17. Malpica, N. et al. *Applying Watershed Algorithms to the Segmentation of Clustered Nuclei* (1997). DOI：`10.1002/(SICI)1097-0320(19970801)28:4<289::AID-CYTO3>3.0.CO;2-7`
18. Wählby, C. et al. *Algorithms for Cytoplasm Segmentation of Fluorescence Labelled Cells* (2002). <https://doi.org/10.1155/2002/745921>
19. Lin, G. et al. *A Hybrid 3D Watershed Algorithm Incorporating Gradient Cues and Object Models for Automatic Segmentation of Nuclei in Confocal Image Stacks* (2003). <https://doi.org/10.1002/cyto.a.10079>
20. Yang, F. et al. *Cell Segmentation, Tracking, and Mitosis Detection Using Temporal Context* (2005). <https://doi.org/10.1007/11566465_38>
21. Carpenter, A. E. et al. *CellProfiler: Image Analysis Software for Identifying and Quantifying Cell Phenotypes* (2006). <https://doi.org/10.1186/gb-2006-7-10-r100>
22. Meijering, E. *Cell Segmentation: 50 Years Down the Road* (2012). <https://doi.org/10.1109/MSP.2012.2204190>
23. Santella, A. et al. *A Hybrid Blob-Slice Model for Accurate and Efficient Detection of Fluorescence Labeled Nuclei in 3D* (2014). <https://doi.org/10.1186/1471-2105-15-283>
24. Toyoshima, Y. et al. *Accurate Automatic Detection of Densely Distributed Cell Nuclei in 3D Space* (2016). <https://doi.org/10.1371/journal.pcbi.1004970>
25. Stegmaier, J. et al. *Real-Time Three-Dimensional Cell Segmentation in Large-Scale Microscopy Data of Developing Embryos* (2016). <https://doi.org/10.1016/j.devcel.2015.12.028>
26. Tinevez, J.-Y. et al. *TrackMate: An Open and Extensible Platform for Single-Particle Tracking* (2017). <https://doi.org/10.1016/j.ymeth.2016.09.016>
27. Gamarra, M. et al. *Split and Merge Watershed: A Two-Step Method for Cell Segmentation in Fluorescence Microscopy Images* (2019). <https://doi.org/10.1016/j.bspc.2019.101575>

### 8.4 Embryo 3D detection/tracking 的强先例

28. Bao, Z. et al. *Automated Cell Lineage Tracing in Caenorhabditis elegans* (2006). <https://doi.org/10.1073/pnas.0511111103>
29. Keller, P. J. et al. *Reconstruction of Zebrafish Early Embryonic Development by Scanned Light Sheet Microscopy* (2008). <https://doi.org/10.1126/science.1162493>
30. Amat, F. et al. *Fast, Accurate Reconstruction of Cell Lineages from Large-Scale Fluorescence Microscopy Data* (2014). <https://doi.org/10.1038/nmeth.3036>
31. Maška, M. et al. *A Benchmark for Comparison of Cell Tracking Algorithms* (2014). <https://doi.org/10.1093/bioinformatics/btu080>
32. Ulman, V. et al. *An Objective Comparison of Cell-Tracking Algorithms* (2017). <https://doi.org/10.1038/nmeth.4473>

这些文献防止把“3D embryo center detection/tracking”本身误写为首创，但其 tracking/lineage 部分不应反过来混入 Cell Lumen detector 的算法描述。

## 9. 投稿前必须完成的在线 novelty search 与消融

### 9.1 检索查询建议

```text
"marker-controlled" priority queue contrast "distance to boundary" seed distance 3D nuclei
"seeded region growing" adaptive minimum volume low-threshold rescue microscopy
watershed local contrast distance transform seed penalty nuclei segmentation
"competitive region growing" distance transform fluorescence nuclei 3D
"C. elegans" nuclei detection z profile rescue
"fluorescence" "secondary z peak" nucleus detection
"initial spacing" cluster collapse nuclei detection
"high recall" candidate generation watershed cell tracking
```

应从 Vincent–Soille、Adams–Bischof、Malpica、Lin、Santella、Toyoshima、Stegmaier、Gamarra 做 backward/forward citation chaining，并检索 Google Patents、Espacenet 和 WIPO。

### 9.2 最少消融矩阵

在 C. elegans、Drosophila、至少两个 Biohub/Zebrafish cubes 上分别测试：

1. primary percentile only；
2. primary seeded growth only；
3. `w_distance=0`；
4. `w_contrast=0`；
5. `w_seed_distance=0`；
6. no adaptive 2600→800 gate；
7. no LowRescue；
8. no final local refine；
9. no positive-only Z-column refine；
10. no initial-prior collapse；
11. no slab valley guard；
12. no ambiguous addback；
13. no post-collapse ZPeak；
14. no ZProfile rescue；
15. full pipeline。

至少报告：miss/recall、extra/precision、center localization error、每帧候选数、运行时间与峰值内存。若贡献目标是“绝不漏，可容忍 extra”，应预先声明 primary endpoint 为 recall/miss，extra 为受约束的 secondary endpoint，避免事后挑指标。

## 10. 最终审计结论

- 理论 primitive：绝大多数是成熟 prior art；
- C++ 实现：现有证据支持自写/定制，而非完整复现某一论文；
- 最可能的论文 novelty：自定义 3D priority 与围绕具体 failure modes 组织的 high-recall decision policy；
- seeded watershed：必须引用既有 watershed/seeded-region-growing 文献，绝不能认领为原创理论；
- 全球首创判断：当前未完成联网数据库与专利检索，必须保持 open/uncertain；
- 最安全的论文定位：**a custom, failure-conditioned, high-recall candidate-generation and consolidation framework built on established image-processing primitives**。
