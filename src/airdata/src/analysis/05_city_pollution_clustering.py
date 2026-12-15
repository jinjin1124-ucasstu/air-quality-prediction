
# -*- coding: utf-8 -*-
"""
05_city_pollution_clustering.py

项目：基于 Hadoop + Spark + Hive 的空气质量预测与可视化系统
功能：基于 K-Means 的全国城市空气质量聚类分析

分析范围：2022—2025 年
聚类对象：全国城市
聚类特征：AQI、PM2.5、PM10、SO2、NO2、CO、O3
聚类数量：K=2 至 K=8
评价指标：Silhouette、WSSSE

输出目录：
src/results/clustering/
"""

import os
import sys
import traceback

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.ml.feature import VectorAssembler, StandardScaler
from pyspark.ml.clustering import KMeans
from pyspark.ml.evaluation import ClusteringEvaluator


# ============================================================
# 1. 导入项目公共配置
# ============================================================

# 从脚本位置推算 airdata 根：<airdata>/src/analysis/05_*.py
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
SRC_DIR = os.path.join(PROJECT_ROOT, "src")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from common.config import (
    HDFS_DEFAULT_FS,
    DWS_CITY_MONTH_INDICATOR_PATH,
    ANALYSIS_YEARS,
    SPARK_APP_NAME,
    SPARK_SHUFFLE_PARTITIONS,
    SPARK_TIMEZONE,
    CLUSTERING_RESULT_DIR
)


# ============================================================
# 2. 分析参数
# ============================================================

FEATURE_MAP = {
    "AQI": "AQI",
    "PM2.5_24h": "PM25_24h",
    "PM10_24h": "PM10_24h",
    "SO2_24h": "SO2_24h",
    "NO2_24h": "NO2_24h",
    "CO_24h": "CO_24h",
    "O3_8h": "O3_8h"
}

FEATURE_NAMES = list(FEATURE_MAP.values())

# AQI 保留原始尺度，其余污染物进行 log1p 变换
LOG_FEATURES = [
    "PM25_24h",
    "PM10_24h",
    "SO2_24h",
    "NO2_24h",
    "CO_24h",
    "O3_8h"
]

# K 值搜索范围
K_VALUES = list(range(2, 9))

RANDOM_SEED = 42
MAX_ITER = 100

# 输出目录
OUTPUT_ROOT = CLUSTERING_RESULT_DIR

FEATURE_PARQUET = os.path.join(
    OUTPUT_ROOT, "city_pollution_features_parquet"
)
FEATURE_CSV = os.path.join(
    OUTPUT_ROOT, "city_pollution_features_csv"
)

EVALUATION_PARQUET = os.path.join(
    OUTPUT_ROOT, "city_clustering_evaluation_parquet"
)
EVALUATION_CSV = os.path.join(
    OUTPUT_ROOT, "city_clustering_evaluation_csv"
)

RESULT_PARQUET = os.path.join(
    OUTPUT_ROOT, "city_pollution_clustering_parquet"
)
RESULT_CSV = os.path.join(
    OUTPUT_ROOT, "city_pollution_clustering_csv"
)

PROFILE_PARQUET = os.path.join(
    OUTPUT_ROOT, "city_cluster_profile_parquet"
)
PROFILE_CSV = os.path.join(
    OUTPUT_ROOT, "city_cluster_profile_csv"
)


# ============================================================
# 3. 创建 SparkSession
# ============================================================

def create_spark():

    spark = (
        SparkSession.builder
        .appName(SPARK_APP_NAME + "_CityClustering")
        .config(
            "spark.sql.shuffle.partitions",
            str(SPARK_SHUFFLE_PARTITIONS)
        )
        .config(
            "spark.sql.session.timeZone",
            SPARK_TIMEZONE
        )
        .config(
            "spark.hadoop.fs.defaultFS",
            HDFS_DEFAULT_FS
        )
        .getOrCreate()
    )

    spark.sparkContext.setLogLevel("WARN")

    return spark


# ============================================================
# 4. 统一保存结果
# ============================================================

