# 环节二：数据存储与管理

本文档是**环节二**的完整说明：存储方案选型、数据模型设计、运行步骤、以及环境受限时的取舍论证（课程要求：使用替代方案须说明理由）。

---

## 1. 存储方案总览

项目采用**三层存储**，而不是"一个数据库全装下"，理由是三类数据的访问模式完全不同：

| 层 | 组件 | 存什么 | 为什么放这里 |
|---|---|---|---|
| 归档层 | **Parquet 文件** | 2014–2026 全量清洗结果（5 亿行级） | 列式压缩比约 10:1，单机可存；作为"事实的唯一真相"，随时可重新灌库 |
| 数仓层 | **Hive 3.1** | ODS / DWD / DWS 三层，按日/按年分区 | 面向"分析"：SQL 建模、分区裁剪、列式存储；承载亿级明细的聚合 |
| 结果层 | **MySQL 8.0** | 星型模型（2 维 + 1 事实）+ 预聚合结果 | 面向"应用"：点查快、事务安全、生态成熟，直接对接后端接口 |

**为什么不只用 MySQL**：MySQL 单表过亿后索引维护和聚合都吃力，且缺乏分区裁剪 + 列存，全表扫描代价高。
**为什么不只用 Hive**：Hive 是批处理引擎，单条查询延迟秒级起步，不能直接给大屏做实时点查。
**为什么保留 Parquet**：清洗脚本可重跑，任何一层灌坏了都能从 Parquet 重建，避免"数据只有一份、改坏了没法回退"。

---

## 2. 数据模型设计

### 2.1 MySQL：星型模型

```
            ┌──────────────┐
            │   dim_city   │
            │──────────────│
            │ city_id (PK) │
            │ city_name    │
            │ lat / lon    │
            └──────┬───────┘
                   │ 1
                   │
                   │ N
        ┌──────────┴─────────────┐          ┌──────────────┐
        │    fact_air_quality    │  N     1 │   dim_date   │
        │────────────────────────│──────────│──────────────│
        │ id (PK)                │          │ date_key (PK)│
        │ date_key  ─────────────┼──────────│ date_value   │
        │ city_id   ─────────────┘          │ year/month/  │
        │ hour    TINYINT                   │ day/weekday  │
        │ indicator VARCHAR(10)             └──────────────┘
        │ value   FLOAT
        └────────────────────────┘
```

- **粒度**：一行 = 一个城市 × 一个指标 × 一个小时。
- **质量控制列**：`is_imputed`（1=插值补出）、`is_suspect`（1=超上限/负值，值保留待核查）；
  `value` 为 NULL 表示**真实缺失**（清洗阶段保留空行，不再删除）
- **为什么用长表而不是宽表**：指标种类会随国标调整增加（现有 15 种），长表新增指标不需要改表结构；宽表每加一个指标就要 `ALTER TABLE`。
- **为什么指标不做成独立维表**：指标基数极小（15 个），单独建维表徒增一次 JOIN，放在事实表里作为退化维度更划算。

建表脚本：[`mysql/schema.sql`](mysql/schema.sql)；索引脚本：[`mysql/indexes.sql`](mysql/indexes.sql)。

### 2.2 Hive：三层数仓 + 分区

| 层 | 表 | 格式 | 分区 | 职责 |
|---|---|---|---|---|
| ODS | `ods_air_quality` | TEXTFILE（外部表） | `dt`（日） | 原样落地，不做加工；外部表保证删表不删数据 |
| DWD | `dwd_air_quality` | ORC + SNAPPY | `dt`（日） | 类型收敛、列存压缩；**保留空值**与 `is_imputed/is_suspect` 标记 |
| DWS | `dws_city_month_indicator` | ORC | `year` | 城市×月×指标 的均值/极值/样本量 |
| DWS | `dws_city_day_aqi` | ORC | `dt` | 城市×日 AQI/等级/首要污染物 |

