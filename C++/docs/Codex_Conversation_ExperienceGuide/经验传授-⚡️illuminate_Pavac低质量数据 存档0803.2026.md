# 经验传授：Cell Lumen illuminate 适配 Pavac 低质量数据

存档日期：2026-08-03；追加最终记录：2026-08-04
用途：让一个没有本对话记忆的新 Codex 任务，在不重复踩坑、不偷看 GT、不破坏既有数据集结果的前提下，继续推进 Pavac Pos0、Pos1、Pos7 与 Pos8 的细胞中心和三维形体。

---

## 0. 2026-08-04 追加结论（覆盖下文旧的“当前”表述）

下文第 1 至 16 节是 2026-08-03 时的完整经验存档，不能删除，因为它记录了参数演化、失败原因和证据边界。本节及文末第 17 节是 2026-08-04 的更新事实；两者冲突时，以新节为准。

当前所有直接 Pavac `Human/*.csv` 共 30 帧、1,124 个人工中心。在检测命令完全不读取 GT 的前提下，最终结果为 1,124 matched、0 missing、105 unmatched detections。排除文件名明确标记 unfinished 的 Pos1 frame 149 后，是 29 帧、849/849、0 missing、43 unmatched。验收始终是三维一对一、18 scaled pixel、GT/输出 Z scale 4、dense fraction 0；新的后验验证器在最大匹配数不变的条件下选择总距离最小的配对。

按数据集使用以下入口，不要再把旧的 Pos1 文件描述成“所有数据集唯一最佳”：

```text
Pos0/Pos1:
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml

Pos7:
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos7/⚜️CellLuminate_GeneralizedRecallShape_08042026.0147.yaml

Pos8:
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos8/⚜️CellLuminate_GeneralizedRecallShape_08042026.0147.yaml
```

最终 C++ 二进制 SHA256：

```text
1626e46be0a89d3e5e1efd389f25463a2c9519da7c0e6ce43a54b2897f544751
```

本轮已解决两类原始阻塞：Pos7 f3 / Pos8 f6 的偶发 code 6 已有证据门控的空 percentile 兜底；倾斜长椭球现在由 C++ 输出可信长轴旋转，并由 Studio 使用完整物理协方差转换到非等距体素坐标。详细证据、逐帧表、失败实验和未完成边界见第 17 节。

## 1. 先读结论

### 1.1 当前应该直接使用的唯一最佳 YAML

```text
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos1/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml
```

归档副本：

```text
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/TuningHistory_cell_illumiante_Pavac/01_best_history/⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml
```

两个文件 SHA256：

```text
cd37fa3e82954bc7f0bc498f56a0a0675513134097a039b30029baced33598d2
```

它是独立文件，不含 `base_config`，可以单独调用。它与实际测试使用的 v019 参数链递归展开后的结果逐字段相等。

