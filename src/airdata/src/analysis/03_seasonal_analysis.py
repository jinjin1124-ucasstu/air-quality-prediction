
# -*- coding: utf-8 -*-

"""
03 全国 AQI 跨年季节变化分析

分析年度：2022—2025

季节划分：
春季：3—5 月
夏季：6—8 月
秋季：9—11 月
冬季：上一年 12 月 + 当年 1—2 月

示例：
2022 年冬季 = 2021 年 12 月 + 2022 年 1—2 月

数据来源：
HDFS DWS 城市-月份-指标汇总表

结果保存：
src/results/trend/
"""

import os
import sys

from pyspark.sql import functions as F


# ============================================================
# 1. 加载项目公共配置
# ============================================================

# 从脚本位置推算 airdata 的 src 根：<airdata>/src/analysis/03_*.py
SRC_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from common.config import (
    DWS_CITY_MONTH_INDICATOR_PATH,
    RESULT_DIR,
)

from common.spark_session import (
    get_spark_session,
    stop_spark_session,
)


# ============================================================
# 2. 分析参数
# ============================================================

ANALYSIS_YEARS = [2022, 2023, 2024, 2025]

SEASON_MAPPING = {
    1: "春季",
    2: "夏季",
    3: "秋季",
    4: "冬季",
}


# ============================================================
# 3. 主程序
# ============================================================

