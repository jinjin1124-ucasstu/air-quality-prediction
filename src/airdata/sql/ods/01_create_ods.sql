
-- =========================================================
-- 项目：基于 Hadoop + Spark + Hive 的空气质量预测与可视化系统
-- 模块：ODS 原始数据层
-- 数据范围：2022—2026 年
-- 数据格式：Parquet
-- =========================================================

-- 1. 创建项目数据库
CREATE DATABASE IF NOT EXISTS air_quality
COMMENT '空气质量预测与可视化系统数据仓库';

-- 2. 使用项目数据库
USE air_quality;

-- 3. 创建 ODS 空气质量明细外部表
CREATE EXTERNAL TABLE IF NOT EXISTS ods_air_quality_detail
(
    `time`         TIMESTAMP COMMENT '监测时间',
    `dt`           STRING    COMMENT '监测日期',
    `hour`         TINYINT   COMMENT '监测小时',
    `city`         STRING    COMMENT '城市名称',
    `indicator`    STRING    COMMENT '空气质量指标',
    `value`        FLOAT     COMMENT '指标监测值',
    `is_imputed`   BOOLEAN   COMMENT '是否为插补数据',
    `is_suspect`   BOOLEAN   COMMENT '是否为疑似异常数据'
)
COMMENT '空气质量原始明细数据ODS层'
STORED AS PARQUET
-- 数据位置：先把手头的 parquet 传到该 HDFS 目录，再建表（换机器只需改这一行）
--   hdfs dfs -mkdir -p /warehouse/air/ods/air_quality_detail
--   hdfs dfs -put data/processed_spark/*.parquet /warehouse/air/ods/air_quality_detail/
LOCATION 'hdfs://localhost:9000/warehouse/air/ods/air_quality_detail'
TBLPROPERTIES
(
    'parquet.compression' = 'SNAPPY'
);

