# 经验传授：Cell Lumen illuminate 适配 Pavac 低质量数据

存档日期：2026-08-03  
用途：让一个没有本对话记忆的新 Codex 任务，在不重复踩坑、不偷看 GT、不破坏既有数据集结果的前提下，继续推进 Pavac Pos0 与 Pos1 的细胞中心和三维形体。

---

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