### 1.2 当前最佳实际运行输出

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/⚜️20260801_v037_shape_v019_mutual_density_transfer_all21_GT854_Miss0_Extra92
```

### 1.3 中心结果

使用已经得到用户接受的验收规则：

- 三维一对一匹配；
- 最大距离 18 个 scaled pixel；
- 人工 GT 的 Z 轴按 4 倍映射；
- dense fraction 设为 0；
- 一个算法点不能重复匹配多个 GT；
- GT 只在算法运行结束后用于评估。

结果：

| 数据范围 | 帧数 | GT | matched | missing | unmatched detections |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pos0 | 6 | 260 | 260 | 0 | 13 |
| Pos1 | 15 | 594 | 594 | 0 | 79 |
| 合计 | 21 | 854 | 854 | 0 | 92 |
| 去除未完成的 Pos1 frame 149 | 20 | 579 | 579 | 0 | 30 |

最重要的事实是：当前所有已纳入完整回归的 854 个人工中心都能在 18 scaled pixel 内找到一对一算法中心。

### 1.4 形体结果

人工 CSV 中大量半径没有被逐个认真修改，因此不能拿所有行直接当精确形体 GT。当前保守形体审核只使用 22 个能确认经过人工缩小或精修的目标：Pos0 frame 86 的 16 个、frame 107 的 6 个。

| 指标 | 旧输出 | 当前 v019 |
| --- | ---: | ---: |
| A 半径中位比 | 1.657 | 1.344 |
| B 半径中位比 | 1.509 | 1.211 |
| C 半径中位比 | 0.974 | 0.758 |
| 体积中位比 | 2.596 | 1.087 |
| RMS 对数轴误差 | 0.443 | 0.317 |

解释：XY 过大和总体体积已经明显改善，但 Z 方向 C 半径现在有偏小倾向，Pos0 frame 107 最明显。中心任务已经达到当前验收目标，形体任务仍未彻底完成。

---

## 2. 证据边界，禁止夸大

### 2.1 独立 YAML 与实际日志的关系

21 帧完整回归的 `run.log` 直接记录的是 v019 overlay 参数链。随后才把整个链展开成现在的 `⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml`。

已经完成的证明是：

- 独立 YAML 不含 `base_config`；
- 独立 YAML 与 v019 递归解析结果逐字段相等；
- 当前 YAML SHA256 已记录。

尚未完成的证明是：用这个独立 YAML 的路径重新直接跑完全部 21 帧。因此未来汇报必须说“独立 YAML 与实际测试参数链解析相等”，不能说“独立 YAML 已经直接跑过 21 帧”，除非未来真的补跑。

### 2.2 18 pixel 与严格 12 pixel

相同输出若改用历史严格规则：12 scaled pixel、Z scale 4、dense fraction 0.45，会得到：

- Pos0 3 missing；
- Pos1 21 missing；
- 合计 24 missing。

用户此前明确表示 18 pixel 可以接受，因此当前 `0 missing` 是真实的已接受验收结果，但必须同时写明 18 pixel，不能省略距离规则。

### 2.3 frame 149 的 extra 不可靠

frame 149 使用：

```text
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos1/Human/149_Yiding_Unfinished_07292026.2240.csv
```

用户明确说明该人工文件未完成，密集团内部可能还有人眼漏标细胞。因此 62 个 unmatched detections 只是“没有匹配到当前人工 CSV”，不能直接说成 62 个假细胞。后续不要再为了压这 62 个数字牺牲召回率。

### 2.4 绝对没有使用 GT 作弊

Cell Lumen 检测命令没有接收 Human CSV 路径。检测完成后，独立验证脚本才读取 GT 做匹配。人工文件只用于：

- 统计 matched、missing 和 unmatched；
- 分析错误规律；
- 比较人工修正过的形体。

人工坐标没有写进 YAML，没有作为候选种子，没有在检测过程中被读取，也没有按某一个 GT 坐标设置局部参数。

---

## 3. 当前逐帧中心结果

### 3.1 Pos0

| Frame | GT | detections | matched | missing | unmatched | mean error | max error |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 001 | 6 | 7 | 6 | 0 | 1 | 4.548 | 9.686 |
| 020 | 10 | 12 | 10 | 0 | 2 | 2.057 | 4.973 |
| 035 | 17 | 20 | 17 | 0 | 3 | 2.256 | 4.925 |
| 070 | 49 | 52 | 49 | 0 | 3 | 1.960 | 15.470 |
| 086 | 80 | 82 | 80 | 0 | 2 | 1.818 | 13.682 |
| 107 | 98 | 100 | 98 | 0 | 2 | 1.604 | 8.453 |

### 3.2 Pos1

| Frame | GT | detections | matched | missing | unmatched |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 001 | 9 | 9 | 9 | 0 | 0 |
| 002 | 10 | 12 | 10 | 0 | 2 |
| 003 | 10 | 12 | 10 | 0 | 2 |
| 004 | 11 | 12 | 11 | 0 | 1 |
| 010 | 11 | 13 | 11 | 0 | 2 |
| 011 | 11 | 13 | 11 | 0 | 2 |
| 013 | 15 | 18 | 15 | 0 | 3 |
| 025 | 18 | 19 | 18 | 0 | 1 |
| 030 | 26 | 28 | 26 | 0 | 2 |
| 035 | 27 | 29 | 27 | 0 | 2 |
| 040 | 29 | 29 | 29 | 0 | 0 |
| 050 | 44 | 44 | 44 | 0 | 0 |
| 055 | 48 | 48 | 48 | 0 | 0 |
| 057 | 50 | 50 | 50 | 0 | 0 |
| 149 | 275 | 337 | 275 | 0 | 62 |

---

## 4. 数据与坐标规则

### 4.1 TIFF

Pos1 示例：

```text
/Volumes/T9/🦠Cell Universe/💿Data/In_Use/PAVAK_2026/Pos1/SPIMA/SPIMA_t149.tif
```

Pos0 使用同一数据根目录下的 `Pos0/SPIMA`。

### 4.2 人工 GT

```text
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos0/Human
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos1/Human
```

人工文件并不都完美：

- 中心总体可信，但部分密集区域可能漏标；
- 许多半径保留默认值或只改过一个轴；
- M 名称不自动代表三个半径都可信；
- frame 55 的特殊小光团曾存在生物学不确定性；
- frame 149 明确是 unfinished。

### 4.3 两种 Z 比例不能混淆

当前 YAML 中 `simulation.z_scaling: 7` 是主算法内部合成和优化空间的 Z 缩放。人工 CSV 的中心评估使用大约 4 倍显微镜体素显示比例。它们属于不同语义：

- 7：算法内部工作空间；
- 4：人工 CSV 与原始显微镜体素的中心距离换算。

不能因为 GT 评估用 4，就直接把算法的 `z_scaling` 改成 4。

---

## 5. Pavac 数据的主要困难与观察规律

### 5.1 低质量特征

- 细胞整体比 Cell Tracking Challenge 数据暗；
- 同一帧细胞亮度差异很大；
- 很暗的真实细胞与背景的局部对比很低；
- 图像有大块无意义空白区域；
- Z 分辨率低于 XY，亮度平均容易拉偏 Z；
- 早期细胞大而稀疏，晚期细胞小而密集；
- 一个大而暗的细胞内部可能出现两个局部亮峰，很容易被过拆分；
- 两个真实相邻小细胞也可能共享一层暗光晕，很容易被错误合并。

### 5.2 早期发现的错误机制

旧的固定 30 scaled pixel 最终聚类本来用于合并同一真实细胞产生的多个轴向盆地。但固定距离对所有发育阶段不通用：早期大细胞需要更宽的重复合并范围，晚期小细胞的真实中心间距可能小于 30，因此会被错误合并。

后续方向没有简单关闭聚类，而是逐步引入：

- 尺寸归一化的椭球重复判断；
- 图像峰归属；
- 中心之间是否存在真实暗谷；
- 连接桥是否足够厚；
- 全帧图像密度决定哪些证据可以被信任。

### 5.3 extra 的主要特征

在早中期，很多 unmatched 并不是空白区随机尘点，而是贴近正确中心的同一细胞重复盆地。Pos1 frame 25 的主要错误曾是大细胞内部双峰或三峰过拆。连通亮团合并把 July 31 的 frame 25 做到 18/18、0 missing、0 extra。

在密集帧，不能看到“两个中心很近”就合并。真实相邻细胞同样很近，需要暗谷、独立峰和归属证据保护。

### 5.4 missing 的主要机制

不能简单说所有 missing 都是暗细胞。实际遇到过至少四种机制：

1. 很暗很小，首轮候选弱；
2. 候选已经存在，但被后续重复过滤或数量上限丢弃；
3. XY 接近正确位置，但 Z 被邻居或亮度平均拉偏；
4. 两个真实相邻细胞被固定距离或连通亮团逻辑错误合并。

因此每次排查必须追踪候选在哪一阶段消失，不能只调最低亮度阈值。

---

## 6. 当前算法方法

### 6.1 图像密度自适应

禁止通过写死 frame 号选择前期、中期或晚期参数。当前方法从图像本身测量候选和前景占比，再连续调整密集 profile 的 blend。这样早期大细胞和晚期小细胞可以共享一个 YAML。

首轮种子数量有用，但不能单独代表真实细胞数：亮度质量、内部纹理和噪声都会改变种子数。因此最终使用的是多种图像密度信息，而不是“超过某一个固定种子数量就切换晚期 profile”。

### 6.2 连通亮团合并

`finalConnectedBodyMergeEnabled` 默认 false。启用后，它检查两个接近候选是否位于同一个足够厚的三维偏亮连通体中。

关键思想：

- 一个大细胞中的两个内部峰之间通常存在连续、较厚的亮度桥；
- 两个真实细胞之间通常有相对暗谷，或各自拥有独立峰；
- 桥厚相对中心间距和局部细胞尺度判断，不只使用固定体素数；
- 合并后的中心使用连通支撑的亮度几何中心，并限制最大移动比例。

### 6.3 owned valley

仅看一条中心线上的最低亮度容易受噪声影响。owned valley 先确认每个峰属于自己的候选，再评估它们之间的谷深和归一化间距。密度较高时，它能保护两个真实相邻细胞，不让后续椭球重复过滤把它们吃掉。

稀疏大细胞内部也会有多个纹理峰，所以 owned valley 证据由图像密度限制适用范围。v019 相比 v018 的关键进步就是把这种保护只传递到足够密集的图像区域，减少稀疏帧内部纹理被误保留。

### 6.4 互相椭球重复过滤

旧固定距离被替换为尺寸归一化判断：两个中心是否深处彼此拟合椭球、物理中心距离相对半径和是否过小。它不做长链式聚类，避免 A 靠近 B、B 靠近 C 时把 A 和 C 一起合并。

图像证据可以否决删除：若连通亮团阶段已经证明两者有独立峰和暗谷，后续重复过滤必须保留它们。

### 6.5 稳定三维连通支撑形体

`finalImageShapeStableConnectedSupportEnabled` 默认 false。它在中心数量已经固定以后运行，所以只改半径，不增删或移动中心。

流程：

1. 在每个中心周围估计外壳背景和局部噪声；
2. 从中心种子出发，在多个归一化阈值上生长三维连通支撑；
3. 使用中心归属避免把邻居亮度吸进来；
4. 检查体素数、边界接触、中心漂移和半径变化；
5. 找到连续多个阈值都稳定的 plateau；
6. 在稳定区间内选择边界，而不是用某一帧固定亮度阈值；
7. 从支撑分布估计 A、B、C 半径；
8. 使用邻居物理约束限制严重相互包含，同时允许表面接触。

这就是当前形体比旧 PCA 球体明显缩小且总体体积接近人工结果的原因。

### 6.6 完整 PCA 实验

`finalImageShapeStableSupportPcaEnabled` 默认 false，并独立于连通支撑选择。它在已接受的三维支撑上计算完整 3×3 协方差，求三个特征向量和特征值，从而给出旋转椭球。

接受条件包括：

- 相邻特征值必须有足够间隔，否则近球体的方向不稳定；
- 主轴方向必须在多个稳定阈值上保持一致；
- 至少连续若干阈值拥有稳定 PCA；
- 不满足条件就回退到已验证的轴对齐稳定支撑形体。

v020 实验没有改善 22 个可信目标，所以现在不能启用为最佳。它只在 frame 86 的 82 个检测中接受了 20 个 PCA，并且 16 个可信目标中只接受 1 个。

### 6.7 重要未收尾点：旋转椭球的邻居重叠约束

#### 问题的最直观例子

想象一个细胞不是正球，而是一根长 20、宽 5 的橄榄。它在画面里斜着 45 度摆放。

现在另一个细胞位于它的正右侧。旧的邻居约束仍假定所有椭球都没有旋转，于是直接把“世界水平方向”当成这颗橄榄自己的长轴方向。它会误以为这颗细胞向右伸出了完整的 20 个像素。

但真实情况是：因为橄榄斜着 45 度，正右方向同时穿过它的长轴和短轴。按长 20、宽 5 计算，它在正右方向的真实半径只有大约 6.9，而不是 20。

所以旧算法会出现这种错误：

```text
真实情况：两个倾斜细胞没有严重重叠，或者只是表面接触。
旧约束：误以为它们沿世界 X 方向伸得很长，判定严重重叠。
错误后果：把一个本来正确的倾斜细胞明显缩小，甚至三个轴一起收缩。
```

换一种纸面想象：把一张细长的纸条斜着放在桌面上。要判断它向桌子右边伸了多远，不能直接读取纸条自身的“长度”；必须先把桌子的向右方向换算成纸条自己的长轴和短轴方向，再计算这个方向碰到纸条边缘的距离。

#### 正确几何

对于每一对邻居，中心连线最初位于图像的世界 X/Y/Z 坐标。每颗旋转椭球都有自己的局部 A/B/C 轴，因此同一条世界中心线对两颗细胞的局部分量也不同。正确流程是：

1. 根据该细胞的 `thetaX/thetaY/thetaZ` 构造旋转矩阵 `R = Rz * Ry * Rx`；
2. 用 `R` 的转置把世界中心线转换到该细胞自己的局部轴；
3. 使用局部方向和 A/B/C 半径计算这个方向的真实椭球半径；
4. 对另一颗细胞独立重复一次；
5. 再判断两者是否违反允许的表面接触和最大重叠；
6. 若必须收缩，梯度也必须按每颗细胞自己的局部方向决定应该收哪一个轴。

#### 根据什么事实发现

这不是根据某个 GT 坐标猜测，也不是仅凭“细胞看起来被缩小了”推断。发现来自一次从 PCA 输出到最终合成的完整代码链审查，证据分三层：

**直接代码证据一：旋转已经进入输出。** 中间版本已经把 PCA 的三个旋转角存入 `DetectedCell.thetaX/thetaY/thetaZ`，并传给最终 `Ellipsoid` 合成。因此同一颗细胞在显示和合成阶段已经被当作旋转椭球。

**直接代码证据二：邻居约束仍忽略这些角度。** 当时的 `centerLineRadius` 与 `centerLineRadiusFromAxes` 直接使用世界中心线的 `x/y/z` 分量除以 A/B/C 半径，方向收缩梯度也直接使用世界方向分量的平方。整个邻居约束中没有读取 `thetaX/thetaY/thetaZ`，也没有 `R.t() * worldDirection`。这证明约束仍把 A/B/C 当作固定世界 X/Y/Z 轴。

**数学证据：两套几何互相矛盾。** 同一个输出对象在合成时采用旋转后的椭球，在物理约束时却采用未旋转椭球。只要角度不为 0 且三个半径不相等，两种方向半径一般就不相等。45 度、A=20、B=5 的例子中，旧约束给出 20，新几何给出约 6.9，差异不是阈值选择造成的，而是坐标系用错。

**辅助实验现象但不是独立证明：** v020 在 Pos0 frame 86 的 82 个检测中接受了 20 个 PCA 旋转，但可信形体目标没有改善，整帧 axis MAE 反而从 1.956 变为 2.129。这促使继续审查旋转后的下游约束，但它不能单独证明误差全由邻居约束造成，因为 v020 的支撑选择和 PCA 稳定门槛也可能贡献误差。

下一任对话可以直接沿下列原始证据复查，不需要只信本文结论：

- 旋转角数据结构：`C++/includes/CellLumen.hpp` 中 `DetectedCell.thetaX/thetaY/thetaZ`；
- 世界方向转局部轴的修复：`C++/src/CellLumen.cpp` 顶部的 `cellLumenEulerZYXToRotation` 和 `cellLumenDirectionInLocalAxes`；
- 旋转后方向半径与收缩梯度：同文件稳定支撑形体阶段的 `centerLineRadiusFromAxes` 及 `directionI/directionJ`；
- 旋转角真正进入合成输出：同文件的 `CellLumen::makeEllipsoids`；
- v020 实验日志和 CSV：`/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/ShapePCA/20260801_v020_phase1/pos0_f086/`。

存档时对应的主要源码位置约为 `CellLumen.cpp:57–126`、`CellLumen.cpp:9952–9976`、`CellLumen.cpp:10151–10170` 和 `CellLumen.cpp:13991–14015`。行号会随后续修改变动，因此复查时应优先搜索上述函数名。

目前没有完成“旧世界轴约束与新局部轴约束在真实 PCA 细胞上的 A/B 对照”。因此经验结论必须写成：源码中存在确定的坐标系错误，几何修复已经完成；修复能否让真实 PCA 形体指标变好，仍需专门实验验证。

#### 当前代码完成状态

这部分代码编写已经完成，不再只是“发现问题但尚未修改”：

- `cellLumenEulerZYXToRotation` 使用与 `Ellipsoid` 一致的世界坐标转换约定；
- `cellLumenDirectionInLocalAxes` 使用 `R.t()` 将世界中心线变换到局部 A/B/C 轴；
- 邻居方向半径计算已经使用局部方向；
- 方向约束的梯度也为两颗旋转椭球分别使用自己的局部方向；
- 合成椭球输出已经接收 `thetaX/thetaY/thetaZ`；
- 三个角度都严格为 0 时直接返回旧世界方向，不执行矩阵运算，保留旧公式的精确行为；
- 当前源码已成功编译。

#### 已验证与尚未验证

已经验证：完整 PCA 关闭时，最终旋转补丁后的 Pos0 frame 1 和 frame 86 CSV 与补丁前基准逐字节一致，SHA256 分别为 `fd5dd83c256499db02e78e197f498fddc5f2aa9bb9c96e6fad81116376540bac` 和 `c8effbab08074b767ee9bbf5c8bba40e531b75a4637ba6ca516e7df17fdb00ac`。因此零旋转分支没有改变当前 v019 行为。

尚未验证：开启完整 PCA 后，旋转邻居约束是否在真实倾斜细胞上比旧世界轴约束更准确。v020 本身没有改善可信形体目标，所以当前 `⚜️` 最佳 YAML 仍关闭 PCA，也不会产出旋转椭球。下一任对话必须把“几何代码已完成”和“旋转 PCA 已被真实数据证明有效”区分开。后者目前还没有完成。

建议下一步先做一个可解释的合成测试：放置一颗 A=20、B=5、旋转 45 度的椭球和一个右侧邻居，确认新代码计算的正右方向半径约 6.9，并确认零旋转时结果仍为旧公式。随后才对真实 PCA 开启结果做小规模回归。

---

## 7. 最稳妥低风险开发规则

这是用户明确要求长期遵守的开发方式：

1. 新算法优先增加选择，不覆盖或删除已验证旧逻辑。
2. 每个新功能用 YAML switch 封装。
3. switch 在 C++ 默认必须是 false。
4. 只有 Pavac 的独立 YAML 显式写 true 时才影响流程。
5. 禁止为了某一帧写死 frame 号。
6. 密度阶段尽量由图像本身连续测量，不由人工 GT 数量触发。
7. 每次代码修改写英文注释，说明修改原因和保护的旧行为。
8. 优先保证 missing 为 0，再考虑降低 unmatched。
9. 如果无法保证不影响其他数据集，先做风险评估并明确告知用户。
10. 对 C. elegans、A549、Drosophila 等旧最佳配置做 switch off 回归。

当前新增的连通亮团、owned valley、稳定支撑和完整 PCA 都遵循默认 false 规则。

---

## 8. 重要里程碑

统一索引：

```text
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/TuningHistory_cell_illumiante_Pavac/MILESTONE_INDEX.md
```

主要里程碑：

| 标记 | 作用 | 结果 |
| --- | --- | --- |
| `🟣POS1_best_20260728.0705.yaml` | Pavac 早中期起点 | 前 25 帧已有较好视觉结果，但晚期漏检严重 |
| `🟣POS1_best_20260729.2224.yaml` | frame 149 召回 | GT275，missing0，unmatched62 |
| `🟣POS1_best_20260730.2113.yaml` | 当时跨 Pos0/Pos1 中心基础 | 已知 GT676，missing0，unmatched98 |
| `🟣POS1_best_20260731.0218.yaml` | 连通亮团里程碑 | GT676，missing0，unmatched72；frame25 0 extra |
| `🟣shape v011` | 第一套全 21 帧稳定支撑回归 | GT854，missing0，unmatched169 |
| `🟣shape v014` | density owned valley | GT854，missing0，unmatched124 |
| `🟣shape v018` | mutual separation transfer | GT854，missing0，unmatched97 |
| `⚜️shape v019 flattened` | 当前最佳 | GT854，missing0，unmatched92 |

没有被标记的关键失败：

- v017 仍有 1 missing；
- v020 PCA 没有改善可信形体目标。

---

## 9. 文件组织

统一参数历史：

```text
/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/TuningHistory_cell_illumiante_Pavac
```

当前共 278 个 YAML：

```text
01_best_history           8
02_early_mid             50
03_f149_sequence         70
04_f149_tests            64
05_audits                13
06_live_tests            12
07_pos0_center           40
ShapeAudit_20260801      21
```

依赖完整性：

```text
parseable YAML: 278
base_config edges: 267
broken paths: 0
cycles: 0
```

外接硬盘输出根目录：

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset
```

