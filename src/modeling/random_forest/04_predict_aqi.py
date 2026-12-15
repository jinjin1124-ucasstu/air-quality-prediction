# -*- coding: utf-8 -*-
"""
04_predict_aqi.py

导出测试集预测、特征重要性，并写 src/modeling/results/random_forest/README.md。
可选生成真实 vs 预测散点图、特征重要性条形图。

用法：
  spark-submit --master 'local[2]' --driver-memory 4g \
    src/modeling/random_forest/04_predict_aqi.py
"""

from __future__ import annotations

import csv
import json
import os
import sys

from pyspark.ml import PipelineModel
from pyspark.ml.regression import RandomForestRegressionModel
from pyspark.sql import functions as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    BEST_PARAMS_PATH,
    FEATURE_PATH,
    FIGURE_DIR,
    IMPORTANCE_CSV,
    METRICS_CSV,
    NUMERIC_FEATURES,
    PIPELINE_PATH,
    PREDICTIONS_CSV,
    README_PATH,
    create_spark,
    ensure_dirs,
    file_uri,
)


def extract_rf_model(pipeline_model: PipelineModel) -> RandomForestRegressionModel:
    for stage in pipeline_model.stages:
        if isinstance(stage, RandomForestRegressionModel):
            return stage
    raise RuntimeError("Pipeline 中未找到 RandomForestRegressionModel")


def feature_names_from_pipeline(pipeline_model: PipelineModel) -> list[str]:
    """数值特征名 + One-Hot 城市列名（按 ML 属性展开）。"""
    names = list(NUMERIC_FEATURES)
    # OneHotEncoderModel 在 stages 里
    ohe = None
    indexer = None
    for stage in pipeline_model.stages:
        cls = stage.__class__.__name__
        if cls == "StringIndexerModel":
            indexer = stage
        if cls == "OneHotEncoderModel":
            ohe = stage
    if indexer is not None and ohe is not None:
        labels = list(indexer.labels)
        # Spark OHE 默认 dropLast=True
        drop_last = True
        try:
            drop_last = bool(ohe.getDropLast())
        except Exception:
            pass
        city_labels = labels[:-1] if drop_last and len(labels) > 0 else labels
        names.extend([f"city_{lab}" for lab in city_labels])
    return names


def _cjk_font_candidates() -> list[str]:
    """常见中文字体文件路径（存在则优先注册）。"""
    return [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
        "/usr/share/fonts/truetype/arphic/ukai.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        "/usr/share/fonts/truetype/droid/DroidSansFallback.ttf",
        os.path.expanduser("~/.local/share/fonts/NotoSansCJK-Regular.ttc"),
        os.path.join(os.path.dirname(__file__), "fonts", "NotoSansSC-Regular.otf"),
        os.path.join(os.path.dirname(__file__), "fonts", "NotoSansCJKsc-Regular.otf"),
    ]


def _setup_matplotlib_cjk():
    """
    配置 Matplotlib 中文字体。
    返回 (pyplot 模块, FontProperties|None)。
    若系统无 CJK 字体，FontProperties 为 None，调用方应对中文标签做 ASCII 回退。
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.font_manager import FontProperties

    family_names = [
        "Noto Sans CJK SC",
        "Noto Sans CJK JP",
        "Noto Sans CJK",
        "Source Han Sans SC",
        "WenQuanYi Zen Hei",
        "WenQuanYi Micro Hei",
        "Droid Sans Fallback",
        "SimHei",
        "Microsoft YaHei",
        "Arial Unicode MS",
    ]

    chosen_prop = None
    for path in _cjk_font_candidates():
        if not os.path.isfile(path):
            continue
        try:
            font_manager.fontManager.addfont(path)
            prop = FontProperties(fname=path)
            name = prop.get_name()
            plt.rcParams["font.family"] = "sans-serif"
            plt.rcParams["font.sans-serif"] = [name] + list(
                plt.rcParams.get("font.sans-serif", [])
            )
            plt.rcParams["axes.unicode_minus"] = False
            chosen_prop = prop
            print(f"[info] Matplotlib 使用中文字体文件：{path}")
            break
        except Exception as exc:
            print(f"[warn] 注册字体失败 {path}: {exc}")

    if chosen_prop is None:
        available = {f.name for f in font_manager.fontManager.ttflist}
        for name in family_names:
            if name in available:
                plt.rcParams["font.sans-serif"] = [name] + list(
                    plt.rcParams.get("font.sans-serif", [])
                )
                plt.rcParams["axes.unicode_minus"] = False
                chosen_prop = FontProperties(family=name)
                print(f"[info] Matplotlib 使用中文字体族：{name}")
                break

    if chosen_prop is None:
        print(
            "[warn] 未找到中文字体：重要性图中的 city_* 将显示为 city_#n，"
            "完整中文名见 figures/feature_importance_label_map.txt"
        )
    return plt, chosen_prop


def _has_non_ascii(text: str) -> bool:
    return any(ord(ch) > 127 for ch in text)


def _display_feature_labels(features: list[str], cjk_ok: bool):
    """有中文字体则原样显示；否则把含中文的 city_* 换成 city_#k，并返回对照表。"""
    if cjk_ok:
        return features, {}
    labels = []
    mapping = {}
    city_i = 0
    for feat in features:
        if feat.startswith("city_") and _has_non_ascii(feat):
            city_i += 1
            alias = f"city_#{city_i}"
            mapping[alias] = feat[len("city_") :]
            labels.append(alias)
        else:
            labels.append(feat)
    return labels, mapping


