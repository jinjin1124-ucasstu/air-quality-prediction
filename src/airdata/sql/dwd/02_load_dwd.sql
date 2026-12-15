
USE air_quality;

-- 执行引擎与 classpath 由 Hadoop/Hive 自身配置决定，不再写死机器路径
-- 如需强制走 YARN，可临时取消下一行注释：SET mapreduce.framework.name=yarn;

-- 开启动态分区
SET hive.exec.dynamic.partition=true;
SET hive.exec.dynamic.partition.mode=nonstrict;

-- ODS 数据装载至 DWD
INSERT OVERWRITE TABLE dwd_air_quality_detail
PARTITION (year, month)
SELECT
    `time`,
    `dt`,
    `hour`,
    `city`,
    `indicator`,
    `value`,
    `is_imputed`,
    `is_suspect`,
    SUBSTR(`dt`, 1, 4) AS year,
    SUBSTR(`dt`, 6, 2) AS month
FROM ods_air_quality_detail
WHERE `dt` IS NOT NULL
  AND LENGTH(`dt`) = 10
  AND `dt` RLIKE '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
  AND `city` IS NOT NULL
  AND `indicator` IS NOT NULL;

