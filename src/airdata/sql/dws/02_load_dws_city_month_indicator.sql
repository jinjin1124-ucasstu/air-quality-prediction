USE air_quality;

-- 执行引擎与 classpath 由 Hadoop/Hive 自身配置决定，不再写死机器路径
-- 如需强制走 YARN，可临时取消下一行注释：SET mapreduce.framework.name=yarn;

-- 开启动态分区
SET hive.exec.dynamic.partition=true;
SET hive.exec.dynamic.partition.mode=nonstrict;

-- DWD 明细数据汇总至 DWS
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

    SUM(
        CASE WHEN is_imputed = TRUE THEN 1 ELSE 0 END
    ) AS imputed_count,

    SUM(
        CASE WHEN is_suspect = TRUE THEN 1 ELSE 0 END
    ) AS suspect_count,

    year,
    month

FROM dwd_air_quality_detail

WHERE city IS NOT NULL
  AND indicator IS NOT NULL
  AND year IS NOT NULL
  AND month IS NOT NULL

GROUP BY
    city,
    indicator,
    year,
    month;
