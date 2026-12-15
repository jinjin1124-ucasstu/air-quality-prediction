# 基于 Hadoop + Spark + Hive 的空气质量监测分析平台

《大数据技术》课程设计 · 第 5 组

从国家环境监测总站公开的城市逐小时数据出发，完成 **采集清洗 → HDFS 存储 → Hive 数仓 → Spark 统计与建模 → MySQL 结果库 → Flask 可视化** 五层链路。

- 数据：2014—2026 共 4,348 个日文件（1.66 GB、153.4 万行宽表），清洗后 13 个年度、5.41 亿行
- 数仓：Hive 3.1.3 三层 ODS/DWD/DWS，两条链路（演示链路 2024 Q1、91 个日分区；分析链路 2022—2025、48 个年月分区）
- 分析：四类统计 + K-Means 聚类（K=2、轮廓系数 0.4933）+ 随机森林月度预测（测试集 RMSE 14.35、R² 0.7274）
- 应用：MySQL 结果库 10 张表，Flask 10 个视图 / 19 个接口，ECharts 渲染，Redis 缓存（挂了自动回退查库）

## 目录结构

```
src/
  crawler/         实时辅线采集（Open-Meteo / 和风天气）
  preprocessing/   清洗（clean.py，9 条规则）
  storage/         Hive 建表与装载、MySQL 建表与入库脚本
  airdata/         分析链路 SQL、五类分析脚本（排名/趋势/四季/污染物/聚类）、Spark ETL
  modeling/        随机森林与线性回归对照（特征、训练、评估、预测）
  visualization/   Flask + DAO/Service/API + ECharts 模板与静态资源
data/
  raw/             CNEMC 原始日文件（4,348 个）
  processed/       清洗后的年度 Parquet（13 年）
  hive/            演示链路 91 个日分区 CSV
  results/         城市日宽表 city_day.parquet
  weather/ sample/ collect/   气象、样例、实时采集
  air_quality.sql  MySQL 结果库导出（10 张表，Git LFS）
docs/
  report/          课程设计报告（docx）与答辩 PPT
  项目可运行证据/   全链路运行日志与接口测速
README/            需求、架构、算法、分工、交接与运行指南
requirements.txt   Python 依赖
```

## 运行方式

> 完整步骤（含 HDFS/YARN/Hive 配置、逐层命令、预期输出、常见问题）见 **[README/运行指南.md](README/运行指南.md)**。

环境：JDK 8、Hadoop 3.3.4、Hive 3.1.3、Spark 3.2.1、MySQL 8.0、Redis 5+、Python 3.11。

### 只看可视化页面（最快）

```bash
git lfs install && git lfs pull            # 拉取 air_quality.sql（166 MB，LFS）
mysql -uroot -p -e "CREATE DATABASE IF NOT EXISTS air_quality DEFAULT CHARSET utf8mb4"
mysql -uroot -p air_quality < data/air_quality.sql
pip install -r requirements.txt
cd src/visualization && python main.py     # 打开 http://127.0.0.1:5000
```

### 全链路重跑

```bash
pip install -r requirements.txt

python src/preprocessing/clean.py --all                      # 1. 清洗
python src/storage/export_hive_ods.py --year 2024 --months 1-3 --container-root "$PWD/data/hive"
# 2. Hive 三层：ODS → DWD → DWS（命令见 README/运行指南.md 第 3 步）
python3 src/airdata/src/etl/spark_etl_multi_year.py --years 2022-2025   # 3. 分析链路 DWD/DWS
for s in 01_city_aqi_ranking 02_monthly_trend_analysis 03_seasonal_analysis \
         04_pollutant_statistics 05_city_pollution_clustering; do
  python3 src/airdata/src/analysis/$s.py                               # 4. 五类分析
done
cd src/modeling/random_forest
python3 01_prepare_features.py && python3 02_train_random_forest.py     # 5. 建模
cd -
python src/storage/load_to_mysql.py --months 1-3                        # 6. 结果入库
mysql -uroot -p air_quality < src/storage/mysql/star_schema.sql
mysql -uroot -p air_quality < src/storage/mysql/star_load.sql
```

## 交付物

| 文件 | 说明 |
|---|---|
| `docs/report/大数据技术课程设计报告.docx` | 课程设计报告（53 页） |
| `docs/report/空气质量监测分析平台答辩.pptx` | 答辩 PPT（21 页） |
| `docs/项目可运行证据/` | 全链路运行日志、页面验证、接口测速 |
| `README/` | 需求分析、总体架构、数据说明、算法、分工与交接文档 |

仓库包含全部数据（约 3.3 GB），克隆较慢；只浏览代码与报告可直接看网页。`data/air_quality.sql` 通过 Git LFS 存储，克隆前需执行 `git lfs install`。
