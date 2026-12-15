# -*- coding: utf-8 -*-
"""
=====================================================================
环节二（SparkSQL 统计）结果入库
---------------------------------------------------------------------
数据源：src/airdata/src/results/ 下 trend / pollutant_statistics
        （Spark 输出 CSV，UTF-8 无 BOM、CRLF 换行、首行表头）
落库 2 张 stat_* 表，对应流程图「统计指标 → MySQL」，使看板/答辩可直查：
  stat_aqi_seasonal          逐年四季 AQI 对比（16 行 = 4 季 × 4 年）
  stat_pollutant_summary     六项污染物 + AQI 加权统计（74 行）
注：四季四年汇总原 stat_aqi_season_four_year（4 行）已下线（2026-12-04），
    改由 dashboardDao.season_four_year() 从 stat_aqi_seasonal 现场 GROUP BY 聚合，
    避免同一口径存两份副本导致漂移。
注：SparkSQL 另两类统计（城市年度排名 ranking、月度趋势 trend）的看板改为
    实时聚合主表（/api/dashboard/trend、/api/dashboard/cities），不再单独落库；
    原 stat_city_annual_ranking / stat_aqi_monthly_trend 已下线（2026-12-03）。
说明：K-Means 三表与预测两表另有脚本，此处只导入 SparkSQL 统计产出。
脚本可重复执行：CREATE IF NOT EXISTS + 先清空后重灌。
=====================================================================
"""
import csv
import os
import pymysql

BASE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "airdata", "src", "results",
)

# (表名, CSV 相对路径, 建表 DDL, 列名列表)
TABLES = [
    (
        "stat_aqi_seasonal",
        os.path.join(BASE, "trend", "aqi_seasonal_analysis_csv",
                     "part-00000-c972aabb-eee2-46d3-ae3f-357d4f38c2d9-c000.csv"),
        """CREATE TABLE IF NOT EXISTS stat_aqi_seasonal (
             id                  INT      NOT NULL AUTO_INCREMENT,
             `year`              SMALLINT NOT NULL COMMENT '年份',
             season_code         TINYINT  NOT NULL COMMENT '季节编码 1-4',
             season              VARCHAR(10) NOT NULL COMMENT '季节',
             avg_aqi             DOUBLE   COMMENT '当季全市均 AQI',
             min_city_month_aqi  DOUBLE   COMMENT '当季城市最低值',
             max_city_month_aqi  DOUBLE   COMMENT '当季城市最高值',
             total_records       INT      COMMENT '参与统计的记录数',
             city_count          INT      COMMENT '城市数',
             months_count        INT      COMMENT '月份数',
             PRIMARY KEY (id), KEY (`year`)
           ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='SparkSQL 逐年四季 AQI 对比'""",
        ["year", "season_code", "season", "avg_aqi", "min_city_month_aqi",
         "max_city_month_aqi", "total_records", "city_count", "months_count"],
    ),
    (
        "stat_pollutant_summary",
        os.path.join(BASE, "pollutant_statistics", "pollutant_statistics_csv",
                     "part-00000-4bb02113-d681-4d7c-9ef6-2e13d7a1f832-c000.csv"),
        """CREATE TABLE IF NOT EXISTS stat_pollutant_summary (
             id                   INT      NOT NULL AUTO_INCREMENT,
             scope                VARCHAR(20) NOT NULL COMMENT '统计范围（四年总体/逐年）',
             `year`               VARCHAR(20) NOT NULL COMMENT '年份或区间',
             `indicator`          VARCHAR(20) NOT NULL COMMENT '指标（AQI/六项污染物）',
             city_count           INT      COMMENT '城市数',
             city_month_count     INT      COMMENT '城市月数',
             total_records        BIGINT   COMMENT '记录数',
             weighted_avg         DOUBLE   COMMENT '加权均值',
             min_value            DOUBLE   COMMENT '最小值',
             max_value            DOUBLE   COMMENT '最大值',
             stddev_value         DOUBLE   COMMENT '标准差',
             imputed_count        INT      COMMENT '插补条数',
             suspect_count        INT      COMMENT '可疑值条数',
             imputed_rate_percent DOUBLE   COMMENT '插补率%',
             suspect_rate_percent DOUBLE   COMMENT '可疑率%',
             PRIMARY KEY (id), KEY (`indicator`)
           ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='SparkSQL 六项污染物+AQI 加权统计'""",
        ["scope", "year", "indicator", "city_count", "city_month_count",
         "total_records", "weighted_avg", "min_value", "max_value",
         "stddev_value", "imputed_count", "suspect_count",
         "imputed_rate_percent", "suspect_rate_percent"],
    ),
]


def quote(cols):
    return ", ".join("`%s`" % c for c in cols)


def main():
    conn = pymysql.connect(host="localhost", user="root", password="",
                           database="air_quality", charset="utf8mb4")
    cur = conn.cursor()
    for name, path, ddl, cols in TABLES:
        cur.execute(ddl)
        cur.execute("DELETE FROM `%s`" % name)  # 清空重灌，保证可重复执行
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            rows = [[r[c] for c in cols] for r in reader]
        placeholders = ", ".join(["%s"] * len(cols))
        sql = "INSERT INTO `%s` (%s) VALUES (%s)" % (name, quote(cols), placeholders)
        cur.executemany(sql, rows)
        conn.commit()
        cur.execute("SELECT COUNT(*) FROM `%s`" % name)
        print("%-30s %5d rows" % (name, cur.fetchone()[0]))
    cur.close()
    conn.close()
    print("done.")


if __name__ == "__main__":
    main()
