from collections import defaultdict
from types import SimpleNamespace

from Public import jdbc, getAllCity
from calculate.entity import entity
from dao.chinaMapDao import getYearProvinceAverages
from service.region import match_data_city, province_of

VALID_AQI = "aqi > 0 AND aqi <= 500"

def _latest_date():
    # 用 time 索引倒序取第一条有效记录；MAX(time)+aqi 条件会退化为全表扫描。
    row = jdbc.selectOne(
        None,
        "SELECT time FROM city_quality_data_22_26 "
        "WHERE " + VALID_AQI + " ORDER BY time DESC LIMIT 1")
    return row[0] if row else None

def _latest_rows():
    """最新一天的城市数据（页面展示统一数据源）。"""
    latest = _latest_date()
    if latest is None:
        return []
    sql = ("SELECT cityName, cityId, aqi, co, no2, o3, pm2_5, pm10, so2, "
           "primary_pollutant FROM city_quality_data_22_26 "
           "WHERE time=%s AND " + VALID_AQI)
    return jdbc.selectList(None, sql, latest)

def _find_city_row(city):
    rows = _latest_rows()
    if not rows:
        return None, rows
    matched = match_data_city(city, [row[0] for row in rows])
    if matched is None:
        return None, rows
    for row in rows:
        if row[0] == matched:
            return row, rows
    return None, rows

def _avg(values):
    values = [float(value) for value in values if value is not None]
    return sum(values) / len(values) if values else 0

def getCityData(city):
    row, _ = _find_city_row(city)
    if row is not None:
        # place 保留页面使用的行政区全称，保证与省份地图区域名一致。
        return SimpleNamespace(place=city, aqi=row[2],
                               pollutant=row[9], rank=0)

    # 最新一天精确匹配失败时，去掉行政后缀做前缀模糊匹配（旧快照表已删除）。
    cityFoot = ""
    if city[-1] == "市":
        city = city[:-1]
        cityFoot = "市"
    elif city[-3:] == "自治州":
        city = city[:-3]
        cityFoot = "自治州"
    latest = _latest_date()
    if latest is None:
        return None
    sql1 = ("SELECT cityName AS place, aqi, primary_pollutant AS pollutant, 0 AS `rank` "
            "FROM city_quality_data_22_26 WHERE time=%s AND cityName LIKE %s "
            "AND " + VALID_AQI + " LIMIT 1")
    popo1 = jdbc.selectOne(entity, sql1, latest, city + "%")
    if popo1 is None:
        return None
    popo1.place = popo1.place + cityFoot
    return popo1

def getAvgAqi(statu):
    """最新一天的省份均值、污染物雷达数据和全国排名。"""
    rows = _latest_rows()
    if rows:
        province_rows = [row for row in rows
                         if province_of(row[0], row[1]) == statu]
        if province_rows:
            radar = {
                "co": _avg(row[3] for row in province_rows),
                "no2": _avg(row[4] for row in province_rows),
                "o3": _avg(row[5] for row in province_rows),
                "so2": _avg(row[8] for row in province_rows),
                "pm2_5": _avg(row[6] for row in province_rows),
                "pm10": _avg(row[7] for row in province_rows),
            }
            by_province = defaultdict(list)
            for row in rows:
                province = province_of(row[0], row[1])
                if province:
                    by_province[province].append(row[2])
            province_avg = {
                province: sum(values) / len(values)
                for province, values in by_province.items() if values
            }
            ordered = sorted(province_avg, key=province_avg.get)
            rank = ordered.index(statu) + 1 if statu in ordered else None
            return radar, round(province_avg[statu]), rank

    # 最新一天没有该省份数据时返回空值，调用方会按无数据降级显示。
    return None, None, None

def getPollutant(city):
    row, _ = _find_city_row(city)
    if row is not None:
        return SimpleNamespace(place=city, aqi=row[2], pollutant=row[9])
    # 主表最新一天没有该城市时返回 None，调用方会跳过。
    return None

def getMaxAqi():
    # 雷达图轴上限沿用历史固定值。
    return {"co": 1, "o3": 100, "no2": 30, "so2": 20,
            "pm2_5": 50, "pm10": 100}


def getYearAqi(statu):
    """省份页“历年 AQI”数据，年份范围跟随城市历史表。

    返回统一长度的 years/china/statu 三个数组，全部来自城市历史表现场聚合
    （原 co2_emissions 与省级历史表 statu_quality_data_15_24 均已删除）。
    """
    by_year = getYearProvinceAverages()
    years = sorted(by_year)
    china = {}
    province = {}
    for year in years:
        values = list(by_year[year].values())
        if values:
            china[year] = sum(values) / len(values)
        if statu in by_year[year]:
            province[year] = by_year[year][statu]

    return {
        "years": ["%d年" % year for year in years],
        "china": [round(china[year]) if year in china else None for year in years],
        "statu": [round(province[year]) if year in province else None for year in years],
    }

