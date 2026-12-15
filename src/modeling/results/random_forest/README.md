# 随机森林：城市月度 AQI 预测

## 数据来源

- 优先：Hive DWS `dws_city_month_indicator`（`hdfs://localhost:9000/warehouse/air/dws/city_month_indicator`）
- 回退：由 `data/processed/china_air_YYYY.parquet`（2022—2025）按城市×月×指标聚合，口径对齐 DWS（排除 `is_suspect`）

## 预测目标

预测某城市**下一个月**的平均 AQI。预测 M 月时仅使用 M-1 及更早月份指标，避免目标泄漏。

## 特征说明

| 特征 | 含义 |
|---|---|
| AQI_lag1/2/3 | 上月 / 前 2 月 / 前 3 月 AQI |
| PM25/PM10/SO2/NO2/CO/O3_lag1 | 上月污染物均值 |
| AQI_roll3 / PM25_roll3 / PM10_roll3 | 近 3 个月滚动均值（不含当月） |
| month | 目标月（1—12） |
| city（One-Hot） | 城市类别编码，不作连续数值 |

标签 `label` = 目标月真实 AQI。

## 划分

| 集合 | 年份 |
|---|---|
| 训练集 | 2022—2023 |
| 验证集 | 2024 |
| 测试集 | 2025 |

滞后特征要求城市月份连续；缺月不会把更早月份误当作「上月」。

## 模型参数

```json
{
  "params": {
    "numTrees": 150,
    "maxDepth": 12,
    "maxBins": 64,
    "seed": 42
  },
  "val_rmse": 12.267258523307689,
  "retrain_with_val": true
}
```

算法：Spark MLlib `RandomForestRegressor`；城市经 `StringIndexer` + `OneHotEncoder` 后与数值特征 `VectorAssembler` 拼接。

## 输出文件

| 文件 | 内容 |
|---|---|
| `aqi_predictions.csv` | 城市、预测月份、真实 AQI、预测 AQI（测试集，4068 行） |
| `model_metrics.csv` | 各划分上 RF 与「上月基线」的 RMSE / MAE / R² |
| `feature_importance.csv` | 特征重要性 |
| `figures/` | 真实vs预测、重要性、残差分布示意 |

评价指标见：`src/modeling/results/random_forest/model_metrics.csv`（当前：`/mnt/e/大数据项目/基于Hadoop+Spark+Hive的空气质量预测与可视化系统/src/modeling/results/random_forest/model_metrics.csv`）

完整复现步骤见：`README/随机森林部分复现文档.md`。

## 与 K-Means 的关系

K-Means 从城市维度刻画污染类型差异；本模块从时间维度预测下月 AQI。二者共用 DWS 月度指标，任务独立、互不替换。
