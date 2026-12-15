# -*- coding: utf-8 -*-
"""
02_train_random_forest.py

在训练集上拟合 StringIndexer + OneHotEncoder + VectorAssembler + RandomForestRegressor；
在验证集上比较候选超参，选出最优后用 train(+可选 val) 重训并落盘。

用法：
  spark-submit --master 'local[2]' --driver-memory 4g \
    src/modeling/random_forest/02_train_random_forest.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from pyspark.ml import Pipeline
from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.regression import RandomForestRegressor
from pyspark.sql import functions as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    BEST_PARAMS_PATH,
    DEFAULT_RF,
    FEATURE_PATH,
    NUMERIC_FEATURES,
    PIPELINE_PATH,
    RF_CANDIDATES,
    create_spark,
    ensure_dirs,
    file_uri,
)


def build_pipeline(params: dict) -> Pipeline:
    city_indexer = StringIndexer(
        inputCol="city", outputCol="city_index", handleInvalid="keep"
    )
    city_ohe = OneHotEncoder(
        inputCols=["city_index"], outputCols=["city_ohe"], handleInvalid="keep"
    )
    assembler = VectorAssembler(
        inputCols=NUMERIC_FEATURES + ["city_ohe"],
        outputCol="features",
        handleInvalid="skip",
    )
    rf = RandomForestRegressor(
        featuresCol="features",
        labelCol="label",
        predictionCol="prediction",
        numTrees=int(params["numTrees"]),
        maxDepth=int(params["maxDepth"]),
        maxBins=int(params["maxBins"]),
        seed=int(params["seed"]),
    )
    return Pipeline(stages=[city_indexer, city_ohe, assembler, rf])


def evaluate_rmse(model, df) -> float:
    pred = model.transform(df)
    evaluator = RegressionEvaluator(
        labelCol="label", predictionCol="prediction", metricName="rmse"
    )
    return float(evaluator.evaluate(pred))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--retrain-with-val",
        action="store_true",
        default=True,
        help="选参后用 train+val 重训（默认开启）",
    )
    parser.add_argument(
        "--no-retrain-with-val",
        action="store_true",
        help="选参后仅用 train 重训",
    )
    args = parser.parse_args()
    retrain_with_val = not args.no_retrain_with_val
    ensure_dirs()

    if not os.path.exists(FEATURE_PATH):
        raise FileNotFoundError(
            f"缺少特征表 {FEATURE_PATH}，请先运行 01_prepare_features.py"
        )

    spark = create_spark("rf_train_monthly_aqi")
    spark.sparkContext.setLogLevel("WARN")

    data = spark.read.parquet(file_uri(FEATURE_PATH))
    train = data.filter(F.col("split") == "train")
    val = data.filter(F.col("split") == "val")
    print(f"[info] train={train.count()} val={val.count()}")

    best_params = dict(DEFAULT_RF)
    best_rmse = float("inf")
    for params in RF_CANDIDATES:
        print(f"[tune] candidates={params}")
        model = build_pipeline(params).fit(train)
        rmse = evaluate_rmse(model, val)
        print(f"       val_rmse={rmse:.4f}")
        if rmse < best_rmse:
            best_rmse = rmse
            best_params = dict(params)

    print(f"[ok] best_params={best_params} val_rmse={best_rmse:.4f}")
    fit_df = train.unionByName(val) if retrain_with_val else train
    final_model = build_pipeline(best_params).fit(fit_df)

    if os.path.exists(PIPELINE_PATH):
        import shutil

        shutil.rmtree(PIPELINE_PATH)
    final_model.write().overwrite().save(file_uri(PIPELINE_PATH))

    with open(BEST_PARAMS_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {"params": best_params, "val_rmse": best_rmse, "retrain_with_val": retrain_with_val},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"[ok] model -> {PIPELINE_PATH}")
    print(f"[ok] params -> {BEST_PARAMS_PATH}")
    spark.stop()


if __name__ == "__main__":
    main()
