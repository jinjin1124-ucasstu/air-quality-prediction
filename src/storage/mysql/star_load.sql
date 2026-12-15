-- =====================================================================
-- 环节二（数据存储与管理）日级星型演示表 —— 灌数脚本
-- ---------------------------------------------------------------------
-- 前置条件：先执行同目录 star_schema.sql 建好三张 star_* 表。
-- 数据源：主表 city_quality_data_22_26，取 2022-01-01 ~ 2025-12-31
--         且 aqi 在 1~500 的有效城市日记录（约 49.4 万行）。
-- 灌数步骤：
--   1) star_dim_city   按城市去重取经纬度（343 行）
--   2) star_dim_date   用数字辅助表生成 1461 天连续日期
--   3) star_fact_air   一行城市日 UNPIVOT 成 7 行指标 → 346 万行
--   4) 建组合索引 idx_star_city_ind / idx_star_ind_date 并 ANALYZE
-- 说明：脚本开头 TRUNCATE 三张表，可重复执行且不会重复灌数。
-- 用法：mysql -uroot -p < src/storage/mysql/star_load.sql
-- =====================================================================
USE air_quality;
TRUNCATE TABLE star_fact_air;
TRUNCATE TABLE star_dim_city;
TRUNCATE TABLE star_dim_date;

-- 1) 城市维：从主表 2022-2025 有效记录取城市与经纬度（去重）
INSERT INTO star_dim_city (city_name, lat, lon)
SELECT cityName, MAX(latitude), MAX(longitude)
FROM city_quality_data_22_26
WHERE time >= '2022-01-01' AND time < '2026-01-01' AND aqi BETWEEN 1 AND 500
GROUP BY cityName;

-- 2) 日期维：2022-01-01 ~ 2025-12-31 共 1461 天
INSERT INTO star_dim_date (date_key, date_value, year, month, day, weekday)
SELECT DATE_FORMAT(d,'%Y%m%d'), d, YEAR(d), MONTH(d), DAY(d), WEEKDAY(d)
FROM (
  SELECT DATE_ADD('2022-01-01', INTERVAL seq DAY) AS d
  FROM (
    SELECT (t1000*1000 + t100*100 + t10*10 + t1) AS seq
    FROM
      (SELECT 0 t1000 UNION SELECT 1) a,
      (SELECT 0 t100 UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4 UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) b,
      (SELECT 0 t10 UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4 UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) c,
      (SELECT 0 t1 UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4 UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) d
    HAVING seq BETWEEN 0 AND 1460
  ) nums
) dates;

-- 3) 事实表：一行城市日 → 7 行指标长表（49.4万 × 7 ≈ 346万行）
INSERT INTO star_fact_air (date_key, city_id, indicator, value)
SELECT DATE_FORMAT(s.time,'%Y%m%d'), c.city_id, 'aqi',   s.aqi
FROM city_quality_data_22_26 s JOIN star_dim_city c ON c.city_name=s.cityName
WHERE s.time>='2022-01-01' AND s.time<'2026-01-01' AND s.aqi BETWEEN 1 AND 500
UNION ALL
SELECT DATE_FORMAT(s.time,'%Y%m%d'), c.city_id, 'co',    s.co
FROM city_quality_data_22_26 s JOIN star_dim_city c ON c.city_name=s.cityName
WHERE s.time>='2022-01-01' AND s.time<'2026-01-01' AND s.aqi BETWEEN 1 AND 500 AND s.co IS NOT NULL
UNION ALL
SELECT DATE_FORMAT(s.time,'%Y%m%d'), c.city_id, 'no2',   s.no2
FROM city_quality_data_22_26 s JOIN star_dim_city c ON c.city_name=s.cityName
WHERE s.time>='2022-01-01' AND s.time<'2026-01-01' AND s.aqi BETWEEN 1 AND 500 AND s.no2 IS NOT NULL
UNION ALL
SELECT DATE_FORMAT(s.time,'%Y%m%d'), c.city_id, 'o3',    s.o3
FROM city_quality_data_22_26 s JOIN star_dim_city c ON c.city_name=s.cityName
WHERE s.time>='2022-01-01' AND s.time<'2026-01-01' AND s.aqi BETWEEN 1 AND 500 AND s.o3 IS NOT NULL
UNION ALL
SELECT DATE_FORMAT(s.time,'%Y%m%d'), c.city_id, 'pm2_5', s.pm2_5
FROM city_quality_data_22_26 s JOIN star_dim_city c ON c.city_name=s.cityName
WHERE s.time>='2022-01-01' AND s.time<'2026-01-01' AND s.aqi BETWEEN 1 AND 500 AND s.pm2_5 IS NOT NULL
UNION ALL
SELECT DATE_FORMAT(s.time,'%Y%m%d'), c.city_id, 'pm10',  s.pm10
FROM city_quality_data_22_26 s JOIN star_dim_city c ON c.city_name=s.cityName
WHERE s.time>='2022-01-01' AND s.time<'2026-01-01' AND s.aqi BETWEEN 1 AND 500 AND s.pm10 IS NOT NULL
UNION ALL
SELECT DATE_FORMAT(s.time,'%Y%m%d'), c.city_id, 'so2',   s.so2
FROM city_quality_data_22_26 s JOIN star_dim_city c ON c.city_name=s.cityName
WHERE s.time>='2022-01-01' AND s.time<'2026-01-01' AND s.aqi BETWEEN 1 AND 500 AND s.so2 IS NOT NULL;

-- 4) 组合索引：覆盖城市×指标×日期查询
CREATE INDEX idx_star_city_ind ON star_fact_air (city_id, indicator, date_key);
CREATE INDEX idx_star_ind_date ON star_fact_air (indicator, date_key);
ANALYZE TABLE star_fact_air;
