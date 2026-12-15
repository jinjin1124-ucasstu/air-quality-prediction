-- =====================================================================
-- 环节二：Hive 数仓 —— DWD 层（明细层）建表
-- ---------------------------------------------------------------------
-- 注意：本文件只建表。数据写入由 src/storage/hive/run_all.sh 按分区逐个执行，
--       原因是 91 个日分区做**动态分区** INSERT 时，每个 mapper 要同时缓冲
--       上百个分区文件，千万行数据下会直接 OOM（现象是 MapRedTask return code 2，
--       且不打印堆栈）。逐分区静态写入虽然慢一些，但内存恒定、失败可单独重跑。
--
-- 本层职责：
--   · 过滤空值、负值（与环节一脚本互为校验的兜底）
--   · hour 收敛到 0-23
--   · 存储格式由 TEXTFILE 升级为 ORC + SNAPPY：列式 + 压缩，
--     同量级查询扫描量比 TEXTFILE 少一个数量级
-- =====================================================================

USE air_quality;

CREATE TABLE IF NOT EXISTS dwd_air_quality (
  city      STRING  COMMENT '城市名称',
  indicator STRING  COMMENT '指标名',
  hour      TINYINT COMMENT '小时 0-23',
  value      DOUBLE  COMMENT '指标值；空值保留（不删除，便于追溯缺失）',
  is_imputed TINYINT COMMENT '1=插值补出',
  is_suspect TINYINT COMMENT '1=超上限/负值，待核查'
)
COMMENT 'DWD 明细层：清洗后的逐小时明细，ORC 列式存储，按日分区'
PARTITIONED BY (dt STRING COMMENT '日期分区 YYYY-MM-DD')
STORED AS ORC
LOCATION '/data/hive/warehouse/dwd/air_quality'
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

-- ---------------------------------------------------------------------
-- 单分区写入的写法（run_all.sh 会按日期循环生成同样的语句）：
--
-- INSERT OVERWRITE TABLE dwd_air_quality PARTITION (dt='2024-01-01')
-- SELECT city, indicator, hour, value
-- FROM ods_air_quality
-- WHERE dt = '2024-01-01'
--   AND (value IS NULL OR value >= 0)   -- 空值保留，不删除
--   AND hour BETWEEN 0 AND 23
--   AND city IS NOT NULL AND city <> '';
--
-- 若改到真正的 Hadoop 集群（有 YARN、内存充足），可以换回动态分区一次写完：
--
-- SET hive.exec.dynamic.partition = true;
-- SET hive.exec.dynamic.partition.mode = nonstrict;
-- INSERT OVERWRITE TABLE dwd_air_quality PARTITION (dt)
-- SELECT city, indicator, hour, value, dt FROM ods_air_quality
-- WHERE value IS NOT NULL AND value >= 0 AND hour BETWEEN 0 AND 23;
-- ---------------------------------------------------------------------
