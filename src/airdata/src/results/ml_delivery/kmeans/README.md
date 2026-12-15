# K-Means 城市空气污染聚类结果交付说明

## 1. 项目概述

本模块使用 Spark MLlib 中的 K-Means 算法，对全国城市空气污染特征进行无监督聚类分析。

- 分析对象：全国342个城市
- 数据范围：2022—2025年
- 聚类指标：AQI、PM2.5、PM10、SO2、NO2、CO、O3
- 最终聚类数量：K=2
- 特征处理：城市级数据聚合、缺失值中位数填补、部分污染物 log1p 变换、StandardScaler 标准化
- 模型评价：Silhouette 系数、WSSSE

本模块用于识别不同城市的空气污染特征差异，不用于预测未来空气质量数值。

## 2. 文件目录

```text
kmeans/
├── city_pollution_features.csv
├── city_clustering_evaluation.csv
├── city_pollution_clustering.csv
├── city_cluster_profile.csv
└── README.md
```

## 3. 数据文件说明

### 3.1 city_pollution_features.csv

用途：保存参与聚类的城市级污染特征数据。

字段：

| 字段 | 含义 |
|---|---|
| city | 城市名称 |
| AQI | 空气质量指数 |
| PM25_24h | PM2.5日均浓度 |
| PM10_24h | PM10日均浓度 |
| SO2_24h | SO2日均浓度 |
| NO2_24h | NO2日均浓度 |
| CO_24h | CO日均浓度 |
| O3_8h | O3八小时指标 |

### 3.2 city_clustering_evaluation.csv

用途：保存不同聚类数量下的模型评价结果。

| 字段 | 含义 |
|---|---|
| k | 聚类类别数量 |
| silhouette | 轮廓系数，数值越高通常表示聚类划分质量越好 |
| wssse | 簇内平方误差和，反映簇内样本离散程度 |

本次测试范围为 K=2 至 K=8，最终选择 K=2。

K=2 时：
- Silhouette：0.493292
- WSSSE：1530.981789

### 3.3 city_pollution_clustering.csv

用途：保存每个城市的污染特征和最终聚类标签，是城市聚类地图和城市详情展示的主要数据源。

| 字段 | 含义 |
|---|---|
| city | 城市名称 |
| AQI | 空气质量指数 |
| PM25_24h | PM2.5日均浓度 |
| PM10_24h | PM10日均浓度 |
| SO2_24h | SO2日均浓度 |
| NO2_24h | NO2日均浓度 |
| CO_24h | CO日均浓度 |
| O3_8h | O3八小时指标 |
| cluster | 城市所属聚类类别，取值为0或1 |

注意：cluster=0和cluster=1是算法生成的类别标签，不代表官方空气质量等级。

### 3.4 city_cluster_profile.csv

用途：保存每个聚类类别的城市数量及污染特征统计，用于聚类画像和类别对比图表。

字段说明：

| 字段 | 含义 |
|---|---|
| cluster | 聚类类别 |
| city_count | 该类别城市数量 |
| avg_AQI | AQI平均值 |
| min_AQI | AQI最小值 |
| max_AQI | AQI最大值 |
| avg_PM25_24h | PM2.5平均值 |
| min_PM25_24h | PM2.5最小值 |
| max_PM25_24h | PM2.5最大值 |
| avg_PM10_24h | PM10平均值 |
| min_PM10_24h | PM10最小值 |
| max_PM10_24h | PM10最大值 |
| avg_SO2_24h | SO2平均值 |
| min_SO2_24h | SO2最小值 |
| max_SO2_24h | SO2最大值 |
| avg_NO2_24h | NO2平均值 |
| min_NO2_24h | NO2最小值 |
| max_NO2_24h | NO2最大值 |
| avg_CO_24h | CO平均值 |
| min_CO_24h | CO最小值 |
| max_CO_24h | CO最大值 |
| avg_O3_8h | O3平均值 |
| min_O3_8h | O3最小值 |
| max_O3_8h | O3最大值 |

## 4. 当前聚类结果

| 聚类类别 | 城市数量 | 平均AQI | 平均PM2.5 | 平均PM10 |
|---|---:|---:|---:|---:|
| Cluster 0 | 150 | 39.83 | 21.88 | 38.20 |
| Cluster 1 | 192 | 66.19 | 37.54 | 74.19 |

初步分析：
- Cluster 0整体污染物浓度相对较低。
- Cluster 1整体污染物浓度相对较高。
- 两个类别在颗粒物、NO2、CO等指标上存在差异。

上述类别名称仅用于相对特征解释，不等同于官方空气质量等级。

## 5. 可视化使用建议

| 可视化内容 | 数据文件 | 推荐图表 |
|---|---|---|
| 全国城市聚类分布 | city_pollution_clustering.csv | 全国地图、散点图 |
| 城市污染特征详情 | city_pollution_clustering.csv | 城市详情卡片、雷达图 |
| 聚类类别数量 | city_cluster_profile.csv | 饼图、柱状图 |
| 两类污染物对比 | city_cluster_profile.csv | 分组柱状图 |
| K值评价 | city_clustering_evaluation.csv | 折线图 |
| 城市污染特征 | city_pollution_features.csv | 污染物对比图 |

## 6. 数据使用注意事项

1. 所有 CSV 文件均采用 UTF-8 编码，城市名称为中文。
2. 城市名称可作为城市关联字段，但地图展示需要另外匹配城市行政区划边界或经纬度数据。
3. 污染物浓度单位应以原始数据集的数据字典为准，不能仅凭字段名称推断。
4. cluster字段是分类标签，不应直接解释为官方污染等级。
5. 聚类模型使用标准化后的特征进行计算，但交付 CSV 中的污染物数值保留原始特征尺度。
6. 城市聚类结果与随机森林预测结果属于不同模型模块，应分别展示。

## 7. 数据存放位置

```text
/home/kail/airdata/src/results/ml_delivery/kmeans/
```

本目录为提供给前端可视化模块的K-Means数据交付目录。原始模型结果保存在：

```text
/home/kail/airdata/src/results/clustering/
```