带 `⚜️` 和 `🟣` 的输出目录已经与对应 YAML 一一记录在 `MILESTONE_INDEX.md`。不要凭相似名称猜测未标记历史运行的参数和分数。

---

## 10. 如何运行和验证

### 10.1 编译

```bash
cmake --build /Users/wangyiding/CellUniverse/C++/build-openmp-pavac -j8
```

### 10.2 单帧 Cell Lumen

命令格式来自 `C++/src/main.cpp`：

```bash
CELLUNIVERSE_THREADS=8 \
/Users/wangyiding/CellUniverse/C++/build-openmp-pavac/celluniverse \
  --cell-lumen \
  INPUT_FRAME.tif \
  OUTPUT_DIR \
  CONFIG.yaml \
  OUTPUT.csv
```

可选的第五个 Cell Lumen 参数是 `initial_prior.csv`。只有明确需要初始先验合并实验时才传入。纯亮度算法验证不要把人工 GT 当作这个参数。

### 10.3 验证

中心验证脚本：

```text
/Users/wangyiding/CellUniverse/C++/scripts/validate_pavac_centers.py
```

下一任任务应先打开脚本的 `--help`，再按当前证据使用：

```text
threshold = 18
GT Z scale = 4
output Z scale = 4
dense fraction = 0
one to one assignment
```

