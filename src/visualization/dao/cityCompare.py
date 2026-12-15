# -*- coding: utf-8 -*-
"""
城市对比页取数 —— 星型模型版
================================================================
环节二星型演示表：star_dim_city / star_dim_date / star_fact_air
一行事实 = 城市 × 指标 × 日（346 万行），走 (city_id, indicator, date_key) 组合索引。

对外返回结构与原 cityCompare.py 完全一致：
  getDataDay   -> (aqi, co, no2, o3, pm2_5, pm10, so2, date_value)
  getDataMonth -> (avg_aqi, avg_co, ..., year, month)
  getDataBar   -> entity 对象，字段 best/better/mild/middle/severe/serious
"""
from calculate.entity import entity
from Public import jdbc

# 指标顺序必须与 mainService.CityCompare.colName 一致
_PIVOT = """
    MAX(CASE WHEN f.indicator='aqi'   THEN f.value END) AS aqi,
    MAX(CASE WHEN f.indicator='co'    THEN f.value END) AS co,
    MAX(CASE WHEN f.indicator='no2'   THEN f.value END) AS no2,
    MAX(CASE WHEN f.indicator='o3'    THEN f.value END) AS o3,
    MAX(CASE WHEN f.indicator='pm2_5' THEN f.value END) AS pm2_5,
    MAX(CASE WHEN f.indicator='pm10'  THEN f.value END) AS pm10,
    MAX(CASE WHEN f.indicator='so2'   THEN f.value END) AS so2
"""

_JOIN = """
    FROM air_quality.star_fact_air f
    JOIN air_quality.star_dim_city c ON f.city_id = c.city_id
    JOIN air_quality.star_dim_date d ON f.date_key = d.date_key
"""


def getDataMonth(city, date1, date2):
    """按月聚合：返回 7 项月均 + year + month，保持原列序。"""
    sql = f"""
        SELECT
            ROUND(AVG(CASE WHEN f.indicator='aqi'   THEN f.value END), 4) AS avg_aqi,
            ROUND(AVG(CASE WHEN f.indicator='co'    THEN f.value END), 4) AS avg_co,
            ROUND(AVG(CASE WHEN f.indicator='no2'   THEN f.value END), 4) AS avg_no2,
            ROUND(AVG(CASE WHEN f.indicator='o3'    THEN f.value END), 4) AS avg_o3,
            ROUND(AVG(CASE WHEN f.indicator='pm2_5' THEN f.value END), 4) AS avg_pm2_5,
            ROUND(AVG(CASE WHEN f.indicator='pm10'  THEN f.value END), 4) AS avg_pm10,
            ROUND(AVG(CASE WHEN f.indicator='so2'   THEN f.value END), 4) AS avg_so2,
            d.year, d.month
        {_JOIN}
        WHERE c.city_name = %s AND d.date_value BETWEEN %s AND %s
        GROUP BY d.year, d.month
        ORDER BY d.year, d.month
    """
    return jdbc.selectList(None, sql, city, date1, date2)


def getDataDay(city, date1, date2):
    """日级序列：返回 7 项日值 + 日期，保持原列序。"""
    sql = f"""
        SELECT {_PIVOT}, d.date_value
        {_JOIN}
        WHERE c.city_name = %s AND d.date_value BETWEEN %s AND %s
        GROUP BY d.date_value
        ORDER BY d.date_value
    """
    return jdbc.selectList(None, sql, city, date1, date2)


def getDataBar(city, date1, date2):
    """AQI 等级分布：基于日级 AQI 事实行计数。"""
    sql = f"""
        SELECT
            SUM(CASE WHEN aqi <= 50 THEN 1 ELSE 0 END) AS best,
            SUM(CASE WHEN 50 < aqi AND aqi <= 100 THEN 1 ELSE 0 END) AS better,
            SUM(CASE WHEN 100 < aqi AND aqi < 150 THEN 1 ELSE 0 END) AS mild,
            SUM(CASE WHEN 150 <= aqi AND aqi <= 200 THEN 1 ELSE 0 END) AS middle,
            SUM(CASE WHEN 200 < aqi AND aqi <= 300 THEN 1 ELSE 0 END) AS severe,
            SUM(CASE WHEN aqi > 300 THEN 1 ELSE 0 END) AS serious
        FROM (
            SELECT f.value AS aqi
            {_JOIN}
            WHERE c.city_name = %s AND d.date_value BETWEEN %s AND %s
              AND f.indicator = 'aqi' AND f.value > 0 AND f.value <= 500
        ) t
    """
    return jdbc.selectOne(entity, sql, city, date1, date2)
