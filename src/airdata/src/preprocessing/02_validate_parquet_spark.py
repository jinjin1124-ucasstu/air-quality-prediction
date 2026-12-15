
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from pathlib import Path
from pyspark.sql import SparkSession
import sys
import traceback

# 项目根按脚本位置自动推算：<repo>/src/airdata/src/preprocessing/02_*.py
PROJECT_ROOT = Path(__file__).resolve().parents[4]
DATA_DIR = PROJECT_ROOT / "data" / "processed_spark"
YEARS = range(2022, 2027)


def main():
    spark = (
        SparkSession.builder
        .appName("AirQuality_Parquet_Spark_Validation")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )

    spark.sparkContext.setLogLevel("WARN")

    total_rows = 0
    all_ok = True

    print("=" * 75)
    print("Spark 3.2.1 Parquet 兼容性验证")
    print("=" * 75)

    print("Spark 版本：", spark.version)
    print("Session 时区：", spark.conf.get("spark.sql.session.timeZone"))
    print("数据目录：", DATA_DIR)

    for year in YEARS:
        path = DATA_DIR / f"china_air_{year}.parquet"

        print("\n" + "-" * 75)
        print(f"正在验证：{path.name}")

        if not path.is_file():
            print("[失败] 文件不存在")
            all_ok = False
            continue

        try:
            df = spark.read.parquet(str(path))

            print("\n数据 Schema：")
            df.printSchema()

            # 执行完整读取，验证文件实际可读性
            row_count = df.count()
            total_rows += row_count

            print(f"\n实际读取记录数：{row_count:,}")

            if row_count <= 0:
                print("[失败] 文件没有有效记录")
                all_ok = False
            else:
                print("[通过] Spark 成功读取")

        except Exception as error:
            print(f"[失败] {error}")
            all_ok = False
            traceback.print_exc()

    print("\n" + "=" * 75)
    print("Spark 验证汇总")
    print("=" * 75)
    print(f"验证年份：2022—2026")
    print(f"总记录数：{total_rows:,}")
    print(f"总体结果：{'全部通过' if all_ok else '存在问题'}")
    print("=" * 75)

    spark.stop()

    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()

