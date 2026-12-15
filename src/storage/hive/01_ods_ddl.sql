-- =====================================================================
-- 环节二：Hive 数仓 —— ODS 层（原始层）
-- ---------------------------------------------------------------------
-- 设计要点：
--   1. EXTERNAL 外部表：删表不删数据，数据仍由 HDFS 目录管理；
--   2. TEXTFILE + 逗号分隔：与导出的原始 CSV 一一对应，加载零转换；
--   3. 按 dt 分区：查询可做分区裁剪，只扫描需要的日期目录；
--   4. skip.header.line.count=1：每个 CSV 首行为表头，加载时自动跳过。
--
-- 两种运行环境（见同目录 README.md）：
--   A. Docker 单机（本项目实际）：LOCATION 指向容器内挂载目录 /data/hive/warehouse
--   B. HDFS 集群：改成 'hdfs://master:9000/warehouse/air_quality/ods'，
--      并先把 data/hive/ods/* 用 hdfs dfs -put 上传，其余 SQL 不变。
-- =====================================================================

CREATE DATABASE IF NOT EXISTS air_quality
  COMMENT '空气质量数仓：ODS/DWD/DWS 三层';

USE air_quality;

DROP TABLE IF EXISTS ods_air_quality;

CREATE EXTERNAL TABLE ods_air_quality (
  date_str  STRING  COMMENT '日期 YYYY-MM-DD',
  hour      TINYINT COMMENT '小时 0-23',
  city      STRING  COMMENT '城市名称',
  indicator STRING  COMMENT '指标名：AQI/PM2.5/PM10/SO2/NO2/O3/CO 及 _24h 变体',
  value      DOUBLE  COMMENT '指标值（CO 为 mg/m³，其余 μg/m³）；空字段读成 NULL',
  is_imputed TINYINT COMMENT '1=插值补出，0=真实观测',
  is_suspect TINYINT COMMENT '1=超物理上限或负值，原值保留待核查'
)
COMMENT 'ODS 原始层：逐小时空气质量明细，按日分区，不做任何加工'
PARTITIONED BY (dt STRING COMMENT '日期分区，格式 YYYY-MM-DD')
ROW FORMAT DELIMITED
  FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/data/hive/warehouse/ods/air_quality'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- 查看已加载分区
SHOW PARTITIONS ods_air_quality;
