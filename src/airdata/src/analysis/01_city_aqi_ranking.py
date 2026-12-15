
# -*- coding: utf-8 -*-
"""
01 全国城市 AQI 年度排名

数据输入：HDFS DWS Parquet
结果输出：Ubuntu 本地 src/results/ranking/

年度加权平均 AQI =
SUM(月均 AQI * 月记录数) / SUM(月记录数)
"""

import os
import sys

from pyspark.sql import functions as F
from pyspark.sql.window import Window


# ============================================================
# 1. 加载公共配置
# ============================================================

# 从脚本位置推算 airdata 的 src 根：<airdata>/src/analysis/01_*.py
SRC_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from common.config import (
    DWS_CITY_MONTH_INDICATOR_PATH,
    RANKING_RESULT_DIR,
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
        print("全国城市 AQI 年度排名分析")
        print("分析年份：2022—2025")
        print("=" * 70)

        # ----------------------------------------------------
        # 2.1 创建 Spark 会话
        # ----------------------------------------------------

        spark = get_spark_session(
            app_name="CityAQIAnnualRanking"
        )

        print("\n[1/6] Spark 会话创建成功")
        print("Spark 版本：", spark.version)
        print(
            "Spark SQL 时区：",
            spark.conf.get("spark.sql.session.timeZone")
        )

        # ----------------------------------------------------
        # 2.2 从 HDFS 读取 DWS 数据
        # ----------------------------------------------------

        print("\n[2/6] 正在读取 HDFS DWS 数据")

        dws_df = spark.read.parquet(
            DWS_CITY_MONTH_INDICATOR_PATH
        )

        required_columns = {
            "city",
            "indicator",
            "record_count",
            "avg_value",
            "year",
            "month",
        }

        missing_columns = (
            required_columns - set(dws_df.columns)
        )

        if missing_columns:
            raise ValueError(
                "DWS 数据缺少必要字段："
                + str(sorted(missing_columns))
            )

        print("DWS 数据结构：")
        dws_df.printSchema()

        # ----------------------------------------------------
        # 2.3 筛选 AQI 数据
        # ----------------------------------------------------

        print("\n[3/6] 筛选 AQI 月度数据")

        aqi_df = (
            dws_df
            .filter(
                (F.col("indicator") == "AQI")
                & F.col("year").isin(ANALYSIS_YEARS)
                & F.col("city").isNotNull()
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

        aqi_count = aqi_df.count()

        print("AQI 月度汇总记录数：", aqi_count)

        if aqi_count == 0:
            raise ValueError("没有读取到符合条件的 AQI 数据")

        # ----------------------------------------------------
        # 2.4 计算城市年度加权平均 AQI
        # ----------------------------------------------------

        print("\n[4/6] 计算年度加权平均 AQI")

        annual_df = (
            aqi_df
            .groupBy("city", "year")
            .agg(
                (
                    F.sum(
                        F.col("avg_value")
                        * F.col("record_count")
                    )
                    / F.sum("record_count")
                ).alias("avg_aqi_raw"),

                F.sum("record_count").alias(
                    "total_records"
                ),

                F.countDistinct("month").alias(
                    "months_count"
                ),
            )
            .filter(F.col("avg_aqi_raw").isNotNull())
        )

        # ----------------------------------------------------
        # 2.5 计算年度排名
        # ----------------------------------------------------

        print("\n[5/6] 计算城市年度排名")

        ranking_window = (
            Window
            .partitionBy("year")
            .orderBy(F.col("avg_aqi_raw").asc())
        )

        ranking_df = (
            annual_df
            .withColumn(
                "rank",
                F.dense_rank().over(ranking_window)
            )
            .select(
                "year",
                "rank",
                "city",
                F.round("avg_aqi_raw", 3).alias("avg_aqi"),
                "total_records",
                "months_count",
            )
            .orderBy(
                F.col("year").asc(),
                F.col("rank").asc(),
                F.col("city").asc(),
            )
        )

        # ----------------------------------------------------
        # 2.6 保存到本地磁盘
        # ----------------------------------------------------

        print("\n[6/6] 保存分析结果到本地")

        os.makedirs(RANKING_RESULT_DIR, exist_ok=True)

        parquet_path = os.path.join(
            RANKING_RESULT_DIR,
            "city_aqi_annual_ranking_parquet"
        )

        csv_path = os.path.join(
            RANKING_RESULT_DIR,
            "city_aqi_annual_ranking_csv"
        )

        # 明确使用 file:///，防止写入 HDFS
        parquet_file_uri = "file://" + parquet_path
        csv_file_uri = "file://" + csv_path

        (
            ranking_df
            .write
            .mode("overwrite")
            .parquet(parquet_file_uri)
        )

        (
            ranking_df
            .coalesce(1)
            .write
            .mode("overwrite")
            .option("header", True)
            .option("encoding", "UTF-8")
            .csv(csv_file_uri)
        )

        # ----------------------------------------------------
        # 2.7 展示排名结果
        # ----------------------------------------------------

        print("\n各年度 AQI 最低的前 20 个城市：")

        for year in ANALYSIS_YEARS:

            print("\n年份：", year)

            (
                ranking_df
                .filter(F.col("year") == year)
                .orderBy("rank", "city")
                .show(20, truncate=False)
            )

        print("\n各年度参与排名的城市数量：")

        (
            ranking_df
            .groupBy("year")
            .agg(
                F.countDistinct("city").alias("city_count")
            )
            .orderBy("year")
            .show()
        )

        # ----------------------------------------------------
        # 2.8 输出保存路径
        # ----------------------------------------------------

        print("\n" + "=" * 70)
        print("分析结果已保存到 Ubuntu 本地磁盘")
        print("=" * 70)

        print("Parquet：", parquet_path)
        print("CSV：", csv_path)

        print("\n全国城市 AQI 年度排名分析完成！")

    except Exception as e:
        print("\n分析任务执行失败：")
        print(repr(e))
        raise

    finally:
        if spark is not None:
            stop_spark_session(spark)


if __name__ == "__main__":
    main()

