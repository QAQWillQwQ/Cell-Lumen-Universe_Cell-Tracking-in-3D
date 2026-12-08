# Pos4 第 1–37 帧超大椭球开发配置

顶层入口是 [Cell_illuminate_PersistentBasinEndpointReview_20261201.1421.yaml](../../../config/Algorithm_Yaml/Cell_Universe_Full_Pipline/Development/PersistentBasinEndpointReview_20261201.1421/Cell_illuminate_PersistentBasinEndpointReview_20261201.1421.yaml)。这版沿用 C++ 原生亮度检测、Python 跟踪和全部八个后续阶段。基线开启 `merge_source_review: persistent_image_basins`，最终图像证据阶段开启 `shared_endpoint_recenter: bounded_unique_peak`。该版本的发布状态为开发配置。完整连续运行的结果以该次运行的输出和评测为准。

### 从科学源代码启动

在允许写入 T9 的终端执行以下命令。第一次运行使用配置内预留的新目录，预测 CSV 也会写入该目录下的 `delivery`。

```sh
CPP='/Users/wangyiding/CellUniverse/C++'
PY='/Volumes/T9/🦠Cell Universe/🟣Output/⎔Cell_Universe_Studio_App_Biuld/Required_Build_Resources/Python_3.12_Studio_And_Algorithms/bin/python'
ROOT='/Volumes/T9/🦠Cell Universe/🟣Output/1️⃣🧪Experiment🔬/pos4_overcontainment_20261201.1421'
VERSION=PersistentBasinEndpointReview_20261201.1421
YAML="$CPP/config/Algorithm_Yaml/Cell_Universe_Full_Pipline/Development/$VERSION/Cell_illuminate_$VERSION.yaml"
"$PY" -B "$CPP/scripts/run_cell_universe_pipeline.py" --prepare --config "$YAML" --cpp-root "$CPP" &&
    "$PY" -B "$CPP/scripts/run_cell_universe_pipeline.py" --launch --root "$ROOT"
```

本次作业只把 2026-11-19 的第 1 帧人工 CSV 交给初始化阶段，第 2–37 帧使用原始 TIFF 生成预测。准备程序另外冻结 2026-11-29 的评测 CSV，队列在预测完成、结果校验并封存后进行 GT 对比。评测器按预测覆盖的帧取参考记录。读 `Pos4/evaluation/evaluation.json` 时，第 1 帧是已知输入。

### 单独核查预测椭球包入的 GT 中心

在 `$ROOT/run_state.json` 及 `$ROOT/Pos4/run_state.json` 确认运行结束后，下面的命令只统计第 2–37 帧。它列出同一个有方向的预测椭球同时包入的 GT 中心，分别报告预测和人工几何中出现这种情况的帧与身份。

```sh
GT="$CPP/config/Cell_Datasets_Ground_Truth/Dr.Pavac's Datasets/Pos4/1~38✅39-60⚠️Pos4_11292026.1532.csv"
PRED="$ROOT/delivery/Pos4_f1_37_FullPipeline_NeedsReview_20261201.1421.csv"
"$PY" -B "$CPP/scripts/evaluate_studio_overcontainment.py" \
    --prediction "$PRED" --gt "$GT" --reviewed-through 1 --start 2 --end 37
```

再次运行时，复制顶层 YAML 到一个新的 T9 实验目录，更新副本中的 `output_root`、`run_tag` 与 `delivery_dir`，同步替换命令中的 `YAML`、`ROOT` 和结果文件名。八份科学配置通过 `celluniverse://` 从所选算法安装目录解析。
