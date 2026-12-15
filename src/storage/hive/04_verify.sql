-- =====================================================================
-- 环节二：Hive 数仓 —— 校验与典型查询
-- 说明：这些查询与 src/storage/hive/run_all.sh 第 6~9 步等价，已在 2024 Q1 上跑通；
--       单独执行需要容器内的 Derby 元数据还在（run_all.sh 用的是一次性容器，跑完即删）。
-- 作用：答辩时"证明链路可用"的一组可执行命令，也可直接截图进报告。
-- 注意：别名统一用 ASCII，中文列名报告里展示时再改名，避免保留字/编码问题。
-- =====================================================================

USE air_quality;

-- ---------------------------------------------------------------------
-- 1. 三层数据量对照（行数应逐层递进或持平）
-- ---------------------------------------------------------------------
SELECT 'ODS' AS layer, COUNT(1) AS cnt FROM ods_air_quality
UNION ALL SELECT 'DWD', COUNT(1) FROM dwd_air_quality
UNION ALL SELECT 'DWS-month', COUNT(1) FROM dws_city_month_indicator
UNION ALL SELECT 'DWS-day', COUNT(1) FROM dws_city_day_aqi;

-- ---------------------------------------------------------------------
-- 2. 分区情况：验证分区裁剪确实生效
-- ---------------------------------------------------------------------
SHOW PARTITIONS dwd_air_quality;
SELECT COUNT(DISTINCT dt) AS day_cnt FROM dwd_air_quality;

-- 分区裁剪：WHERE dt = '2024-03-01' 只扫描该分区（看 EXPLAIN 里的分区过滤）
EXPLAIN
SELECT city, AVG(value)
FROM dwd_air_quality
WHERE dt = '2024-03-01' AND indicator = 'PM2.5'
GROUP BY city;

-- ---------------------------------------------------------------------
-- 3. 典型分析查询
-- ---------------------------------------------------------------------
-- 3.1 指定城市（北京）逐月 PM2.5 均值
--     注意：必须带城市过滤，否则算的是"全国月均"
SELECT substr(dt, 1, 7) AS stat_month,
       round(AVG(value), 2) AS pm25_avg,
       COUNT(1)             AS sample_cnt
FROM dwd_air_quality
WHERE indicator = 'PM2.5'
  AND city = '北京'
  AND dt >= '2024-01-01' AND dt <= '2024-12-31'
GROUP BY substr(dt, 1, 7)
ORDER BY stat_month;

-- 3.2 城市 AQI 年均排行（前 15），同时看重污染天数
SELECT city,
       round(AVG(aqi), 1) AS avg_aqi,
       MAX(aqi)           AS max_aqi,
       SUM(CASE WHEN aqi > 200 THEN 1 ELSE 0 END) AS heavy_days
FROM dws_city_day_aqi
GROUP BY city
ORDER BY avg_aqi DESC
LIMIT 15;

-- 3.3 空气质量等级天数占比
SELECT aqi_level, COUNT(1) AS days,
       round(COUNT(1) * 100.0 / SUM(COUNT(1)) OVER (), 2) AS pct
FROM dws_city_day_aqi
GROUP BY aqi_level
ORDER BY days DESC;

-- 3.4 首要污染物分布
SELECT primary_pollutant, COUNT(1) AS days
FROM dws_city_day_aqi
GROUP BY primary_pollutant
ORDER BY days DESC;

-- 3.5 季节特征：冬季 vs 夏季 PM2.5（验证假设 H1）
SELECT CASE WHEN substr(dt, 6, 2) IN ('12', '01', '02') THEN '冬季'
            WHEN substr(dt, 6, 2) IN ('06', '07', '08') THEN '夏季'
            ELSE '过渡季' END AS season,
       round(AVG(value), 2) AS pm25_avg
FROM dwd_air_quality
WHERE indicator = 'PM2.5'
GROUP BY CASE WHEN substr(dt, 6, 2) IN ('12', '01', '02') THEN '冬季'
              WHEN substr(dt, 6, 2) IN ('06', '07', '08') THEN '夏季'
              ELSE '过渡季' END
ORDER BY pm25_avg DESC;
