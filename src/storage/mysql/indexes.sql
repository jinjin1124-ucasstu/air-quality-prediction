-- =====================================================================
-- 环节二：MySQL 索引脚本（导入完成后再执行）
-- 设计依据：覆盖四类典型查询
--   ① 概览统计         → 全表 COUNT，无需索引
--   ② 单城市单指标按月聚合 → (city_id, indicator, date_key)
--   ③ 指标维度排行/对比     → (indicator, city_id, date_key)
--   ④ 指标值分布/阈值筛选   → (indicator, value)
-- 用法：mysql -uroot -p air_quality < src/storage/mysql/indexes.sql
-- 注意：重复执行会报“Duplicate key name”，属正常现象，可忽略。
-- =====================================================================
USE air_quality;

-- 单列索引：满足最基础的单条件过滤
CREATE INDEX idx_date    ON fact_air_quality (date_key);
CREATE INDEX idx_city    ON fact_air_quality (city_id);
CREATE INDEX idx_ind     ON fact_air_quality (indicator);

-- 组合索引：最左前缀分别为 city_id / indicator，覆盖两条高频访问路径
CREATE INDEX idx_city_ind ON fact_air_quality (city_id, indicator, date_key);
CREATE INDEX idx_ind_city ON fact_air_quality (indicator, city_id, date_key);

-- 值域筛查（AQI > 200 的重污染小时数统计等）
CREATE INDEX idx_ind_val  ON fact_air_quality (indicator, value);

-- 建完索引后刷新统计信息，让优化器选出正确的执行计划
ANALYZE TABLE fact_air_quality;
