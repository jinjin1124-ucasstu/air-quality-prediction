-- =====================================================================
-- 环节二：Hive 数仓 —— DWS 层（汇总层）
-- ---------------------------------------------------------------------
-- 两张预聚合表，直接服务上层报表与可视化大屏：
--   1. dws_city_month_indicator  城市 × 月 × 指标 的均值/极值/样本量
--   2. dws_city_day_aqi          城市 × 日 的 AQI、六级等级、六项浓度、首要污染物
-- 预聚合的意义：大屏每次刷新不必回扫千万行明细，查询从"秒级"降到"毫秒级"。
-- =====================================================================

USE air_quality;

SET hive.exec.dynamic.partition = true;
SET hive.exec.dynamic.partition.mode = nonstrict;

-- ---------------------------------------------------------------------
-- 表 1：城市 × 月 × 指标 汇总
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS dws_city_month_indicator;

CREATE TABLE IF NOT EXISTS dws_city_month_indicator (
  city       STRING  COMMENT '城市',
  stat_month STRING  COMMENT '月份 YYYY-MM',
  indicator  STRING  COMMENT '指标名',
  avg_value  DOUBLE  COMMENT '月均值',
  max_value  DOUBLE  COMMENT '月最大值',
  min_value  DOUBLE  COMMENT '月最小值',
  sample_cnt BIGINT  COMMENT '样本数'
)
COMMENT 'DWS：城市月度指标汇总（分区按年）'
PARTITIONED BY (stat_year STRING COMMENT '年份 YYYY')
STORED AS ORC
LOCATION '/data/hive/warehouse/dws/city_month_indicator'
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

INSERT OVERWRITE TABLE dws_city_month_indicator PARTITION (stat_year)
SELECT
  city,
  substr(dt, 1, 7) AS stat_month,
  indicator,
  round(avg(value), 2) AS avg_value,
  round(max(value), 2) AS max_value,
  round(min(value), 2) AS min_value,
  count(1)             AS sample_cnt,
  substr(dt, 1, 4)     AS stat_year
FROM dwd_air_quality
GROUP BY city, substr(dt, 1, 7), indicator, substr(dt, 1, 4);

-- ---------------------------------------------------------------------
-- 表 2：城市 × 日 的 AQI 汇总（含等级与首要污染物）
--   首要污染物判定：AQI > 50 时，取"浓度 / 国标二级限值"比值最大者
--   限值取 GB 3095-2012 二级日均浓度：PM2.5=75、PM10=150、SO2=150、
--   NO2=80、O3 日最大 8 小时=160、CO=4 (mg/m³)
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS dws_city_day_aqi;

CREATE TABLE IF NOT EXISTS dws_city_day_aqi (
  city              STRING COMMENT '城市',
  aqi               INT    COMMENT 'AQI（当日均值四舍五入）',
  aqi_level         STRING COMMENT '空气质量等级：优/良/轻度/中度/重度/严重',
  pm25              DOUBLE COMMENT 'PM2.5 日均',
  pm10              DOUBLE COMMENT 'PM10 日均',
  so2               DOUBLE COMMENT 'SO2 日均',
  no2               DOUBLE COMMENT 'NO2 日均',
  o3                DOUBLE COMMENT 'O3 日均',
  co                DOUBLE COMMENT 'CO 日均',
  primary_pollutant STRING COMMENT '首要污染物：无/PM2.5/PM10/SO2/NO2/O3/CO'
)
COMMENT 'DWS：城市日度 AQI 汇总（分区按日）'
PARTITIONED BY (dt STRING COMMENT '日期 YYYY-MM-DD')
STORED AS ORC
LOCATION '/data/hive/warehouse/dws/city_day_aqi'
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

INSERT OVERWRITE TABLE dws_city_day_aqi PARTITION (dt)
SELECT
  city,
  aqi,
  CASE WHEN aqi IS NULL THEN '无数据'
       WHEN aqi <= 50  THEN '优'
       WHEN aqi <= 100 THEN '良'
       WHEN aqi <= 150 THEN '轻度污染'
       WHEN aqi <= 200 THEN '中度污染'
       WHEN aqi <= 300 THEN '重度污染'
       ELSE '严重污染' END AS aqi_level,
  pm25, pm10, so2, no2, o3, co,
  CASE WHEN aqi IS NULL OR aqi <= 50 THEN '无'
       WHEN r_pm25 >= r_pm10 AND r_pm25 >= r_so2 AND r_pm25 >= r_no2
            AND r_pm25 >= r_o3 AND r_pm25 >= r_co THEN 'PM2.5'
       WHEN r_pm10 >= r_so2 AND r_pm10 >= r_no2
            AND r_pm10 >= r_o3 AND r_pm10 >= r_co THEN 'PM10'
       WHEN r_o3 >= r_so2 AND r_o3 >= r_no2 AND r_o3 >= r_co THEN 'O3'
       WHEN r_no2 >= r_so2 AND r_no2 >= r_co THEN 'NO2'
       WHEN r_so2 >= r_co THEN 'SO2'
       ELSE 'CO' END AS primary_pollutant,
  dt
FROM (
  SELECT
    city,
    dt,
    CAST(round(avg(CASE WHEN indicator = 'AQI'   THEN value END)) AS INT) AS aqi,
    round(avg(CASE WHEN indicator = 'PM2.5' THEN value END), 1) AS pm25,
    round(avg(CASE WHEN indicator = 'PM10'  THEN value END), 1) AS pm10,
    round(avg(CASE WHEN indicator = 'SO2'   THEN value END), 1) AS so2,
    round(avg(CASE WHEN indicator = 'NO2'   THEN value END), 1) AS no2,
    round(avg(CASE WHEN indicator = 'O3'    THEN value END), 1) AS o3,
    round(avg(CASE WHEN indicator = 'CO'    THEN value END), 3) AS co,
    coalesce(avg(CASE WHEN indicator = 'PM2.5' THEN value END) / 75,  0) AS r_pm25,
    coalesce(avg(CASE WHEN indicator = 'PM10'  THEN value END) / 150, 0) AS r_pm10,
    coalesce(avg(CASE WHEN indicator = 'SO2'   THEN value END) / 150, 0) AS r_so2,
    coalesce(avg(CASE WHEN indicator = 'NO2'   THEN value END) / 80,  0) AS r_no2,
    coalesce(avg(CASE WHEN indicator = 'O3'    THEN value END) / 160, 0) AS r_o3,
    coalesce(avg(CASE WHEN indicator = 'CO'    THEN value END) / 4,   0) AS r_co
  FROM dwd_air_quality
  GROUP BY city, dt
) t;

-- 汇总结果抽样
SELECT dt, city, aqi, aqi_level, primary_pollutant
FROM dws_city_day_aqi
ORDER BY dt DESC, aqi DESC
LIMIT 20;