def save_result(df, parquet_path, csv_path):

    parquet_uri = "file://" + parquet_path
    csv_uri = "file://" + csv_path

    (
        df.coalesce(1)
        .write
        .mode("overwrite")
        .orc(parquet_uri)
    )

    (
        df.coalesce(1)
        .write
        .mode("overwrite")
        .option("header", True)
        .option("encoding", "UTF-8")
        .csv(csv_uri)
    )

    print("Parquet 保存成功：", parquet_path)
    print("CSV 保存成功：", csv_path)


# ============================================================
# 5. 读取 DWS 数据
# ============================================================

def load_dws_data(spark):

    print("\n" + "=" * 80)
    print("第一步：读取 Hive DWS 城市月度指标数据")
    print("=" * 80)

    # DWS 由 Spark ETL 按 year/month 分区写出（Parquet），与 01—04 读的是同一份数据。
    source = spark.read.parquet(DWS_CITY_MONTH_INDICATOR_PATH)

    data = (
        source
        .filter(F.col("year").cast("string").isin(*ANALYSIS_YEARS))
        .filter(F.col("indicator").isin(*FEATURE_MAP.keys()))
        .select(
            "city",
            "indicator",
            "record_count",
            "avg_value"
        )
        .filter(F.col("record_count") > 0)
        .filter(F.col("avg_value").isNotNull())
    )

    print("分析年度：", ANALYSIS_YEARS)
    print("聚类指标：", list(FEATURE_MAP.keys()))

    data.groupBy("indicator").agg(
        F.count("*").alias("city_month_rows"),
        F.countDistinct("city").alias("city_count"),
        F.sum("record_count").alias("total_records")
    ).orderBy("indicator").show(20, False)

    return data


# ============================================================
# 6. 构建城市级聚类特征
# ============================================================

def build_city_features(data):

    print("\n" + "=" * 80)
    print("第二步：构建城市级空气质量特征")
    print("=" * 80)

    # 使用 record_count 对城市月度均值进行加权
    city_indicator = (
        data
        .groupBy("city", "indicator")
        .agg(
            (
                F.sum(
                    F.col("avg_value") * F.col("record_count")
                ) / F.sum("record_count")
            ).alias("weighted_avg")
        )
    )

    # 将长表转换为宽表
    pivoted = (
        city_indicator
        .groupBy("city")
        .pivot("indicator", list(FEATURE_MAP.keys()))
        .agg(F.first("weighted_avg"))
    )

    # 使用安全字段名称，避免 PM2.5 中的点号影响列引用
    city_features = pivoted.select(
        F.col("city"),
        *[
            F.col("`" + indicator + "`").alias(alias)
            for indicator, alias in FEATURE_MAP.items()
        ]
    )

    city_features = city_features.cache()

    city_count = city_features.count()

    print("城市样本数量：", city_count)

    if city_count == 0:
        raise ValueError("城市特征数据为空，无法执行聚类。")

    # 检查每个特征的缺失数量和负值数量
    print("\n城市特征质量检查：")

    for feature in FEATURE_NAMES:

        missing_count = (
            city_features
            .filter(F.col(feature).isNull())
            .count()
        )

        negative_count = (
            city_features
            .filter(F.col(feature) < 0)
            .count()
        )

        print(
            "{}：缺失数量={}，负值数量={}".format(
                feature,
                missing_count,
                negative_count
            )
        )

        if negative_count > 0:
            raise ValueError(
                "{} 存在负值，请先检查数据来源。".format(feature)
            )

        # 对缺失值使用城市样本中位数填补
        if missing_count > 0:

            median_values = city_features.approxQuantile(
                feature,
                [0.5],
                0.001
            )

            if not median_values:
                raise ValueError(
                    "{} 全部缺失，无法计算中位数。".format(feature)
                )

            median_value = median_values[0]

            city_features = city_features.fillna(
                {feature: float(median_value)}
            )

            print(
                "{} 缺失值使用中位数 {} 填补".format(
                    feature,
                    median_value
                )
            )

    # 检查是否存在 NaN 或无穷值
    for feature in FEATURE_NAMES:

        invalid_count = (
            city_features
            .filter(
                F.isnan(F.col(feature))
                | (F.abs(F.col(feature)) == float("inf"))
            )
            .count()
        )

        if invalid_count > 0:
            raise ValueError(
                "{} 存在 NaN 或无穷值。".format(feature)
            )

    print("\n城市特征样本：")
    city_features.show(10, False)

    return city_features


