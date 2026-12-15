
# -*- coding: utf-8 -*-
"""
Spark 公共会话管理模块。

所有分析脚本统一调用 get_spark_session()，
确保 Spark 参数、时区和 HDFS 配置保持一致。
"""

from pyspark.sql import SparkSession

from common.config import (
    SPARK_APP_NAME,
    SPARK_SHUFFLE_PARTITIONS,
    SPARK_TIMEZONE,
    HDFS_DEFAULT_FS,
)


def get_spark_session(app_name=SPARK_APP_NAME):
    """
    创建或获取 SparkSession。

    参数：
        app_name: Spark 应用名称

    返回：
        SparkSession
    """

    spark = (
        SparkSession.builder
        .appName(app_name)
        .config("spark.sql.session.timeZone", SPARK_TIMEZONE)
        .config(
            "spark.sql.shuffle.partitions",
            SPARK_SHUFFLE_PARTITIONS
        )
        .config(
            "spark.hadoop.fs.defaultFS",
            HDFS_DEFAULT_FS
        )
        .getOrCreate()
    )

    spark.sparkContext.setLogLevel("WARN")

    return spark


def stop_spark_session(spark):
    """
    安全关闭 SparkSession。
    """

    if spark is not None:
        spark.stop()