验证必须在检测完成后独立运行。命令、日志、配置 SHA256、输出 CSV 和 GT 版本都要保存。

---

## 11. 代码修改范围

当前未推送核心代码修改集中在：

```text
/Users/wangyiding/CellUniverse/C++/includes/CellLumen.hpp
/Users/wangyiding/CellUniverse/C++/includes/ConfigTypes.hpp
/Users/wangyiding/CellUniverse/C++/src/CellLumen.cpp
```

重要实现：

- 密度自适应候选召回和中心移动；
- 连通亮团桥厚分析；
- 独立峰和 owned valley；
- 后续椭球重复过滤保留已证明的真实分离对；
- 稳定三维连通支撑形体；
- 方向感知邻居物理约束；
- 默认关闭的完整 PCA；
- `DetectedCell` 的三个旋转角默认初始化为 0；
- 输出椭球可以携带 PCA 旋转；
- 全零旋转分支保留历史轴对齐行为。

最终旋转感知补丁之后已重新完成 8 核编译，并补做 switch off 兼容性回归。Pos0 frame 1 与 frame 86 的 CSV 仍与补丁前基准 byte identical：

```text
frame 1  fd5dd83c256499db02e78e197f498fddc5f2aa9bb9c96e6fad81116376540bac
frame 86 c8effbab08074b767ee9bbf5c8bba40e531b75a4637ba6ca516e7df17fdb00ac
```

