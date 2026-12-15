# -*- coding: utf-8 -*-
"""
05_baseline_linear_regression.py

环节三 / 对照实验：线性回归基线（与随机森林 02 脚本同口径）

目的：判断随机森林相对线性模型的增益来自“模型”还是“特征”。
为保证比较公平，与随机森林共用：
    · 同一份特征表 feature_table.parquet（同一目标变量 label=AQI、同一组特征列）
    · 同一套时间划分：2022—2023 训练 / 2024 验证 / 2025 测试
    · 同样的有效样本（构造特征时已按“连续月约束 + 非空”过滤）
流程：
    1) 在验证集上选正则化系数 regParam（候选 0.01 / 0.1 / 1.0）
    2) 用选中的参数在“训练集 + 验证集”上重新拟合
    3) 在 2025 年测试集上计算 RMSE / MAE / R²，写入 lr_metrics.csv

用法（仓库根目录）：
    python src/modeling/random_forest/05_baseline_linear_regression.py
"""
from __future__ import annotations

import json
import os
import sys
import time

from pyspark.ml import Pipeline
from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.regression import LinearRegression
from pyspark.sql import functions as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (  # noqa: E402
    FEATURE_PATH,
    NUMERIC_FEATURES,
    RESULT_DIR,
    create_spark,
    ensure_dirs,
    file_uri,
)

# 候选正则化系数（L2），在验证集上选
REG_CANDIDATES = [0.01, 0.1, 1.0]
MAX_ITER = 200
OUT_CSV = os.path.join(RESULT_DIR, "lr_metrics.csv")
OUT_JSON = os.path.join(RESULT_DIR, "lr_best_param.json")


def build_pipeline(reg_param: float) -> Pipeline:
    return Pipeline(stages=[
        StringIndexer(inputCol="city", outputCol="city_index", handleInvalid="keep"),
        OneHotEncoder(inputCols=["city_index"], outputCols=["city_ohe"], handleInvalid="keep"),
        VectorAssembler(inputCols=NUMERIC_FEATURES + ["city_ohe"],
                        outputCol="features", handleInvalid="skip"),
        LinearRegression(featuresCol="features", labelCol="label",
                         predictionCol="prediction", regParam=reg_param,
                         elasticNetParam=0.0, maxIter=MAX_ITER, standardization=True),
    ])


def evaluate(pred, metric: str) -> float:
    ev = RegressionEvaluator(labelCol="label", predictionCol="prediction", metricName=metric)
    return float(ev.evaluate(pred))


def main():
    ensure_dirs()
    if not os.path.exists(FEATURE_PATH):
        raise FileNotFoundError(f"缺少特征表 {FEATURE_PATH}，请先运行 01_prepare_features.py")

    spark = create_spark("lr_baseline_monthly_aqi")
    spark.sparkContext.setLogLevel("WARN")

    data = spark.read.parquet(file_uri(FEATURE_PATH))
    train = data.filter(F.col("split") == "train")
    val = data.filter(F.col("split") == "val")
    test = data.filter(F.col("split") == "test")
    n_train, n_val, n_test = train.count(), val.count(), test.count()
    print(f"[info] train={n_train} val={n_val} test={n_test}")

    # 1) 验证集选参
    best_reg, best_rmse = REG_CANDIDATES[0], float("inf")
    for reg in REG_CANDIDATES:
        m = build_pipeline(reg).fit(train)
        rmse = evaluate(m.transform(val), "rmse")
        print(f"[tune] regParam={reg:<5} val_rmse={rmse:.4f}")
        if rmse < best_rmse:
            best_reg, best_rmse = reg, rmse
    print(f"[ok] 选中 regParam={best_reg}（val_rmse={best_rmse:.4f}）")

    # 2) 训练集 + 验证集重拟合
    t0 = time.time()
    final = build_pipeline(best_reg).fit(train.unionByName(val))
    seconds = time.time() - t0

    # 3) 测试集评估
    pred = final.transform(test)
    res = {k: evaluate(pred, k) for k in ("rmse", "mae", "r2")}
    print(f"[test] RMSE={res['rmse']:.4f} MAE={res['mae']:.4f} R2={res['r2']:.4f}")

    # 4) 落盘
    with open(OUT_CSV, "w", encoding="utf-8-sig") as fh:
        fh.write("model,reg_param,max_iter,standardization,select_rmse,"
                 "test_rmse,test_mae,test_r2,train_rows,test_rows,fit_seconds\n")
        fh.write(f"linear_regression,{best_reg},{MAX_ITER},True,{best_rmse:.4f},"
                 f"{res['rmse']:.4f},{res['mae']:.4f},{res['r2']:.4f},"
                 f"{n_train + n_val},{n_test},{seconds:.1f}\n")
    json.dump({"reg_param": best_reg, "max_iter": MAX_ITER,
               "standardization": True, "select_rmse": round(best_rmse, 4),
               "test": {k: round(v, 4) for k, v in res.items()},
               "train_rows": n_train + n_val, "test_rows": n_test},
              open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(f"[ok] metrics -> {OUT_CSV}")
    print(f"[ok] params  -> {OUT_JSON}")
    spark.stop()


if __name__ == "__main__":
    main()
