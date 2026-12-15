-- =====================================================================
-- 环节二（数据存储与管理）日级星型演示表 —— 建表脚本
-- ---------------------------------------------------------------------
-- 用途：在结果库中演示星型模型（维度表 JOIN 事实表 + 组合索引），
--       目前仅用于城市对比页 /cityCompare 的取数（见 dao/cityCompare.py）。
-- 粒度：一行事实 = 城市 × 指标 × 日，共 346 万行。
-- 数据源：由主表 city_quality_data_22_26（2022–2025，49.4 万城市日 × 7 指标）
--         UNPIVOT 拆分而来，加载脚本见同目录 star_load.sql。
-- 表说明：
--   star_dim_city   城市维，343 行（city_name 唯一，附经纬度）
--   star_dim_date   日期维，1461 行（2022-01-01 ~ 2025-12-31，含年月日/星期）
--   star_fact_air   日级事实表，346 万行（aqi/co/no2/o3/pm2_5/pm10/so2）
-- 注意：本脚本为环节二演示用途，与早期小时级三表（dim_city/dim_date/
--       fact_air_quality，1045.7 万行）不同，勿混用；执行会 DROP 重建这三张表。
-- 用法：先执行本脚本建表，再执行 star_load.sql 灌数。
--       mysql -uroot -p < src/storage/mysql/star_schema.sql
-- =====================================================================
USE air_quality;

DROP TABLE IF EXISTS star_fact_air;
DROP TABLE IF EXISTS star_dim_city;
DROP TABLE IF EXISTS star_dim_date;

CREATE TABLE star_dim_city (
  city_id   INT NOT NULL AUTO_INCREMENT COMMENT '城市代理键',
  city_name VARCHAR(255) NOT NULL COMMENT '城市名称',
  lat       DECIMAL(15,10) NULL COMMENT '纬度（主表经纬度）',
  lon       DECIMAL(15,10) NULL COMMENT '经度（主表经纬度）',
  PRIMARY KEY (city_id),
  UNIQUE KEY uk_city_name (city_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='星型演示-城市维';

CREATE TABLE star_dim_date (
  date_key   INT NOT NULL COMMENT '日期键 YYYYMMDD',
  date_value DATE NOT NULL COMMENT '日期',
  year       INT NULL,
  month      INT NULL,
  day        INT NULL,
  weekday    INT NULL COMMENT '0=周一',
  PRIMARY KEY (date_key),
  KEY idx_dates (date_value)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='星型演示-日期维';

CREATE TABLE star_fact_air (
  id        BIGINT NOT NULL AUTO_INCREMENT,
  date_key  INT NOT NULL COMMENT '→ star_dim_date',
  city_id   INT NOT NULL COMMENT '→ star_dim_city',
  indicator VARCHAR(10) NOT NULL COMMENT 'aqi/co/no2/o3/pm2_5/pm10/so2',
  value     FLOAT NOT NULL COMMENT '日值；与宽表同源',
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='星型演示-日级事实表';