本次实测时间约为 frame 1 15.84 秒、frame 86 7.79 秒。该测试证明完整 PCA 关闭时，最后的旋转输出和旋转感知邻居补丁没有改变这两个代表帧的既有结果。它不是 C. elegans、A549 和 Drosophila 的完整跨数据集回归。

---

## 12. 下一步最佳计划

### 第一优先级：扩展跨数据集安全回归

当前工作树已经编译，并且 Pavac Pos0 frame 1 与 frame 86 的 PCA switch off 哈希完全一致。下一步把相同方法扩展到旧数据集：

1. 用不启用 Pavac 新 switch 的旧配置跑代表帧；
2. 至少覆盖 C. elegans 的早期和高密度代表帧；
3. 再覆盖 A549 与 Drosophila 已验证代表帧；
4. 对比中心 CSV、数量、半径和旋转；
5. 如果任何全零旋转分支不一致，先修兼容性，不继续调 Pavac。

### 第二优先级：独立最佳 YAML 直接回归

用 `⚜️CellLuminate_DensityValleySupport_08012026.2254.yaml` 直接跑当前 21 个 GT 帧，确认结果与 v019 参数链完全相同。这样可把“解析相等”提升为“直接运行证据”。不需要重做人工 GT。

### 第三优先级：改进 C 半径

形体的下一个真正问题不是继续全局缩放，而是 frame 107 的 C 半径偏小。建议：

1. 对多个稳定支撑阈值记录 Z 边界位置；
2. 判断 C 偏小来自 Z 分辨率、噪声估计、边界截断还是邻居约束；
3. 使用各细胞自己的噪声倍数和阈值稳定性，不按 frame 写死；
4. 将 Z 支撑的最低厚度与显微镜体素比关联；
5. 只在多阈值的 XY 稳定且 Z 连续支撑存在时扩展 C；
6. 用邻居中心间距限制扩展，禁止严重包含；
7. 先检查 22 个可信目标，再做 21 帧中心零漏检回归。

不要因为总体体积比 1.087 看起来很好就停止。A/B 偏大与 C 偏小正在互相抵消。

### 第四优先级：评估 PCA，不急于启用

如果继续 PCA：

- 先让稳定支撑边界真正可靠；
- 分析为什么可信目标只有 1 个通过稳定轴门槛；
- 对近球体允许轴对齐回退，不强行制造方向；
- 旋转后邻居约束必须在局部轴坐标中计算；
- PCA 不能改变中心和数量；
- PCA 必须保留默认 false。

