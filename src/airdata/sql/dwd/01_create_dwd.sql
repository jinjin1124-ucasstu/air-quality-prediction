
-- =====================================================
-- 项目：基于 Hadoop + Spark + Hive 的空气质量预测系统
-- 阶段：DWD 明细数据层
-- 文件：01_create_dwd.sql
-- =====================================================

CREATE DATABASE IF NOT EXISTS air_quality;

USE air_quality;

-- 创建 DWD 空气质量明细表
CREATE EXTERNAL TABLE IF NOT EXISTS dwd_air_quality_detail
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
COMMENT '空气质量规范化明细数据DWD层'
PARTITIONED BY
(
    `year`  STRING COMMENT '数据年份',
    `month` STRING COMMENT '数据月份'
)
STORED AS PARQUET
LOCATION '/warehouse/air/dwd/air_quality_detail'
TBLPROPERTIES
(
    'parquet.compression' = 'SNAPPY'
);

