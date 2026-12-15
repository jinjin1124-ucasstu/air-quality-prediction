USE air_quality;

-- 创建城市、月份、污染物统计汇总表
CREATE TABLE IF NOT EXISTS dws_city_month_indicator (
    city STRING COMMENT '城市',
    indicator STRING COMMENT '污染物指标',
    record_count BIGINT COMMENT '有效记录数',
    avg_value DOUBLE COMMENT '平均值',
    min_value FLOAT COMMENT '最小值',
    max_value FLOAT COMMENT '最大值',
    stddev_value DOUBLE COMMENT '标准差',
    imputed_count BIGINT COMMENT '插补记录数',
    suspect_count BIGINT COMMENT '疑似异常记录数'
)
PARTITIONED BY (
    year STRING,
    month STRING
)
STORED AS PARQUET
LOCATION 'hdfs://localhost:9000/warehouse/air/dws/city_month_indicator';