### 第五优先级：held out 通用性

当前 GT 来自人工逐步补充，容易过拟合已知帧。用户新创建 GT 时：

1. 先冻结 YAML；
2. 直接跑新帧；
3. 在不看 GT 的检测结果保存后才评估；
4. 记录候选在哪个阶段消失或变成 extra；
5. 优先寻找跨帧图像规律；
6. 不按新 frame 编号加例外。

### 第六优先级：主追踪流程

Cell Lumen 单帧中心与形体不等于完整主追踪流程。主算法还包含未来窗口、分裂、PCA 跟踪和大量 C. elegans 历史 gate。Pavac 主流程需要单独逐步验证：

- 内部 Z scale 7 与人工显示 Z scale 4 的关系；
- 未来至少两帧的支持；
- 分裂与合并行为；
- 新形体是否影响跟踪代价；
- 8 核并行一致性。

不要把 Cell Lumen 的 21 帧单帧结果直接说成完整 149 帧 lineage 已完成。

---

## 13. 当前未完成事项

- 独立 `⚜️` YAML 尚未以自己的路径直接重跑完整 21 帧；
- 最后旋转感知代码修改后的 Pavac 两帧 switch off byte regression 已通过，但 C. elegans、A549 和 Drosophila 仍待补；
- 12 pixel 严格规则仍有 24 missing；
- C 半径尤其 frame 107 偏小；
- PCA v020 未证明有效；
- frame 149 人工 GT 未完成；
- 全部 Pos0 和 Pos1 150 帧没有逐帧人工 GT；
- 完整主追踪流程仍需单独适配和验证；
- C. elegans、A549、Drosophila 的完整跨数据集回归尚未在最后补丁上完成。

---

## 14. 对下一任 Codex 的工作纪律

1. 先读本文件、`MILESTONE_INDEX.md`、`FINAL_VALIDATION.md` 和形体审核报告。
2. 不要重新从 0705 开始调参。
3. 不要把 GT 传给 Cell Lumen 检测命令。
4. 不要把 frame 149 的 unmatched 当成确定 extra。
5. 不要省略 18 pixel 验收条件。
6. 不要把 standalone 解析相等说成已经直接跑过。
7. 中心 recall 优先于 extra。
8. 形体只对可信人工目标做精确结论。
9. 新逻辑全部默认 false，并写英文注释。
10. 不按 frame 号写死参数。
11. 每个实验保存 YAML、run.log、输出 CSV、验证结果和 SHA256。
12. 有进展及时向用户汇报，不要长时间只显示“searching files”。

---

## 15. 推荐的当前 commit 文案

Title:

```text
Add density valley recovery and stable support ellipsoid fitting
```

Description:

```text
Cell Lumen now uses optional image density recovery, connected body evidence, and owned valley checks to keep nearby real cells while removing duplicate basins. It also fits ellipsoids from stable 3D support and applies rotation aware neighbor limits. All new paths are disabled by default.

The v019 setup recovered all 854 annotated Pavac centers with 0 missing and 92 unmatched detections under the accepted 18 pixel rule. Stable support reduced the median volume ratio on 22 trusted shape targets from 2.596 to 1.087 and reduced RMS shape error from 0.443 to 0.317. Full PCA remains experimental.
```

---

## 16. 最后一句话

到 2026-08-03 为止，Pavac 单帧亮度检测的中心召回已经取得明确阶段性成果：在接受的误差范围内，当前所有 854 个已标注中心无漏检；额外未匹配点主要由 unfinished frame 149 贡献。形体从明显过大的旧椭球显著接近人工体积，但 Z 半径还需要跨帧通用地改善。下一任任务应先补安全回归和独立 YAML 直接回归，再集中解决稳定支撑的 Z 边界，而不是继续为某一帧写死参数。

---

## 17. 2026-08-04 Goal 08032026.21.13 最终续档

### 17.1 最终中心结论与诚实边界

本轮重新枚举了 Pos0、Pos1、Pos7、Pos8 的所有直接 `Human/*.csv`。共有 32 个文件，因为 Pos8 frame 132 同时保留了 168、169、170 三个历史修订；验证器使用 `latest-mtime` 明确选择最新的 `132_168cells_pos8.csv`，因此实际验证帧数为 30。

| Scope | Frames | GT | Detections | Matched | Missing | Unmatched | Mean error | Max error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pos0 | 6 | 260 | 273 | 260 | 0 | 13 | 1.822337 | 15.469634 |
| Pos1 | 15 | 594 | 673 | 594 | 0 | 79 | 2.747457 | 17.335088 |
| Pos7 | 4 | 56 | 61 | 56 | 0 | 5 | 1.675338 | 13.673562 |
| Pos8 | 5 | 214 | 222 | 214 | 0 | 8 | 1.789585 | 13.205516 |
| **全部当前 GT** | **30** | **1,124** | **1,229** | **1,124** | **0** | **105** | **2.297676** | **17.335088** |
| 排除 unfinished Pos1 f149 | 29 | 849 | 892 | 849 | 0 | 43 | 2.109903 | 15.469634 |

这里的 `0 missing` 只表示每个人工中心在 18 scaled pixel 内有唯一算法中心，绝不能写成“坐标完全相等”。同理，`unmatched` 只是未与当前 GT 配对的算法中心；尤其 Pos1 f149 人工文件未完成，不能把其中 62 个 unmatched 全称为假阳性。

验证命令的固定语义：

```text
--threshold 18
--z-scale 4
--output-z-scale 4
--dense-fraction 0
--matching-objective max-cardinality-min-distance
```

Pos8 还明确使用：

```text
--duplicate-manual-frame-policy latest-mtime
```

