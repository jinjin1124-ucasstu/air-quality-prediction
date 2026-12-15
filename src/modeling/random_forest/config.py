# -*- coding: utf-8 -*-
"""随机森林月度 AQI 预测：路径与公共参数（对齐 方案/）。"""

import os

# 本包目录：.../src/modeling/random_forest
_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
# .../src/modeling
MODELING_DIR = os.path.abspath(os.path.join(_PKG_DIR, os.pardir))
# 仓库根目录：.../air-quality-prediction
ROOT = os.path.abspath(os.path.join(MODELING_DIR, os.pardir, os.pardir))

PROCESSED_DIR = os.path.join(ROOT, "data", "processed")
LOCAL_DWS_DIR = os.path.join(
    ROOT, "data", "hive", "warehouse", "dws", "city_month_indicator"
)
HDFS_DWS_PATH = "hdfs://localhost:9000/warehouse/air/dws/city_month_indicator"

# 结果统一落在 src/modeling/results/random_forest/
RESULT_DIR = os.path.join(MODELING_DIR, "results", "random_forest")
INTERMEDIATE_DIR = os.path.join(RESULT_DIR, "intermediate")
MODEL_DIR = os.path.join(RESULT_DIR, "model")
FIGURE_DIR = os.path.join(RESULT_DIR, "figures")

MONTHLY_LONG_PATH = os.path.join(INTERMEDIATE_DIR, "dws_city_month_long.parquet")
FEATURE_PATH = os.path.join(INTERMEDIATE_DIR, "feature_table.parquet")
PIPELINE_PATH = os.path.join(MODEL_DIR, "rf_pipeline")
BEST_PARAMS_PATH = os.path.join(MODEL_DIR, "best_params.json")

PREDICTIONS_CSV = os.path.join(RESULT_DIR, "aqi_predictions.csv")
METRICS_CSV = os.path.join(RESULT_DIR, "model_metrics.csv")
IMPORTANCE_CSV = os.path.join(RESULT_DIR, "feature_importance.csv")
README_PATH = os.path.join(RESULT_DIR, "README.md")

# 与 K-Means / DWS 口径对齐的主指标
INDICATOR_MAP = {
    "AQI": "AQI",
    "PM2.5_24h": "PM25",
    "PM10_24h": "PM10",
    "SO2_24h": "SO2",
    "NO2_24h": "NO2",
    "CO_24h": "CO",
    "O3_8h": "O3",
}

ANALYSIS_YEARS = ["2022", "2023", "2024", "2025"]
TRAIN_YEARS = {"2022", "2023"}
VAL_YEARS = {"2024"}
TEST_YEARS = {"2025"}

# 方案建议的初始参数；验证集上再比较候选
DEFAULT_RF = {
    "numTrees": 100,
    "maxDepth": 10,
    "maxBins": 64,
    "seed": 42,
}
RF_CANDIDATES = [
    {"numTrees": 50, "maxDepth": 8, "maxBins": 64, "seed": 42},
    {"numTrees": 100, "maxDepth": 10, "maxBins": 64, "seed": 42},
    {"numTrees": 150, "maxDepth": 12, "maxBins": 64, "seed": 42},
]

NUMERIC_FEATURES = [
    "AQI_lag1",
    "AQI_lag2",
    "AQI_lag3",
    "PM25_lag1",
    "PM10_lag1",
    "SO2_lag1",
    "NO2_lag1",
    "CO_lag1",
    "O3_lag1",
    "AQI_roll3",
    "PM25_roll3",
    "PM10_roll3",
    "month",
]


def ensure_dirs():
    for d in (RESULT_DIR, INTERMEDIATE_DIR, MODEL_DIR, FIGURE_DIR):
        os.makedirs(d, exist_ok=True)


def file_uri(path: str) -> str:
    """本地绝对路径转 file:// URI，避免 Spark 默认 fs 指向 HDFS 时连不上 NameNode。

    Windows 与 Linux 的写法不同：Linux 是 file:///home/...，Windows 是 file:///E:/...；
    直接拼 "file://" + "E:\\..." 会得到 file://E:\\...，Spark 报 Wrong FS。
    """
    abs_path = os.path.abspath(path)
    if abs_path.startswith("file:"):
        return abs_path
    unified = abs_path.replace("\\", "/").lstrip("/")
    return "file:///" + unified


def create_spark(app_name: str):
    """本地跑通：默认文件系统用 file:///，不依赖 HDFS 是否启动。

    driver 内存显式给 4g：默认 1g 在"选参后重训"这一步会 OOM——
    现象是 JVM 直接退出，py4j 抛 "Answer from Java side is empty"，很难看出是内存问题。
    """
    from pyspark.sql import SparkSession

    return (
        SparkSession.builder.appName(app_name)
        .master("local[4]")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.hadoop.fs.defaultFS", "file:///")
        .config("spark.driver.memory", "4g")
        .config("spark.driver.maxResultSize", "1g")
        .getOrCreate()
    )
