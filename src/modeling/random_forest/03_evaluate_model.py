# -*- coding: utf-8 -*-
"""
03_evaluate_model.py

评价随机森林与「上月 AQI 作为预测」基线：RMSE / MAE / R²。
写出 src/modeling/results/random_forest/model_metrics.csv，并生成误差相关图。

用法：
  spark-submit --master 'local[2]' --driver-memory 4g \
    src/modeling/random_forest/03_evaluate_model.py
"""

from __future__ import annotations

import os
import sys

from pyspark.ml import PipelineModel
from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.sql import functions as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    FEATURE_PATH,
    FIGURE_DIR,
    METRICS_CSV,
    PIPELINE_PATH,
    create_spark,
    ensure_dirs,
    file_uri,
)


def metrics_for(df, pred_col: str) -> dict:
    out = {}
    for name in ("rmse", "mae", "r2"):
        ev = RegressionEvaluator(
            labelCol="label", predictionCol=pred_col, metricName=name
        )
        out[name] = float(ev.evaluate(df))
    return out


def save_residual_plot(pdf, path: str):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        resid = pdf["label"] - pdf["prediction"]
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.hist(resid, bins=40, color="#4C78A8", edgecolor="white")
        ax.axvline(0, color="#E45756", linestyle="--", label="Zero Residual")
        ax.set_title("Residuals Distribution (Test)")
        ax.set_xlabel("Residual (true - pred)")
        ax.set_ylabel("Count")
        ax.legend()
        fig.tight_layout()
        fig.savefig(path, dpi=120)
        plt.close(fig)
        print(f"[ok] figure -> {path}")
    except Exception as exc:
        print(f"[warn] 残差图跳过：{exc}")


def main():
    ensure_dirs()
    if not os.path.exists(PIPELINE_PATH):
        raise FileNotFoundError(f"缺少模型 {PIPELINE_PATH}，请先运行 02_train_random_forest.py")

    spark = create_spark("rf_eval_monthly_aqi")
    spark.sparkContext.setLogLevel("WARN")
    data = spark.read.parquet(file_uri(FEATURE_PATH))
    model = PipelineModel.load(file_uri(PIPELINE_PATH))

    rows = []
    for split in ("train", "val", "test"):
        part = data.filter(F.col("split") == split)
        if part.count() == 0:
            continue
        pred = model.transform(part).withColumn("baseline_pred", F.col("AQI_lag1"))
        rf_m = metrics_for(pred, "prediction")
        bl_m = metrics_for(pred, "baseline_pred")
        rows.append(
            {
                "split": split,
                "model": "random_forest",
                "rmse": rf_m["rmse"],
                "mae": rf_m["mae"],
                "r2": rf_m["r2"],
            }
        )
        rows.append(
            {
                "split": split,
                "model": "baseline_lag1",
                "rmse": bl_m["rmse"],
                "mae": bl_m["mae"],
                "r2": bl_m["r2"],
            }
        )
        print(
            f"[{split}] RF rmse={rf_m['rmse']:.4f} mae={rf_m['mae']:.4f} r2={rf_m['r2']:.4f} | "
            f"baseline rmse={bl_m['rmse']:.4f}"
        )

    # 写 CSV
    import csv

    with open(METRICS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["split", "model", "rmse", "mae", "r2"])
        w.writeheader()
        w.writerows(rows)
    print(f"[ok] metrics -> {METRICS_CSV}")

    test_pdf = (
        model.transform(data.filter(F.col("split") == "test"))
        .select("label", "prediction")
        .toPandas()
    )
    save_residual_plot(test_pdf, os.path.join(FIGURE_DIR, "residuals_test.png"))

    # 有效性判定
    rf_test = next(r for r in rows if r["split"] == "test" and r["model"] == "random_forest")
    bl_test = next(r for r in rows if r["split"] == "test" and r["model"] == "baseline_lag1")
    if rf_test["rmse"] < bl_test["rmse"]:
        print("[ok] 测试集上随机森林优于上月基线")
    else:
        print("[warn] 测试集上随机森林未优于上月基线，需检查特征或调参")

    spark.stop()


if __name__ == "__main__":
    main()