# ============================================================
# 7. 特征变换与标准化
# ============================================================

def prepare_features(city_features):

    print("\n" + "=" * 80)
    print("第三步：特征变换与标准化")
    print("=" * 80)

    transformed = city_features

    # 污染物浓度采用 log1p 变换
    # AQI 保持原始尺度
    for feature in LOG_FEATURES:

        transformed = transformed.withColumn(
            feature,
            F.log(F.col(feature) + F.lit(1.0))
        )

    assembler = VectorAssembler(
        inputCols=FEATURE_NAMES,
        outputCol="raw_features",
        handleInvalid="error"
    )

    assembled = assembler.transform(transformed)

    scaler = StandardScaler(
        inputCol="raw_features",
        outputCol="scaled_features",
        withStd=True,
        withMean=True
    )

    scaler_model = scaler.fit(assembled)

    scaled_data = scaler_model.transform(assembled)

    # 固定并行度：K-Means 的 k-means|| 初始化按分区并行抽样，
    # 分区结构不同会抽到不同的初始中心、收敛到不同的局部最优。
    # 342 个城市的数据量下合并为单分区没有性能影响，却能让结果可复现。
    scaled_data = scaled_data.coalesce(1).cache()

    print("参与聚类的特征：", FEATURE_NAMES)
    print("特征变换：污染物浓度采用 log1p")
    print("标准化方法：StandardScaler")
    print("标准化参数：withStd=True, withMean=True")
    print("并行度：coalesce(1)（保证 K-Means 结果可复现）")

    return scaled_data


# ============================================================
# 8. K 值评估
# ============================================================

def evaluate_k_values(spark, scaled_data):

    print("\n" + "=" * 80)
    print("第四步：K 值评估")
    print("=" * 80)

    evaluator = ClusteringEvaluator(
        featuresCol="scaled_features",
        predictionCol="prediction",
        metricName="silhouette",
        distanceMeasure="squaredEuclidean"
    )

    evaluation_rows = []

    best_score = float("-inf")
    best_k = None
    best_model = None
    best_predictions = None

    for k in K_VALUES:

        print("\n正在训练 K = {}".format(k))

        kmeans = KMeans(
            k=k,
            seed=RANDOM_SEED,
            maxIter=MAX_ITER,
            tol=1e-4,
            initMode="k-means||",
            featuresCol="scaled_features",
            predictionCol="prediction"
        )

        model = kmeans.fit(scaled_data)

        predictions = model.transform(scaled_data)

        silhouette = evaluator.evaluate(predictions)

        # WSSSE：簇内平方误差和
        wssse = float(model.summary.trainingCost)

        evaluation_rows.append(
            (
                int(k),
                float(silhouette),
                wssse
            )
        )

        print(
            "K={}，Silhouette={:.6f}，WSSSE={:.6f}".format(
                k,
                silhouette,
                wssse
            )
        )

        if silhouette > best_score:

            best_score = silhouette
            best_k = k
            best_model = model
            best_predictions = predictions

    # --------------------------------------------------------
    # 关键修复：
    # 不再使用 spark.createDataFrame(evaluation_rows, ...)
    #
    # 该接口会将 Python 列表转换为 RDD，触发旧版 PySpark
    # cloudpickle 与 Python 3.12 的序列化兼容问题。
    #
    # 改用 Spark SQL 构造结果，不经过 Python RDD 序列化。
    # --------------------------------------------------------

    sql_rows = []

    for k, silhouette, wssse in evaluation_rows:

        sql_rows.append(
            "SELECT "
            "CAST({} AS INT) AS k, "
            "CAST({} AS DOUBLE) AS silhouette, "
            "CAST({} AS DOUBLE) AS wssse".format(
                int(k),
                format(float(silhouette), ".17g"),
                format(float(wssse), ".17g")
            )
        )

    evaluation_sql = " UNION ALL ".join(sql_rows)

    evaluation_df = spark.sql(
        evaluation_sql
    ).orderBy("k")

    print("\nK 值评估结果：")
    evaluation_df.show(20, False)

    print(
        "根据轮廓系数初步选择的 K 值：{}，Silhouette={:.6f}".format(
            best_k,
            best_score
        )
    )

    return (
        evaluation_df,
        best_k,
        best_model,
        best_predictions
    )


