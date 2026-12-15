-- =====================================================================
-- 环节三（聚类建模）结果入库：kmeans_evaluation + kmeans_city_cluster
-- ---------------------------------------------------------------------
-- 数据源：src/airdata/src/results/ml_delivery/kmeans/（K-Means 交付，
--         CSV 为 UTF-8 无 BOM、CRLF 换行、首行表头）
-- 表说明（features.csv 不建表：342×7 特征已含在聚类结果表里，避免冗余）：
--   kmeans_evaluation     k=2~8 聚类效果评估（silhouette / WSSSE）
--   kmeans_city_cluster   342 城市特征 + 最终簇标签（k=2 最优）
-- 注：簇画像不再单独建表，由 kmeans_city_cluster 现场 GROUP BY 聚合（dao/kmeansDao.py）
-- =====================================================================

USE air_quality;

-- ---------------------------------------------------------------------
-- 表 1：聚类效果评估（k=2 silhouette≈0.4933 最高，为选定 k）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS kmeans_evaluation (
  k          INT    NOT NULL COMMENT '簇数 k',
  silhouette DOUBLE COMMENT '轮廓系数（越大越好）',
  wssse      DOUBLE COMMENT '簇内误差平方和（越小越好）',
  PRIMARY KEY (k)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
  COMMENT '环节三 K-Means 聚类效果评估（k=2~8）';

-- ---------------------------------------------------------------------
-- 表 2：城市聚类结果（特征向量 + 簇标签，污染地图/散点图数据源）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS kmeans_city_cluster (
  id       INT         NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  city     VARCHAR(64) NOT NULL COMMENT '城市',
  aqi      DOUBLE      COMMENT 'AQI 均值',
  pm25_24h DOUBLE      COMMENT 'PM2.5 24h 均值',
  pm10_24h DOUBLE      COMMENT 'PM10 24h 均值',
  so2_24h  DOUBLE      COMMENT 'SO2 24h 均值',
  no2_24h  DOUBLE      COMMENT 'NO2 24h 均值',
  co_24h   DOUBLE      COMMENT 'CO 24h 均值',
  o3_8h    DOUBLE      COMMENT 'O3 8h 均值',
  cluster  INT         NOT NULL COMMENT '簇标签（0=低污染稳定簇 / 1=高污染波动簇）',
  PRIMARY KEY (id),
  UNIQUE KEY uk_city (city),
  KEY idx_cluster (cluster)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
  COMMENT '环节三 K-Means 城市聚类结果（342 城市 × 7 特征 + 簇标签）';



-- ---------------------------------------------------------------------
-- 灌数（幂等：先清空再加载）
-- 注意：IGNORE 1 LINES 跳过表头（CSV 无 BOM）；\r\n 对应 CRLF
-- ---------------------------------------------------------------------
TRUNCATE TABLE kmeans_evaluation;
TRUNCATE TABLE kmeans_city_cluster;

LOAD DATA LOCAL INFILE 'city_clustering_evaluation.csv'
INTO TABLE kmeans_evaluation
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ESCAPED BY ''
LINES TERMINATED BY '\r\n'
IGNORE 1 LINES
(k, silhouette, wssse);

LOAD DATA LOCAL INFILE 'city_pollution_clustering.csv'
INTO TABLE kmeans_city_cluster
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' ESCAPED BY ''
LINES TERMINATED BY '\r\n'
IGNORE 1 LINES
(city, aqi, pm25_24h, pm10_24h, so2_24h, no2_24h, co_24h, o3_8h, cluster);



-- ---------------------------------------------------------------------
-- 验收：应为 7 行 / 342 行；画像 2 行由 city_cluster 聚合得到；
--       k=2 silhouette≈0.4933；簇 0=150 城、簇 1=192 城
-- ---------------------------------------------------------------------
SELECT COUNT(*) AS evaluation_rows FROM kmeans_evaluation;
SELECT COUNT(*) AS city_cluster_rows FROM kmeans_city_cluster;
SELECT k, ROUND(silhouette, 4) AS silhouette, ROUND(wssse, 2) AS wssse
FROM kmeans_evaluation ORDER BY k;
SELECT cluster, COUNT(*) AS city_count, ROUND(AVG(aqi), 2) AS avg_aqi, ROUND(MAX(aqi), 2) AS max_aqi
FROM kmeans_city_cluster GROUP BY cluster ORDER BY cluster;
SELECT cluster, COUNT(*) AS n FROM kmeans_city_cluster GROUP BY cluster;
SELECT city, ROUND(aqi, 1) AS aqi, cluster
FROM kmeans_city_cluster ORDER BY aqi DESC LIMIT 5;