**分区键为什么选日期**：所有查询都带时间范围（"近 7 天""某月""某年"），按日分区后 `WHERE dt='2024-03-01'` 只扫一个目录，扫描量从全表降到 1/365。

**为什么 ODS 用 TEXTFILE、DWD 用 ORC**：ODS 要保证"原样可追溯"，文本最直白；DWD 面向分析，ORC 列存 + SNAPPY 压缩，同量级查询的 IO 明显更低。

建表与写入：[`hive/01_ods_ddl.sql`](hive/01_ods_ddl.sql)、[`hive/02_dwd_ddl.sql`](hive/02_dwd_ddl.sql)、[`hive/03_dws_ddl.sql`](hive/03_dws_ddl.sql)；校验查询：[`hive/04_verify.sql`](hive/04_verify.sql)。

---

## 3. 运行步骤

### 3.1 MySQL（结果库）

```bash
# 1) 确认已清洗出 parquet
python src/preprocessing/clean.py --year 2024

# 2) 建库建表 + 批量导入（默认 2024 年 1-3 月）
python src/storage/load_to_mysql.py --months 1-3

# 3) 校验
mysql -uroot -p -e "SELECT COUNT(*) FROM air_quality.fact_air_quality;"
```

脚本行为：
- 自动执行 `schema.sql`（`CREATE TABLE IF NOT EXISTS`，可重复运行）
- 维度表用 `INSERT IGNORE` / `ON DUPLICATE KEY UPDATE`，不会重复插入
- 事实表默认 `TRUNCATE` 后重灌，保证**可重复执行**（加 `--keep-data` 改为追加）
- 用 `LOAD DATA LOCAL INFILE` 批量导入，之后再建索引（边导入边建索引会慢一个数量级）

### 3.2 Hive（数仓）

**前置**：Docker Desktop 已启动；MySQL 里按下面的 SQL 建好 metastore 库和账号（只需做一次）：

`sql
CREATE DATABASE IF NOT EXISTS hive_metastore DEFAULT CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'hive'@'%' IDENTIFIED BY 'hive123';
GRANT ALL PRIVILEGES ON hive_metastore.* TO 'hive'@'%';
FLUSH PRIVILEGES;
`

> 为什么用 MySQL 存 metastore：容器自带的 Derby 是嵌入式库，容器一删表定义就没了，
> 下次演示得重新建表灌数；放 MySQL 后表结构持久，容器重建后 SHOW TABLES 立刻能看到。
> 数据文件仍在 /data/hive/warehouse，MySQL 只负责记目录。

```bash
# 0) 把清洗结果拆成按日分区的 CSV，并生成 LOAD 语句（一次性，约 1 分钟）
python src/storage/export_hive_ods.py --year 2024 --months 1-3

# 2) 一条命令跑完整条数仓链路（建 ODS → 加载 91 个分区 → DWD → DWS → 校验）
powershell -ExecutionPolicy Bypass -File src/storage/hive/run_hive.ps1
```

`run_hive.ps1` 内部等价于：

```bash
docker run --rm --user root --entrypoint bash \
  -v D:/bigdata/air-quality-prediction/data/hive:/data/hive \
  -v D:/bigdata/air-quality-prediction/src/storage/hive:/sql \
  apache/hive:3.1.3 -c "bash /sql/run_all.sh"
```

跑完日志在 `docs/hive_运行日志.txt`，报告截图直接从这个日志/终端窗口取。

**为什么不用常驻 HiveServer2**：这个镜像的 HS2 首次启动要 2~4 分钟，在 Windows 上还容易卡在会话初始化；答辩演示只需要跑几条 SQL，一次性容器更快也更可控。数据与仓库目录都挂在 `data/hive`，容器删了不丢。

**两个必须踩过的坑**（写进报告是加分项）：

