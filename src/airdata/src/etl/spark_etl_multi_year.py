# -*- coding: utf-8 -*-
"""
段 6 前置：用 Spark 把 processed_spark（2022—2025 全年）落成 Hive 的 DWD / DWS 两层。

为什么用 Spark 而不是 Hive MR 来做这一步：
    ① 4 年明细共约 1.7 亿行，Hive MR 动态分区写 DWD 会产生上千个分区，
       单机内存下容易 OOM（这正是仓库里 02_dwd_ddl.sql 注释里踩过的坑）；
    ② DWD 只是"按年/月重排 + 列存"，DWS 是纯聚合，Spark 的 DataFrame 引擎
       在两三分钟内就能算完，且结果直接写成 Hive 表的目录结构；
    ③ 元数据仍由 Hive 管：先跑 Hive DDL 建表，Spark 只按 LOCATION 写数据，
       最后 MSCK REPAIR PARTITIONS 让 Hive 识别分区。

产出：
    hdfs://localhost:9000/warehouse/air/dwd/air_quality_detail/year=YYYY/month=MM/
    hdfs://localhost:9000/warehouse/air/dws/city_month_indicator/year=YYYY/month=MM/

用法（在 WSL 里）：
    python3 repro/spark_etl_multi_year.py --years 2022-2025
"""
import argparse
import sys
import time

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

import os
_HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
SPARK_DATA = PROJ + "/data/processed_spark"
FS = "hdfs://localhost:9000"
DWD_PATH = FS + "/warehouse/air/dwd/air_quality_detail"
DWS_PATH = FS + "/warehouse/air/dws/city_month_indicator"


def parse_years(text):
    if "-" in text:
        a, b = text.split("-")
        return [str(y) for y in range(int(a), int(b) + 1)]
    return [y.strip() for y in text.split(",") if y.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="2022-2025")
    ap.add_argument("--skip-dwd", action="store_true")
    args = ap.parse_args()
    years = parse_years(args.years)

    spark = (
        SparkSession.builder
        .appName("AirQualityETL")
        .master("local[4]")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "32")
        .config("spark.hadoop.fs.defaultFS", FS)
        .config("spark.driver.memory", "6g")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    print("Spark:", spark.version, "| years:", years)

    # ---------- 1. 读 processed_spark ----------
    paths = [f"file://{SPARK_DATA}/china_air_{y}.parquet" for y in years]
    df = spark.read.parquet(*paths)
    df = (
        df.withColumn("year", F.substring("dt", 1, 4))
          .withColumn("month", F.substring("dt", 6, 2))
    )
    total = df.count()
    print(f"[1] 读取明细：{total:,} 行，years={years}")

    # ---------- 2. 写 DWD（按 year/month 分区） ----------
    if not args.skip_dwd:
        t0 = time.time()
        (
            df.select("time", "dt", "hour", "city", "indicator",
                      "value", "is_imputed", "is_suspect", "year", "month")
              .repartition("year", "month")
              .write.mode("overwrite")
              .partitionBy("year", "month")
              .option("compression", "snappy")
              .parquet(DWD_PATH)
        )
        print(f"[2] DWD 写入完成：{DWD_PATH}  用时 {time.time()-t0:.1f}s")

    # ---------- 3. 聚合出 DWS（城市×月×指标） ----------
    t0 = time.time()
    dws = (
        df.groupBy("city", "indicator", "year", "month")
          .agg(
              F.count(F.lit(1)).alias("record_count"),
              F.avg(F.col("value").cast("double")).alias("avg_value"),
              F.min("value").alias("min_value"),
              F.max("value").alias("max_value"),
              F.stddev_pop(F.col("value").cast("double")).alias("stddev_value"),
              F.sum(F.when(F.col("is_imputed") == True, 1).otherwise(0)).alias("imputed_count"),
              F.sum(F.when(F.col("is_suspect") == True, 1).otherwise(0)).alias("suspect_count"),
          )
    )
    n = dws.count()
    (
        dws.repartition("year", "month")
           .write.mode("overwrite")
           .partitionBy("year", "month")
           .option("compression", "snappy")
           .parquet(DWS_PATH)
    )
    print(f"[3] DWS 写入完成：{DWS_PATH}  {n:,} 行  用时 {time.time()-t0:.1f}s")

    # ---------- 4. 抽样核对 ----------
    print("[4] DWS 抽样（北京 AQI，前 12 行）")
    (
        dws.filter((F.col("city") == "北京") & (F.col("indicator") == "AQI"))
            .orderBy("year", "month")
            .select("year", "month", "record_count", F.round("avg_value", 2).alias("avg_aqi"))
            .show(12, truncate=False)
    )

    spark.stop()
    print("ETL_DONE")


if __name__ == "__main__":
    main()