# ============================================================
# 9. 生成城市聚类结果
# ============================================================

def build_cluster_results(
    city_features,
    best_predictions,
    best_k
):

    print("\n" + "=" * 80)
    print("第五步：生成城市聚类结果")
    print("=" * 80)

    predictions = best_predictions.select(
        "city",
        "prediction"
    ).withColumnRenamed(
        "prediction",
        "cluster"
    )

    results = city_features.join(
        predictions,
        on="city",
        how="inner"
    )

    results = results.withColumn(
        "cluster",
        F.col("cluster").cast("int")
    )

    print("最终聚类数量：", best_k)
    print("城市聚类分布：")

    results.groupBy("cluster").agg(
        F.count("*").alias("city_count")
    ).orderBy("cluster").show(20, False)

    print("城市聚类结果样本：")
    results.orderBy("cluster", "city").show(30, False)

    return results


# ============================================================
# 10. 聚类特征画像
# ============================================================

def build_cluster_profile(results):

    print("\n" + "=" * 80)
    print("第六步：生成聚类特征画像")
    print("=" * 80)

    aggregations = [
        F.count("*").alias("city_count")
    ]

    # 使用未进行 log1p 变换的原始城市均值
    for feature in FEATURE_NAMES:

        aggregations.append(
            F.avg(F.col(feature)).alias(
                "avg_" + feature
            )
        )

        aggregations.append(
            F.min(F.col(feature)).alias(
                "min_" + feature
            )
        )

        aggregations.append(
            F.max(F.col(feature)).alias(
                "max_" + feature
            )
        )

    profile = (
        results
        .groupBy("cluster")
        .agg(*aggregations)
        .orderBy("cluster")
    )

    print("聚类特征画像：")
    profile.show(20, False)

    return profile


# ============================================================
# 11. 主程序
# ============================================================

def main():

    spark = None

    try:

        os.makedirs(OUTPUT_ROOT, exist_ok=True)

        print("=" * 80)
        print("全国城市空气质量 K-Means 聚类分析")
        print("=" * 80)

        print("分析年度：", ANALYSIS_YEARS)
        print("城市聚类特征：", FEATURE_NAMES)
        print("K 值范围：", K_VALUES)
        print("随机种子：", RANDOM_SEED)

        spark = create_spark()

        # 1. 读取 DWS 数据
        data = load_dws_data(spark)

        # 2. 构建城市级特征
        city_features = build_city_features(data)

        # 保存城市特征
        save_result(
            city_features,
            FEATURE_PARQUET,
            FEATURE_CSV
        )

        # 3. 特征变换与标准化
        scaled_data = prepare_features(city_features)

        # 4. K 值评估
        (
            evaluation_df,
            best_k,
            best_model,
            best_predictions
        ) = evaluate_k_values(spark, scaled_data)

        # 保存 K 值评估结果
        save_result(
            evaluation_df,
            EVALUATION_PARQUET,
            EVALUATION_CSV
        )

        # 5. 城市聚类
        cluster_results = build_cluster_results(
            city_features,
            best_predictions,
            best_k
        )

        # 保存城市聚类结果
        save_result(
            cluster_results,
            RESULT_PARQUET,
            RESULT_CSV
        )

        # 6. 聚类画像
        cluster_profile = build_cluster_profile(
            cluster_results
        )

        # 保存聚类画像
        save_result(
            cluster_profile,
            PROFILE_PARQUET,
            PROFILE_CSV
        )

        print("\n" + "=" * 80)
        print("全国城市 K-Means 聚类分析完成")
        print("=" * 80)

        print("城市数量：", city_features.count())
        print("最终 K 值：", best_k)

        print("\n结果文件：")
        print(FEATURE_PARQUET)
        print(FEATURE_CSV)
        print(EVALUATION_PARQUET)
        print(EVALUATION_CSV)
        print(RESULT_PARQUET)
        print(RESULT_CSV)
        print(PROFILE_PARQUET)
        print(PROFILE_CSV)

    except Exception as e:

        print("\n程序执行失败：")
        print(str(e))
        traceback.print_exc()

        raise

    finally:

        if spark is not None:
            spark.stop()


if __name__ == "__main__":
    main()