GT 完整性证据：任务前后 32 份直接 `Human/*.csv` 的 SHA256、mtime 和字节数逐文件一致。证据目录：

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Diagnostics/20260804_final_code6_regression_and_gt_integrity
```

### 17.2 最终参数所有权和低风险开关

最终入口与 SHA256：

```text
Pos0/Pos1  841a1a4dcd80060f61ecd78049695722b92e812bc161b18db00d911977400f08
Pos7       fba1d72f372d15adc300061092572f6fe84cd11f606302d068f1fe8994e9f576
Pos8       b92da3d22b6a50b168558356e44640cf36bb1d9f681e2ab200826aed040b9fc3
PCA v021   3bbc2dcff6cb4141d6d71fbdcf5f4bc0a6cebfe3babb01ca5fb2fa98bb7d9597
```

Pos7 与 Pos8 各有自己的入口 YAML。两者只继承冻结的 Pos1 独立参数，并在各自文件里重复全部本轮适配值。这样未来只调整 Pos8 文件不会改变 Pos7。所有新代码路径在 `ConfigTypes.hpp` 中默认是 `false`；如果旧数据集 YAML 不显式启用，就不会进入新分支。

不要按帧号写死的原则得到严格遵守：稀疏/拥挤行为来自实时信号密度，Z 双峰来自当前细胞局部强度剖面，PCA 接受来自当前三维支撑的特征值间隔和跨阈值轴稳定度。

### 17.3 code 6 的真实原因和修复

Pos7 f3、Pos8 f6 的异常不是 Studio 随机崩溃，也不是文件损坏。Cell Lumen 的多个 percentile 分支在这些极端低对比帧都产生零个最终有效连通域，但早期 seeded watershed 其实已有候选；原流程丢弃这些候选后抛出 `no valid connected components after preprocessing`，程序以 code 6 退出。

修复增加 `seededWatershedFallbackWhenPercentileEmptyEnabled`，默认 `false`。只有所有 percentile 结果为空时，才把已经由图像计算出来的 seeded watershed 候选送入原来的后处理；任何正常 percentile 分支非空时都不触发。

最终 dataset-owned YAML 直接证据：

```text
Pos7 f3: exit 0, 8 cells, percentile candidates 0, watershed candidates 17
Pos8 f6: exit 0, 5 cells, percentile candidates 0, watershed candidates 9
```

日志都明确包含 `[CellLumen SeededWatershed EmptyPercentileFallback] enabled=1`，位于上面的 GT 完整性证据目录。

### 17.4 暗小近邻的召回方法

Pos8 f5 的近邻子细胞不是简单降低全局阈值就能安全恢复。降低阈值会在晚期拥挤帧产生大量局部碎片。本轮使用默认关闭的 Z-profile peak-pair rescue：

1. 从现有细胞邻域的真实体素强度建立 Z 剖面；
2. 要求出现两个局部峰，而不是单个宽峰；
3. 要求两个峰强度相对平衡；
4. 要求最小切片间隔；
5. 要求峰间谷具有足够显著性；
6. 新中心还必须满足与已有中心的物理距离约束；
7. 可在第二个峰附近用局部 XY 强度重新定位。

这是一种从图像中识别“同一 XY 邻域中两个 Z 分离细胞”的通用证据，不依赖 GT 数量或坐标。它在 Pos8 f5 恢复了缺失中心，使该帧 5/5、0 missing，代价为 1 个 unmatched。

### 17.5 为什么稀疏救援不会破坏 Pos8 f132

同一个 Z-profile rescue 若在高密度 frame 132 无条件启用，会把大量拥挤亮团局部峰误当新细胞。因此加入默认关闭的图像密度门控：当全帧 signal-density blend 超过 YAML 阈值时，关闭最终 Z-profile rescue。

同时，最终 connected-body merge 的方向距离比可根据实时信号密度自动收紧。九个 Pos7/Pos8 GT 帧中，只有 frame 132 的原始信号密度比达到 2.184 并跨过 1.5 的 gate；其他帧为 0.075 到 0.782，保持稀疏配置。没有任何 `if (frame == 132)` 或 174 至 194 的编号例外。

结果：Pos8 f132 使用最新 168-cell GT 时为 175 detections、168 matched、0 missing、7 unmatched，最小费用最大匹配下 mean 1.491、max 7.730。

### 17.6 过度拆分的处理与仍保留的 extra

Pos7/Pos8 初始最佳结果有 10 missing、18 unmatched。本轮最终为 0 missing、13 unmatched。Pos7 f32、Pos8 f1/f7/f67 已达到无 unmatched；Pos7 f1/f7/f33、Pos8 f5/f132 仍有少量 unmatched。

这不等于所有过度拆分都已在生物学意义上彻底解决。召回优先任务下，证据不够强的亮团没有被激进删除。尤其正在分裂、染色质解旋和三维不规则的大细胞，既可能呈现一个细胞内部多峰，也可能确实是两个刚分裂子细胞。后续减少 extra 必须继续寻找跨数据集可解释证据，不能用“检测数应等于 GT 数”作为停止条件。

### 17.7 倾斜长椭球：C++ 层真实根因

旧 PCA 不是完全不会计算旋转。它的问题是验收条件过严：要求三个主轴在多个支撑阈值下都稳定。长椭球的第一主轴通常稳定，但两个横截面轴在接近圆形时特征值相近，方向可以交换或旋转。旧逻辑因此把可信长轴和不可信横轴一起丢弃，回退为轴对齐椭球，于是所有 X/Y 线看起来平行。

v021 增加默认关闭的 `finalImageShapeStableSupportPcaLongAxisFirstEnabled`：

- 第一、第二特征值必须具有足够间隔，证明长轴确实分离；
- 长轴必须在多个稳定支撑阈值下方向一致；
- 若三个轴都稳定，仍使用完整 PCA；
- 若只有长轴稳定，保留长轴，把两个不确定横轴半径设为几何平均；
- 几何平均保持两个横轴乘积，因此保留椭球体积；
- 用确定性的正交基和右手系构造旋转，避免符号翻转；
- PCA 总开关关闭时仍输出历史八列且结果 byte-identical。

Pos7 frame 33：25 个检测中 21 个输出非零旋转。独立从 TIFF 体素计算长轴的审核中，15 个显著长椭球全部被算法接受，输出轴与像素轴的绝对点积中位数为 0.997655，最小为 0.938960。截图中向左倾斜的三个目标输出约 -33.5、-40.6、-47.9 度；近垂直目标约 87.8、91.4、103 度，不再全部平行。

### 17.8 倾斜长椭球：Studio 层隐藏的第二个根因

C++ 修好旋转后仍不能简单在 Studio 中执行 `C_raw = C_physical / z_scale` 并保持原 Euler 角。设物理椭球协方差为：

```text
Q_physical = R diag(A^2, B^2, C^2) R^T
```

体素坐标的缩放矩阵为 `S = diag(x_scale, y_scale, z_scale)`，正确变换是：

```text
Q_raw = S^-1 Q_physical S^-T
```

当椭球倾斜且 Z 比例不等于 XY 时，旋转与缩放不交换；只除 C 半径会给出错误外形和方向。Studio 新增 `physical_ellipsoid_to_raw_coordinates`，完整构造 `Q_raw`，重新做特征分解，按稳定顺序得到 raw radii 和右手正交旋转，再转换回 renderer 已有的 `Rz * Ry * Rx` Euler 约定。

兼容性边界：无 theta 的旧八列 CSV 或全零 theta 精确走历史路径；NaN、退化半径和数值分解失败有安全回退。五个针对性测试覆盖普通 XYZ 旋转、XZ 45 度、旧路径严格相等、退化/NaN 回退和方向半径重建，全部通过。真实 Pos7 frame 33 的 25 个椭球全部成功导入，21 个保持非零旋转，`z_scale=4` 精确保留，物理协方差最大相对误差为 `6.10e-08`。完整 headless Qt 套件在 46 个通过后卡在既有 modal/event-filter 测试，所以不能宣称全套测试通过。

### 17.9 中心偏移审计与被拒绝的实验

Pos8 f132 用户指出的三个暗近邻，初始 watershed anchor 大体合理；后续高分位局部 centroid 与 duplicate merge 会被更亮邻居拉偏。验证器旧的任意最大匹配还会选择总距离较差的合法配对，把该帧 max error 显示为 17.445。新 min-cost 匹配不改变 168 matched / 0 missing / 7 unmatched，但更诚实地报告 mean 1.491、max 7.730。

曾实现一个默认关闭的 crowded-anchor 实验。它确实让截图中的局部中心靠近初始峰，但全帧平均误差和 unmatched 变差，因此没有因局部视觉改善而保留。实验源码和 YAML 已完全撤回，重建后二进制 SHA 恢复，frame 132 CSV 与正式 v040 逐字节一致。外部失败证据仍保留用于未来研究：

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Diagnostics/20260804_pos8_f132_crowded_anchor_v041
```

