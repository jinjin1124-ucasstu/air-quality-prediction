
USE air_quality;

-- 执行引擎与 classpath 由 Hadoop/Hive 自身配置决定（原脚本写死了某台机器的绝对路径）
-- 前置条件：DWD 层需已存在 2021 年分区，否则本脚本为空操作

SET hive.exec.dynamic.partition=true;
SET hive.exec.dynamic.partition.mode=nonstrict;

-- 仅重新生成 2021 年 DWS 分区
-- 不影响 2022—2026 年已有分区

INSERT OVERWRITE TABLE dws_city_month_indicator
PARTITION (year, month)
SELECT
    city,
    indicator,
    COUNT(*) AS record_count,
    AVG(CAST(value AS DOUBLE)) AS avg_value,
    MIN(value) AS min_value,
    MAX(value) AS max_value,
    STDDEV_POP(CAST(value AS DOUBLE)) AS stddev_value,
    SUM(CASE WHEN is_imputed = TRUE THEN 1 ELSE 0 END)
        AS imputed_count,
    SUM(CASE WHEN is_suspect = TRUE THEN 1 ELSE 0 END)
        AS suspect_count,
    year,
    month
FROM dwd_air_quality_detail
WHERE year = '2021'
  AND city IS NOT NULL
  AND indicator IS NOT NULL
  AND month IS NOT NULL
GROUP BY
    city,
    indicator,
    year,
    month;


