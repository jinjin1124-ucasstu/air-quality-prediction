-- =====================================================================
-- 环节二：数据存储与管理 —— MySQL 结果库（星型模型）建表脚本
-- 说明：本脚本可重复执行（IF NOT EXISTS），表结构与现有库完全一致。
-- 用法：mysql -uroot -p < src/storage/mysql/schema.sql
--       或在 load_to_mysql.py 中自动执行
-- =====================================================================

CREATE DATABASE IF NOT EXISTS air_quality
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE air_quality;

-- ---------------------------------------------------------------------
-- 维度表 1：城市维
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_city (
  city_id   INT          NOT NULL AUTO_INCREMENT COMMENT '城市代理键',
  city_name VARCHAR(50)  NOT NULL                COMMENT '城市名称（与原始数据一致）',
  lat       DECIMAL(8,4) NULL                    COMMENT '纬度（市级驻地，供地图可视化）',
  lon       DECIMAL(8,4) NULL                    COMMENT '经度（市级驻地，供地图可视化）',
  PRIMARY KEY (city_id),
  UNIQUE KEY uk_city_name (city_name)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '城市维度表';

-- ---------------------------------------------------------------------
-- 维度表 2：日期维
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_date (
  date_key   INT  NOT NULL COMMENT '日期键 YYYYMMDD',
  date_value DATE NOT NULL COMMENT '日期',
  year       INT  NULL     COMMENT '年',
  month      INT  NULL     COMMENT '月',
  day        INT  NULL     COMMENT '日',
  weekday    INT  NULL     COMMENT '星期（0=周一）',
  PRIMARY KEY (date_key)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '日期维度表';

-- ---------------------------------------------------------------------
-- 事实表：空气质量逐小时明细（长表）
-- 一行 = 一个城市 × 一个指标 × 一个小时的取值
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_air_quality (
  id        BIGINT      NOT NULL AUTO_INCREMENT COMMENT '事实表代理键',
  date_key  INT         NOT NULL                COMMENT '日期键 → dim_date',
  hour      TINYINT     NOT NULL                COMMENT '小时 0-23',
  city_id   INT         NOT NULL                COMMENT '城市键 → dim_city',
  indicator VARCHAR(10) NOT NULL                COMMENT '指标名：AQI/PM2.5/PM10/SO2/NO2/O3/CO 及其 _24h 变体',
  value       FLOAT   NULL COMMENT '指标值（CO 单位 mg/m³，其余 μg/m³）；真实缺失为 NULL',
  is_imputed  TINYINT NOT NULL DEFAULT 0 COMMENT '1=该值由线性插值补出，0=真实观测',
  is_suspect  TINYINT NOT NULL DEFAULT 0 COMMENT '1=超物理上限或负值，值已保留待核查',
  PRIMARY KEY (id)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '空气质量事实表';

-- ---------------------------------------------------------------------
-- 索引：演示"索引优化前后对比"用。
-- 注意：千万行数据上边导入边建索引会显著拖慢导入，
--       正确做法是先导入、后建索引（见 src/storage/mysql/indexes.sql）。
-- ---------------------------------------------------------------------
