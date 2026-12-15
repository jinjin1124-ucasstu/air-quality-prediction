-- =====================================================================
-- 环节三（预测建模）结果入库：model_eval + prediction_result
-- ---------------------------------------------------------------------
-- 口径：城市月度 AQI 随机森林回归（src/modeling/random_forest/）
-- 数据源：src/modeling/results/random_forest/
--         ├── model_metrics.csv    评估指标（RF + 上月基线 × train/val/test）
--         └── aqi_predictions.csv  测试集月度预测（4068 行 / 339 城 / 2025 全年）
--         两份 CSV 均为 UTF-8 带 BOM、LF 换行、首行表头
-- 说明：两张表都由 LOAD DATA 装载，不再写死数值——重跑后库里的指标
--       自动跟随 CSV 更新，避免"SQL 里的旧数字"与"实际计算结果"脱节。
--       请在 src/modeling/results/random_forest/ 目录下执行本脚本。
-- =====================================================================

USE air_quality;

-- ---------------------------------------------------------------------
-- 表 1：模型评估（RMSE / MAE / R²），stage=train|val|test，
--       test + random_forest + selected=1 为正式测试集结果
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_eval (
  id          INT          NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  trained_at  DATETIME             COMMENT '训练时间',
  city        VARCHAR(64)          COMMENT '城市（all=全城统一模型）',
  target      VARCHAR(16)          COMMENT '预测目标：AQI（月度均值）',
  model_name  VARCHAR(32)          COMMENT 'random_forest / baseline_lag1',
  stage       VARCHAR(8)           COMMENT 'train / val / test',
  rmse        DOUBLE               COMMENT '均方根误差',
  mae         DOUBLE               COMMENT '平均绝对误差 MAE',
  r2          DOUBLE               COMMENT '决定系数 R²',
  train_rows  INT                  COMMENT '训练样本数（月×城），可由特征表复核',
  test_rows   INT                  COMMENT '该划分样本数',
  selected    TINYINT              COMMENT '1=正式测试集结果（写报告用）',
  model_path  VARCHAR(255)         COMMENT '模型产物路径，基线行为空',
  params      VARCHAR(255)         COMMENT '超参数',
  PRIMARY KEY (id),
  KEY idx_eval_city_target (city, target, stage)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
  COMMENT '环节三模型评估表（随机森林月度 AQI，RF+上月基线，train/val/test）';

-- ---------------------------------------------------------------------
-- 表 2：测试集月度预测结果（预测曲线图数据源，/api/prediction）
--       ts 存当月首日（如 2025-01-01），按月聚合即原始粒度
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS prediction_result (
  id          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  trained_at  DATETIME             COMMENT '训练时间',
  city        VARCHAR(64)          COMMENT '城市',
  target      VARCHAR(16)          COMMENT '预测目标：AQI（月度均值）',
  model_name  VARCHAR(32)          COMMENT '模型名：random_forest',
  ts          DATETIME             COMMENT '预测月份（当月首日 00:00:00）',
  y_true      DOUBLE               COMMENT '真实月均 AQI',
  y_pred      DOUBLE               COMMENT '预测月均 AQI',
  PRIMARY KEY (id),
  KEY idx_pred_city_target_ts (city, target, ts)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
  COMMENT '环节三随机森林月度 AQI 预测（339 城 × 2025 全年 12 个月测试集）';

-- ---------------------------------------------------------------------
-- 灌数（幂等：先清空再加载）
-- ---------------------------------------------------------------------
TRUNCATE TABLE model_eval;
TRUNCATE TABLE prediction_result;

-- 评估指标：直接从 model_metrics.csv 装载（split,model,rmse,mae,r2）
LOAD DATA LOCAL INFILE 'model_metrics.csv'
INTO TABLE model_eval
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY ''
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(@split, @model, @rmse, @mae, @r2)
SET trained_at = NOW(),
    city = 'all',
    target = 'AQI',
    model_name = @model,
    stage = @split,
    rmse = @rmse,
    mae = @mae,
    r2 = @r2,
    train_rows = NULL,
    test_rows = NULL,
    selected = IF(@split = 'test' AND @model = 'random_forest', 1, 0),
    model_path = NULL,
    params = NULL;

-- 测试集月度预测（city,pred_month,actual_aqi,predicted_aqi）
LOAD DATA LOCAL INFILE 'aqi_predictions.csv'
INTO TABLE prediction_result
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY ''
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(city, @m, @a, @p)
SET trained_at = NOW(),
    target = 'AQI',
    model_name = 'random_forest',
    ts = STR_TO_DATE(CONCAT(@m, '-01'), '%Y-%m-%d'),
    y_true = @a,
    y_pred = @p;

-- ---------------------------------------------------------------------
-- 验收：应为 6 行 / 4068 行；test + random_forest 的指标应等于
--       model_metrics.csv 中 test,random_forest 那一行
-- ---------------------------------------------------------------------
SELECT COUNT(*) AS model_eval_rows FROM model_eval;
SELECT COUNT(*) AS prediction_result_rows FROM prediction_result;
SELECT stage, model_name, ROUND(rmse, 4) AS rmse, ROUND(mae, 4) AS mae,
       ROUND(r2, 4) AS r2, selected
FROM model_eval ORDER BY id;