def save_scatter(pdf, path: str):
    try:
        plt, _ = _setup_matplotlib_cjk()

        fig, ax = plt.subplots(figsize=(6, 6))
        ax.scatter(pdf["label"], pdf["prediction"], s=8, alpha=0.35, c="#4C78A8")
        lo = float(min(pdf["label"].min(), pdf["prediction"].min()))
        hi = float(max(pdf["label"].max(), pdf["prediction"].max()))
        ax.plot([lo, hi], [lo, hi], color="#E45756", linewidth=1.5)
        ax.set_xlabel("Actual AQI")
        ax.set_ylabel("Predicted AQI")
        ax.set_title("AQI Actual vs Predicted (Test)")
        fig.tight_layout()
        fig.savefig(path, dpi=120)
        plt.close(fig)
        print(f"[ok] figure -> {path}")
    except Exception as exc:
        print(f"[warn] 散点图跳过：{exc}")


def save_importance_plot(rows: list[dict], path: str, top_n: int = 20):
    try:
        plt, font_prop = _setup_matplotlib_cjk()

        top = sorted(rows, key=lambda r: r["importance"], reverse=True)[:top_n]
        top = list(reversed(top))
        raw_names = [r["feature"] for r in top]
        values = [r["importance"] for r in top]
        labels, mapping = _display_feature_labels(raw_names, cjk_ok=font_prop is not None)

        fig, ax = plt.subplots(figsize=(9, 6.5))
        ax.barh(labels, values, color="#54A24B")
        title = "Feature Importance - Random Forest"
        if font_prop is not None:
            ax.set_title(title, fontproperties=font_prop)
            ax.set_xlabel("Importance", fontproperties=font_prop)
            for tick in ax.get_yticklabels():
                tick.set_fontproperties(font_prop)
        else:
            ax.set_xlabel("Importance")
            if mapping:
                ax.set_title(title + "\n(city_#n -> Chinese names in label_map.txt)")
            else:
                ax.set_title(title)

        fig.tight_layout()
        fig.savefig(path, dpi=120)
        plt.close(fig)
        print(f"[ok] figure -> {path}")

        map_path = os.path.join(os.path.dirname(path), "feature_importance_label_map.txt")
        with open(map_path, "w", encoding="utf-8") as f:
            f.write("# 特征重要性图 y 轴标签对照（仅当无中文字体时 city 使用别名）\n")
            if not mapping:
                f.write("# 当前图已直接显示中文城市名，无需别名。\n")
                for name, val in zip(raw_names, values):
                    f.write(f"{name}\t{val:.6f}\n")
            else:
                for alias, cn in mapping.items():
                    feat = "city_" + cn
                    imp = next(v for n, v in zip(raw_names, values) if n == feat)
                    f.write(f"{alias}\tcity_{cn}\t{imp:.6f}\n")
        print(f"[ok] label map -> {map_path}")
    except Exception as exc:
        print(f"[warn] 重要性图跳过：{exc}")