def main():

    spark = None

    try:
        print("=" * 75)
        print("全国 AQI 跨年季节变化分析")
        print("分析年度：2022—2025")
        print("=" * 75)

        # ----------------------------------------------------
        # 3.1 创建 Spark 会话
        # ----------------------------------------------------

        spark = get_spark_session(
            app_name="AirQualityCrossYearSeasonalAnalysis"
        )

        print("\n[1/6] Spark 会话创建成功")
        print("Spark 版本：", spark.version)
        print(
            "Spark SQL 时区：",
            spark.conf.get("spark.sql.session.timeZone")
        )

        # ----------------------------------------------------
        # 3.2 读取 DWS 数据
        # ----------------------------------------------------

        print("\n[2/6] 读取 HDFS DWS 数据")

        dws_df = spark.read.parquet(
            DWS_CITY_MONTH_INDICATOR_PATH
        )

        required_columns = {
            "city",
            "indicator",
            "record_count",
            "avg_value",
            "min_value",
            "max_value",
            "year",
            "month",
        }

        missing_columns = (
            required_columns - set(dws_df.columns)
        )

        if missing_columns:
            raise ValueError(
                "DWS 数据缺少字段："
                + str(sorted(missing_columns))
            )

        # ----------------------------------------------------
        # 3.3 筛选 AQI 和 2021—2025 年数据
        # ----------------------------------------------------

        print("\n[3/6] 筛选 AQI 指标及所需年份")

        detail_df = (
            dws_df
            .filter(
                (F.col("indicator") == "AQI")
                & F.col("year").isin(
                    "2021", "2022", "2023", "2024", "2025"
                )
                & F.col("city").isNotNull()
                & F.col("record_count").isNotNull()
                & (F.col("record_count") > 0)
                & F.col("avg_value").isNotNull()
            )
            .select(
                "city",
                "indicator",
                F.col("year").cast("int").alias("data_year"),
                F.col("month").cast("int").alias("month_num"),
                F.col("record_count").cast("long"),
                F.col("avg_value").cast("double"),
                F.col("min_value").cast("double"),
                F.col("max_value").cast("double"),
            )
        )

        # ----------------------------------------------------
        # 3.4 按跨年规则划分季节
        # ----------------------------------------------------

        print("\n[4/6] 按跨年规则划分四季")

        # 12 月归入下一年的冬季
        # 1、2 月归入当前年的冬季
        detail_df = (
            detail_df
            .withColumn(
                "season_year",
                F.when(
                    F.col("month_num") == 12,
                    F.col("data_year") + 1
                ).otherwise(F.col("data_year"))
            )
            .withColumn(
                "season_code",
                F.when(
                    F.col("month_num").isin(3, 4, 5), 1
                )
                .when(
                    F.col("month_num").isin(6, 7, 8), 2
                )
                .when(
                    F.col("month_num").isin(9, 10, 11), 3
                )
                .when(
                    F.col("month_num").isin(12, 1, 2), 4
                )
            )
            .withColumn(
                "season",
                F.when(
                    F.col("season_code") == 1, "春季"
                )
                .when(
                    F.col("season_code") == 2, "夏季"
                )
                .when(
                    F.col("season_code") == 3, "秋季"
                )
                .when(
                    F.col("season_code") == 4, "冬季"
                )
            )
            .withColumn(
                "year_month",
                F.concat(
                    F.col("data_year").cast("string"),
                    F.lit("-"),
                    F.lpad(
                        F.col("month_num").cast("string"),
                        2,
                        "0"
                    )
                )
            )
            .filter(
                F.col("season_year").isin(ANALYSIS_YEARS)
            )
        )

        # ----------------------------------------------------
        # 3.5 计算各年度各季节 AQI
        # ----------------------------------------------------

        print("\n[5/6] 计算年度季节 AQI")

        seasonal_df = (
            detail_df
            .groupBy(
                "season_year",
                "season_code",
                "season"
            )
            .agg(
                (
                    F.sum(
                        F.col("avg_value")
                        * F.col("record_count")
                    )
                    / F.sum("record_count")
                ).alias("avg_aqi_raw"),

                F.min("min_value").alias(
                    "min_city_month_aqi"
                ),

                F.max("max_value").alias(
                    "max_city_month_aqi"
                ),

                F.sum("record_count").alias(
                    "total_records"
                ),

                F.countDistinct("city").alias(
                    "city_count"
                ),

                F.countDistinct("year_month").alias(
                    "months_count"
                ),
            )
            .select(
                F.col("season_year").alias("year"),
                "season_code",
                "season",
                F.round("avg_aqi_raw", 3).alias("avg_aqi"),
                F.round(
                    "min_city_month_aqi", 3
                ).alias("min_city_month_aqi"),
                F.round(
                    "max_city_month_aqi", 3
                ).alias("max_city_month_aqi"),
                "total_records",
                "city_count",
                "months_count",
            )
            .orderBy("year", "season_code")
        )

        print("\n各年度四季 AQI 统计结果：")

        seasonal_df.show(
            100,
            truncate=False
        )

        # ----------------------------------------------------
        # 3.6 计算四年各季节平均 AQI
        # ----------------------------------------------------

        four_year_df = (
            seasonal_df
            .groupBy(
                "season_code",
                "season"
            )
            .agg(
                F.round(
                    F.avg("avg_aqi"), 3
                ).alias("four_year_season_average"),

                F.round(
                    F.min("avg_aqi"), 3
                ).alias("lowest_year_aqi"),

                F.round(
                    F.max("avg_aqi"), 3
                ).alias("highest_year_aqi"),
            )
            .orderBy("season_code")
        )

        print("\n四年各季节 AQI 对比：")

        four_year_df.show(
            20,
            truncate=False
        )

        # ----------------------------------------------------
        # 3.7 保存结果
        # ----------------------------------------------------

        print("\n[6/6] 保存分析结果")

        output_dir = os.path.join(
            RESULT_DIR,
            "trend"
        )

        os.makedirs(output_dir, exist_ok=True)

        parquet_path = os.path.join(
            output_dir,
            "aqi_seasonal_analysis_parquet"
        )

        csv_path = os.path.join(
            output_dir,
            "aqi_seasonal_analysis_csv"
        )

        four_year_parquet_path = os.path.join(
            output_dir,
            "aqi_seasonal_four_year_parquet"
        )

        four_year_csv_path = os.path.join(
            output_dir,
            "aqi_seasonal_four_year_csv"
        )

        (
            seasonal_df
            .write
            .mode("overwrite")
            .parquet("file://" + parquet_path)
        )

        (
            seasonal_df
            .coalesce(1)
            .write
            .mode("overwrite")
            .option("header", True)
            .option("encoding", "UTF-8")
            .csv("file://" + csv_path)
        )

        (
            four_year_df
            .coalesce(1)
            .write
            .mode("overwrite")
            .parquet("file://" + four_year_parquet_path)
        )

        (
            four_year_df
            .coalesce(1)
            .write
            .mode("overwrite")
            .option("header", True)
            .option("encoding", "UTF-8")
            .csv("file://" + four_year_csv_path)
        )

        print("\n结果保存位置：")
        print("年度季节 Parquet：", parquet_path)
        print("年度季节 CSV：", csv_path)
        print("四年对比 Parquet：", four_year_parquet_path)
        print("四年对比 CSV：", four_year_csv_path)

        print("\n" + "=" * 75)
        print("全国 AQI 跨年季节变化分析完成！")
        print("=" * 75)

    except Exception as e:
        print("\n分析任务执行失败：")
        print(repr(e))
        raise

    finally:
        if spark is not None:
            stop_spark_session(spark)


if __name__ == "__main__":
    main()