| 现象 | 原因 | 解决 |
|---|---|---|
| HS2/CLI 报 `The dir ... should be writable` | 自己用 `hive.exec.scratchdir` 指到了非 777 目录 | 不要覆盖 scratch 配置，用镜像默认的 `/tmp/hive` |
| `MapRedTask return code 2`，且不给堆栈 | 91 个**动态分区** INSERT 时，每个 mapper 同时缓冲上百个分区文件，千万行下直接 OOM | DWD 改为**逐分区静态 INSERT**（`run_all.sh` 的做法）；并 `export HADOOP_CLIENT_OPTS=-Xmx3G` |
## 4. 环境取舍说明（写进报告第 4 章）

### 4.1 现状：单机 Docker vs 三节点集群

课程鼓励使用 Hadoop/Hive/Spark。本项目 Hadoop 与 Hive 运行在**单机 Docker** 中：

| 项 | 集群方案（文章②） | 本项目 | 影响 |
|---|---|---|---|
| HDFS | master + 2 slave，副本数 2 | 单机本地文件系统 | 无副本容错、无跨节点并行 IO |
| Hive | metastore 在 MySQL，仓库在 HDFS | metastore 在 MySQL（一致），仓库在本地 FS | 元数据管理方式一致，仅数据存放位置不同 |
| YARN | ResourceManager + NodeManager | 无 | 无资源队列调度 |
| 分区/列存/分层 | 有 | **有**（设计与代码完全一致） | 数仓建模能力不打折 |

**取舍理由**（答辩口径）：
1. 课程环境为单台 Windows 笔记本，三节点集群需 16G 内存同时跑 3 台虚拟机，本机无法保证；
2. 课程明确允许"因环境限制使用替代方案，但须说明取舍理由"；
3. 数仓**设计**（ODS/DWD/DWS 分层、分区、ORC 列存、外部表）与集群方案完全一致，切换到集群只需修改 DDL 中的 `LOCATION` 并重新 `LOAD DATA`，代码零改动。

### 4.2 升级到真正 HDFS 的路径

若答辩需要演示 HDFS，把 `01_ods_ddl.sql` 的 `LOCATION` 改为：

```sql
LOCATION 'hdfs://master:9000/warehouse/air_quality/ods'
```

并先用 `hdfs dfs -put` 把 `data/hive/ods/*` 上传到对应目录即可，其余 SQL 不变。

---

## 5. 常见坑

| 现象 | 原因 | 处理 |
|---|---|---|
| `LOAD DATA LOCAL` 报 "not allowed" | MySQL 服务端 `local_infile=OFF` | `SET GLOBAL local_infile=1;`（脚本已自动尝试） |
| Hive 建表报 `Permission denied` | 仓库目录 `/user/hive/warehouse` 无写权限 | `hdfs dfs -mkdir -p /user/hive/warehouse && hdfs dfs -chmod -R 777 /user/hive/warehouse` |
| `LOAD DATA` 后表里多一行表头 | 分区文件带表头 | 表已设 `skip.header.line.count=1`，若改用自定义表需同步设置 |
| 动态分区插入报错 | 默认 strict 模式 | `SET hive.exec.dynamic.partition.mode=nonstrict;`（脚本已设） |
| 中文城市名乱码 | CSV 编码 / Hive 默认编码 | CSV 统一 UTF-8，建表指定 `CHARACTER SET utf8mb4`（MySQL 侧） |
| ClassNotFoundException: com.mysql.cj.jdbc.Driver | 容器里没挂 JDBC 驱动 | 按 src/storage/hive/run_hive.ps1 的做法把 mysql-connector-j-8.4.0.jar 挂到 /opt/hive/lib/ |
| schematool 报 Access denied | MySQL 账号没建或没授权 | 按 3.2 节 SQL 建 hive@% 并授权 hive_metastore.* |
| 容器重建后 SHOW TABLES 为空 | metastore 还是 Derby（容器内嵌） | 确认用 conf/hive-site.xml 的 MySQL 配置，schematool -dbType mysql -info 能连通 |