def write_readme(params: dict, n_pred: int):
    metrics_hint = METRICS_CSV if os.path.exists(METRICS_CSV) else "(先运行 03_evaluate_model.py)"
    text = f"""# 随机森林：城市月度 AQI 预测

## 数据来源

- 优先：Hive DWS `dws_city_month_indicator`（`hdfs://localhost:9000/warehouse/air/dws/city_month_indicator`）
- 回退：由 `data/processed/china_air_YYYY.parquet`（2022—2025）按城市×月×指标聚合，口径对齐 DWS（排除 `is_suspect`）

## 预测目标

预测某城市**下一个月**的平均 AQI。预测 M 月时仅使用 M-1 及更早月份指标，避免目标泄漏。

## 特征说明

| 特征 | 含义 |
|---|---|
| AQI_lag1/2/3 | 上月 / 前 2 月 / 前 3 月 AQI |
| PM25/PM10/SO2/NO2/CO/O3_lag1 | 上月污染物均值 |
| AQI_roll3 / PM25_roll3 / PM10_roll3 | 近 3 个月滚动均值（不含当月） |
| month | 目标月（1—12） |
| city（One-Hot） | 城市类别编码，不作连续数值 |

标签 `label` = 目标月真实 AQI。

## 划分

| 集合 | 年份 |
|---|---|
| 训练集 | 2022—2023 |
| 验证集 | 2024 |
| 测试集 | 2025 |

滞后特征要求城市月份连续；缺月不会把更早月份误当作「上月」。

## 模型参数

```json
{json.dumps(params, ensure_ascii=False, indent=2)}
```

算法：Spark MLlib `RandomForestRegressor`；城市经 `StringIndexer` + `OneHotEncoder` 后与数值特征 `VectorAssembler` 拼接。

## 输出文件

| 文件 | 内容 |
|---|---|
| `aqi_predictions.csv` | 城市、预测月份、真实 AQI、预测 AQI（测试集，{n_pred} 行） |
| `model_metrics.csv` | 各划分上 RF 与「上月基线」的 RMSE / MAE / R² |
| `feature_importance.csv` | 特征重要性 |
| `figures/` | 真实vs预测、重要性、残差分布示意 |

评价指标见：`src/modeling/results/random_forest/model_metrics.csv`（当前：`{metrics_hint}`）

完整复现步骤见：`README/随机森林部分复现文档.md`。

## 与 K-Means 的关系

K-Means 从城市维度刻画污染类型差异；本模块从时间维度预测下月 AQI。二者共用 DWS 月度指标，任务独立、互不替换。
"""
    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"[ok] README -> {README_PATH}")


def main():
    ensure_dirs()
    spark = create_spark("rf_predict_monthly_aqi")
    spark.sparkContext.setLogLevel("WARN")

    data = spark.read.parquet(file_uri(FEATURE_PATH))
    model = PipelineModel.load(file_uri(PIPELINE_PATH))
    test = data.filter(F.col("split") == "test")
    pred = (
        model.transform(test)
        .select(
            F.col("city"),
            F.col("year_month").alias("pred_month"),
            F.col("label").alias("actual_aqi"),
            F.col("prediction").alias("predicted_aqi"),
        )
        .orderBy("city", "pred_month")
    )
    pdf = pred.toPandas()
    pdf.to_csv(PREDICTIONS_CSV, index=False, encoding="utf-8-sig")
    print(f"[ok] predictions -> {PREDICTIONS_CSV} ({len(pdf)} rows)")

    rf = extract_rf_model(model)
    importances = rf.featureImportances.toArray().tolist()
    names = feature_names_from_pipeline(model)
    # 长度对齐（OHE 维度可能与 labels 推断略有出入时截断/补齐）
    if len(names) < len(importances):
        names = names + [f"f_{i}" for i in range(len(names), len(importances))]
    elif len(names) > len(importances):
        names = names[: len(importances)]

    rows = [
        {"feature": n, "importance": float(v)}
        for n, v in sorted(zip(names, importances), key=lambda x: -x[1])
    ]
    with open(IMPORTANCE_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["feature", "importance"])
        w.writeheader()
        w.writerows(rows)
    print(f"[ok] importance -> {IMPORTANCE_CSV}")

    save_scatter(
        pdf.rename(columns={"actual_aqi": "label", "predicted_aqi": "prediction"}),
        os.path.join(FIGURE_DIR, "actual_vs_predicted_test.png"),
    )
    save_importance_plot(rows, os.path.join(FIGURE_DIR, "feature_importance.png"))

    params = {}
    if os.path.exists(BEST_PARAMS_PATH):
        with open(BEST_PARAMS_PATH, encoding="utf-8") as f:
            params = json.load(f)
    write_readme(params, len(pdf))
    spark.stop()


if __name__ == "__main__":
    main()