未来若继续优化拥挤中心，应该联合建模多个候选对亮度支撑的所有权，而不是独立把每个中心吸向最近亮峰。

### 17.10 兼容性与直接运行证据

最终 Pos7/Pos8 dataset-owned YAML 直接运行九帧：

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/20260804_pos78_dataset_owned_yaml_direct_all9
```

九个 CSV 与正式选择的 v040 输出 9/9 byte-identical。

最终二进制直接重跑 Pos0/Pos1 21 帧：

```text
/Volumes/T9/🦠Cell Universe/🟣Output/⚡️CellLumen_AllRun🧪/❇️Pavac_Dataset/Regression/20260804_legacy_pos0_pos1_current1626e46b_all21
```

21/21 CSV 与冻结 v019 参考 byte-identical，仍为 854/854、0 missing、92 unmatched。C. elegans t085 的 65-cell 代表帧也与冻结参考 byte-identical。这证明默认关闭开关保护了这些已测范围；它不是 A549、Drosophila 或 C. elegans 全数据集回归。

### 17.11 Cell Genesis Studio 最终应用包

```text
/Users/wangyiding/CellUniverse/Cell_Genesis_Studio/Dist/Cell Genesis Studio.app
```

应用版本 0.1.1、build 4。`codesign --verify --deep --strict` 通过；包内源文件包含完整协方差转换与六位小数体素标定控件；参考 Cell Lumen 后端与签名后包内后端在真实 TIFF 上均 exit 0，21 行、8 列 CSV 在 absolute tolerance 0、relative tolerance 0 下完全相同。

签名会修改 Mach-O 字节，因此包内已签名 helper SHA 与未签名 C++ build SHA 不相同，不能用 `cmp` 判断。行为等价测试和构建日志中的 source hash unchanged 才是正确证据。

### 17.12 到此仍不能宣称完成的范围

- 105 个 unmatched 中有些可能是 extra，有些可能是 GT 未标细胞；尚未逐个得到生物学确认。
- Pos1 f149 GT 明确 unfinished；不应继续按它优化 extra。
- 所有 Pavac 时间帧并非都有人工 GT；结论只覆盖当前 30 个 GT 帧。
- 单帧 Cell Lumen 零漏检不等于完整 lineage tracking 已完成。
- 中心在阈值内 matched 不代表亚像素或逐像素精确；拥挤暗细胞仍有可改进的定位空间。
- A549、Drosophila、完整 C. elegans 与完整主追踪回归尚未完成。
- Studio 的针对性几何测试通过，但 headless Qt 全套测试因既有模态 UI 阻塞而没有完整结束。

### 17.13 下一任任务不得破坏的最终纪律

1. GT 永远只在检测完成后评估，不能作为 seed、数量上限、停止条件或局部参数来源。
2. 首先保证 missing 为 0，再减少有可靠图像证据的 extra。
3. 每次开始前重新枚举 GT，重复帧修订必须显式选择，不能默默混合。
4. 不按 frame、GT 坐标或 GT 数量硬编码。
5. 新算法开关默认 `false`；数据集入口自行 opt in。
6. Pos7 与 Pos8 配置保持数据集所有权，不能重新绑到一个会持续修改的共享 overlay。
7. PCA 角度属于物理 XYZ；任何非等距体素显示都必须变换完整协方差。
8. 最小费用最大匹配仅用于诚实后验衡量，不能反馈检测。
9. 局部改善若破坏全帧或旧数据集，宁可撤回，不把实验残留留在正式源码。
10. 汇报必须同时写明 threshold、Z scale、unfinished GT、unmatched 含义和回归覆盖范围。
