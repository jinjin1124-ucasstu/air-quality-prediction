# -*- coding: utf-8 -*-
"""
项目公共配置文件
统一管理数据路径、结果路径和分析参数。
"""

import os

# ============================================================
# 1. 项目根目录
# ============================================================

# 目录根按本文件位置自动推算，不写死任何机器路径：
#   <repo>/src/airdata/src/common/config.py
#   AIRDATA_ROOT = <repo>/src/airdata   （本项目 airdata 模块的根，含 src/ 与 sql/）
#   PROJECT_ROOT = <repo>               （整仓根，含 data/）
AIRDATA_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
PROJECT_ROOT = os.path.abspath(os.path.join(AIRDATA_ROOT, "..", ".."))

SRC_DIR = os.path.join(AIRDATA_ROOT, "src")
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
SQL_DIR = os.path.join(AIRDATA_ROOT, "sql")
LOG_DIR = os.path.join(AIRDATA_ROOT, "logs")

# ============================================================
# 2. 数据目录
# ============================================================

RAW_DATA_DIR = os.path.join(DATA_DIR, "raw")
PROCESSED_DATA_DIR = os.path.join(DATA_DIR, "processed")
SPARK_DATA_DIR = os.path.join(DATA_DIR, "processed_spark")

# ============================================================
# 3. 分析结果目录
# ============================================================

RESULT_DIR = os.path.join(SRC_DIR, "results")

RANKING_RESULT_DIR = os.path.join(RESULT_DIR, "ranking")
TREND_RESULT_DIR = os.path.join(RESULT_DIR, "trend")
CLUSTERING_RESULT_DIR = os.path.join(RESULT_DIR, "clustering")
CORRELATION_RESULT_DIR = os.path.join(RESULT_DIR, "correlation")
PREDICTION_RESULT_DIR = os.path.join(RESULT_DIR, "prediction")

# ============================================================
# 4. Hive / HDFS 数据配置
# ============================================================

HDFS_DEFAULT_FS = "hdfs://localhost:9000"

# 月度汇总表统一放在 /warehouse/air 下（与 src/airdata/sql/dws 的 DDL 一致），
# 原先 config 与 04_pollutant_statistics.py 两处指向不同路径，已统一。
DWS_CITY_MONTH_INDICATOR_PATH = (
    HDFS_DEFAULT_FS
    + "/warehouse/air/dws/city_month_indicator"
)

DWD_AIR_QUALITY_PATH = (
    HDFS_DEFAULT_FS
    + "/warehouse/air/dwd/air_quality_detail"
)

HIVE_DATABASE = "air_quality"

DWS_TABLE = "dws_city_month_indicator"
DWD_TABLE = "dwd_air_quality_detail"

# ============================================================
# 5. 分析时间范围
# ============================================================

# 完整年度分析范围
ANALYSIS_YEARS = ["2022", "2023", "2024", "2025"]

# 2026 年数据不完整，仅用于阶段性分析
PARTIAL_YEAR = "2026"

# ============================================================
# 6. Spark 参数
# ============================================================

SPARK_APP_NAME = "AirQualityAnalysis"

SPARK_SHUFFLE_PARTITIONS = "8"

SPARK_TIMEZONE = "UTC"

# ============================================================
# 7. 创建项目结果目录
# ============================================================

for directory in [
    LOG_DIR,
    RANKING_RESULT_DIR,
    TREND_RESULT_DIR,
    CLUSTERING_RESULT_DIR,
    CORRELATION_RESULT_DIR,
    PREDICTION_RESULT_DIR,
]:
    os.makedirs(directory, exist_ok=True)

