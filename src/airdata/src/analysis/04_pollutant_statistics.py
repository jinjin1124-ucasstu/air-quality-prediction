
# -*- coding: utf-8 -*-
"""
第四项：全国主要污染物统计分析

分析范围：2022—2025年

数据来源：
Hive DWS 城市-月份-指标汇总表

分析内容：
1. 各污染物四年总体统计
2. 各污染物逐年统计
3. 加权平均值
4. 总体标准差
5. 最小值、最大值
6. 原始记录数、城市数、城市月记录数
7. 插补数量、异常标记数量及占比

统计原则：
- 不混合不同污染物指标及其不同统计口径
- 使用 record_count 进行加权统计
- 使用总体方差合并公式计算标准差
- Spark 时区固定为 UTC
- 分析结果保存到 src/results/
"""

import os

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


# ============================================================
# 1. 基础配置
# ============================================================

# 从脚本位置推算 airdata 根：<airdata>/src/analysis/04_*.py
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)

DWS_PATH = (
    "hdfs://localhost:9000"
    "/warehouse/air/dws/city_month_indicator"
)

RESULT_ROOT = os.path.join(
    PROJECT_ROOT,
    "src",
    "results",
    "pollutant_statistics"
)

PARQUET_OUTPUT = os.path.join(
    RESULT_ROOT,
    "pollutant_statistics_parquet"
)

CSV_OUTPUT = os.path.join(
    RESULT_ROOT,
    "pollutant_statistics_csv"
)

ANALYSIS_YEARS = ["2022", "2023", "2024", "2025"]

os.makedirs(RESULT_ROOT, exist_ok=True)


# ============================================================
# 2. 创建 SparkSession
# ============================================================

spark = (
    SparkSession.builder
    .appName("AirQualityPollutantStatistics")
    .config("spark.sql.session.timeZone", "UTC")
    .config("spark.sql.shuffle.partitions", "8")
    .config(
        "spark.hadoop.fs.defaultFS",
        "hdfs://localhost:9000"
    )
    .getOrCreate()
)

spark.sparkContext.setLogLevel("WARN")


# ============================================================
# 3. 读取 DWS 数据
# ============================================================

print("=" * 80)
print("全国主要污染物统计分析")
print("=" * 80)

print("\n[1/5] 读取 Hive DWS 数据")

df = (
    spark.read
    .parquet(DWS_PATH)
    .filter(F.col("year").isin(ANALYSIS_YEARS))
    .filter(F.col("city").isNotNull())
    .filter(F.col("indicator").isNotNull())
    .filter(F.col("record_count") > 0)
)

df = df.select(
    "city",
    "indicator",
    "year",
    "record_count",
    "avg_value",
    "min_value",
    "max_value",
    "stddev_value",
    "imputed_count",
    "suspect_count"
)

print("分析年份：", ANALYSIS_YEARS)


# ============================================================
# 4. 准备统计字段
# ============================================================

print("\n[2/5] 准备加权统计字段")

df = (
    df
    .withColumn(
        "n",
        F.col("record_count").cast("double")
    )
    .withColumn(
        "mean_value",
        F.col("avg_value").cast("double")
    )
    .withColumn(
        "std_value",
        F.coalesce(
            F.col("stddev_value").cast("double"),
            F.lit(0.0)
        )
    )
    # 合并方差所需的二阶矩
    .withColumn(
        "second_moment",
        F.col("n") * (
            F.pow(F.col("std_value"), 2)
            + F.pow(F.col("mean_value"), 2)
        )
    )
)


# ============================================================
# 5. 定义统计函数
# ============================================================

