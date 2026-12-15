
USE air_quality;

-- 执行引擎与 classpath 由 Hadoop/Hive 自身配置决定（原脚本写死了某台机器的绝对路径）
-- 前置条件：ODS 层需已存在 2021 年数据，否则本脚本为空操作

SET hive.exec.dynamic.partition=true;
SET hive.exec.dynamic.partition.mode=nonstrict;

INSERT INTO TABLE dwd_air_quality_detail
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
  AND `dt` RLIKE '^2021-[0-9]{2}-[0-9]{2}$'
  AND `city` IS NOT NULL
  AND `indicator` IS NOT NULL;


