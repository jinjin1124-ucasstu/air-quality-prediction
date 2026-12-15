
# -*- coding: utf-8 -*-
"""
02 全国 AQI 月度变化趋势分析

分析范围：2022—2025 年
数据来源：HDFS DWS 月度汇总表
结果保存：本地 src/results/trend/

全国月度加权平均 AQI =
SUM(城市月均 AQI * 城市月记录数) / SUM(城市月记录数)
"""

import os
import sys

from pyspark.sql import functions as F


# ============================================================
# 1. 加载公共配置
# ============================================================

# 从脚本位置推算 airdata 的 src 根：<airdata>/src/analysis/02_*.py
SRC_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from common.config import (
    DWS_CITY_MONTH_INDICATOR_PATH,
    TREND_RESULT_DIR,
    ANALYSIS_YEARS,
)

from common.spark_session import (
    get_spark_session,
    stop_spark_session,
)


# ============================================================
# 2. 主程序
# ============================================================

def main():

    spark = None

    try:
        print("=" * 70)
        print("全国 AQI 月度变化趋势分析")
        print("分析范围：2022—2025 年")
        print("=" * 70)

        # ----------------------------------------------------
        # 2.1 创建 Spark 会话
        # ----------------------------------------------------

        spark = get_spark_session(
            app_name="AQIMonthlyTrendAnalysis"
        )

        print("\n[1/5] Spark 会话创建成功")
        print("Spark 版本：", spark.version)
        print(
            "Spark SQL 时区：",
            spark.conf.get("spark.sql.session.timeZone")
        )

        # ----------------------------------------------------
        # 2.2 读取 DWS 数据
        # ----------------------------------------------------

        print("\n[2/5] 读取 HDFS DWS 数据")

        dws_df = spark.read.parquet(
            DWS_CITY_MONTH_INDICATOR_PATH
        )

        # ----------------------------------------------------
        # 2.3 筛选 AQI 月度数据
        # ----------------------------------------------------

        print("\n[3/5] 筛选 AQI 数据")

        aqi_df = (
            dws_df
            .filter(
                (F.col("indicator") == "AQI")
                & F.col("year").isin(ANALYSIS_YEARS)
                & F.col("city").isNotNull()
                & F.col("month").isNotNull()
                & F.col("avg_value").isNotNull()
                & F.col("record_count").isNotNull()
                & (F.col("record_count") > 0)
            )
            .select(
                "city",
                "year",
                "month",
                F.col("avg_value").cast("double"),
                F.col("record_count").cast("long"),
            )
        )

        # ----------------------------------------------------
        # 2.4 按年月计算全国月度 AQI
        # ----------------------------------------------------

        print("\n[4/5] 计算全国月度 AQI")

        monthly_df = (
            aqi_df
            .groupBy("year", "month")
            .agg(
                (
                    F.sum(
                        F.col("avg_value")
                        * F.col("record_count")
                    )
                    / F.sum("record_count")
                ).alias("avg_aqi_raw"),

                F.min("avg_value").alias(
                    "min_city_month_aqi"
                ),

                F.max("avg_value").alias(
                    "max_city_month_aqi"
                ),

                F.sum("record_count").alias(
                    "total_records"
                ),

                F.countDistinct("city").alias(
                    "city_count"
                ),
            )
            .withColumn(
                "month",
                F.lpad(F.col("month"), 2, "0")
            )
            .withColumn(
                "year_month",
                F.concat(
                    F.col("year"),
                    F.lit("-"),
                    F.col("month")
                )
            )
            .select(
                "year",
                "month",
                "year_month",
                F.round("avg_aqi_raw", 3).alias(
                    "avg_aqi"
                ),
                F.round("min_city_month_aqi", 3).alias(
                    "min_city_month_aqi"
                ),
                F.round("max_city_month_aqi", 3).alias(
                    "max_city_month_aqi"
                ),
                "total_records",
                "city_count",
            )
            .orderBy("year", "month")
        )

        monthly_count = monthly_df.count()

        print("生成的月份数量：", monthly_count)

        # ----------------------------------------------------
        # 2.5 保存本地结果
        # ----------------------------------------------------

        print("\n[5/5] 保存月度趋势分析结果")

        os.makedirs(TREND_RESULT_DIR, exist_ok=True)

        parquet_path = os.path.join(
            TREND_RESULT_DIR,
            "aqi_monthly_trend_parquet"
        )

        csv_path = os.path.join(
            TREND_RESULT_DIR,
            "aqi_monthly_trend_csv"
        )

        (
            monthly_df
            .write
            .mode("overwrite")
            .parquet("file://" + parquet_path)
        )

        (
            monthly_df
            .coalesce(1)
            .write
            .mode("overwrite")
            .option("header", True)
            .option("encoding", "UTF-8")
            .csv("file://" + csv_path)
        )

        # ----------------------------------------------------
        # 2.6 展示结果
        # ----------------------------------------------------

        print("\n" + "=" * 70)
        print("2022—2025 年全国 AQI 月度变化结果")
        print("=" * 70)

        monthly_df.show(60, truncate=False)

        print("\n各年度平均 AQI：")

        (
            monthly_df
            .groupBy("year")
            .agg(
                F.round(
                    F.avg("avg_aqi"), 3
                ).alias("annual_average_of_monthly_aqi"),

                F.min("avg_aqi").alias(
                    "lowest_monthly_aqi"
                ),

                F.max("avg_aqi").alias(
                    "highest_monthly_aqi"
                ),
            )
            .orderBy("year")
            .show(truncate=False)
        )

        print("\n结果保存位置：")
        print("Parquet：", parquet_path)
        print("CSV：", csv_path)

        print("\n全国 AQI 月度变化趋势分析完成！")

    except Exception as e:
        print("\n分析任务执行失败：")
        print(repr(e))
        raise

    finally:
        if spark is not None:
            stop_spark_session(spark)


if __name__ == "__main__":
    main()