def calculate_statistics(source, group_columns, scope_name):
    """
    按污染物指标计算统计结果。

    四年总体：
        group_columns = []

    逐年统计：
        group_columns = ["year"]

    所有统计都必须包含 indicator 分组。

    加权平均值：
        SUM(avg_value * record_count) / SUM(record_count)

    合并总体方差：
        SUM(n * (stddev² + avg²)) / SUM(n) - 总体均值²
    """

    # 关键修正：
    # 无论总体统计还是逐年统计，都必须按 indicator 分组
    grouping_columns = ["indicator"] + group_columns

    grouped = source.groupBy(*grouping_columns).agg(

        F.sum("n").alias("total_records"),

        F.count("*").alias("city_month_count"),

        F.countDistinct("city").alias("city_count"),

        F.sum(
            F.col("mean_value") * F.col("n")
        ).alias("weighted_sum"),

        F.sum("second_moment").alias(
            "second_moment_sum"
        ),

        F.min("min_value").alias("min_value"),

        F.max("max_value").alias("max_value"),

        F.sum("imputed_count").alias(
            "imputed_count"
        ),

        F.sum("suspect_count").alias(
            "suspect_count"
        )
    )

    # 加权平均值
    grouped = grouped.withColumn(
        "weighted_avg",
        F.col("weighted_sum") / F.col("total_records")
    )

    # 合并总体方差
    grouped = grouped.withColumn(
        "variance_value",
        F.greatest(
            F.col("second_moment_sum")
            / F.col("total_records")
            - F.pow(F.col("weighted_avg"), 2),
            F.lit(0.0)
        )
    )

    grouped = grouped.withColumn(
        "stddev_value",
        F.sqrt(F.col("variance_value"))
    )

    # 插补率
    grouped = grouped.withColumn(
        "imputed_rate",
        F.when(
            F.col("total_records") > 0,
            F.col("imputed_count")
            / F.col("total_records") * 100
        ).otherwise(0.0)
    )

    # 异常标记率
    grouped = grouped.withColumn(
        "suspect_rate",
        F.when(
            F.col("total_records") > 0,
            F.col("suspect_count")
            / F.col("total_records") * 100
        ).otherwise(0.0)
    )

    # 统计范围
    grouped = grouped.withColumn(
        "scope",
        F.lit(scope_name)
    )

    # 四年总体添加统一年份标签
    if "year" not in group_columns:
        grouped = grouped.withColumn(
            "year",
            F.lit("2022-2025")
        )

    # 统一输出字段
    result = grouped.select(
        "scope",
        "year",
        "indicator",
        "city_count",
        "city_month_count",
        "total_records",

        F.round(
            "weighted_avg", 4
        ).alias("weighted_avg"),

        F.round(
            "min_value", 4
        ).alias("min_value"),

        F.round(
            "max_value", 4
        ).alias("max_value"),

        F.round(
            "stddev_value", 4
        ).alias("stddev_value"),

        "imputed_count",
        "suspect_count",

        F.round(
            "imputed_rate", 4
        ).alias("imputed_rate_percent"),

        F.round(
            "suspect_rate", 4
        ).alias("suspect_rate_percent")
    )

    return result


# ============================================================
# 6. 计算四年总体及逐年统计
# ============================================================

print("\n[3/5] 计算四年总体统计")

overall_stats = calculate_statistics(
    df,
    [],
    "四年总体"
)

print("\n[4/5] 计算逐年统计")

annual_stats = calculate_statistics(
    df,
    ["year"],
    "年度统计"
)

# 合并两类统计结果
result = (
    overall_stats
    .unionByName(annual_stats)
    .orderBy(
        "indicator",
        "scope",
        "year"
    )
)

# 展示统计结果
print("\n========== 全国主要污染物统计结果 ==========")

result.show(100, truncate=False)


# ============================================================
# 7. 保存分析结果
# ============================================================

print("\n[5/5] 保存分析结果")

# 保存 Parquet
result.write \
    .mode("overwrite") \
    .parquet("file://" + PARQUET_OUTPUT)

# 保存 CSV
result.coalesce(1) \
    .write \
    .mode("overwrite") \
    .option("header", True) \
    .option("encoding", "UTF-8") \
    .csv("file://" + CSV_OUTPUT)

print("\n分析结果保存完成：")

print("Parquet：", PARQUET_OUTPUT)

print("CSV：", CSV_OUTPUT)

print("\n全国主要污染物统计分析完成！")

spark.stop()

