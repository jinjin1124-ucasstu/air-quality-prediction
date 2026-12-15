from pathlib import Path
from types import SimpleNamespace
import json
import os

from calculate.entity import entity
from dao.dashboardDao import get_connection
from service.cache import TTLCache
from service.region import province_of
from Public import jdbc

# 有效 AQI 范围，与看板其它页面保持一致
VALID_AQI = "aqi > 0 AND aqi <= 500"

# 年度省份均值要扫全年 66 万行，实测约 8 秒；结果按年份固定不变，
# 先在进程内缓存供全国页、省份页、历年柱图共用；再落盘一份，
# 重启进程后不必重算（用主表“最新日期+行数”做指纹，灌新数据会自动失效）。
_year_province_cache = TTLCache(ttl_seconds=3600, max_size=4)
_YEAR_CACHE_FILE = Path(__file__).resolve().parent.parent / ".cache" / "year_province.json"


def _data_fingerprint():
    """主表指纹：最新日期 + 总行数，用来判断磁盘缓存是否过期。"""
    row = jdbc.selectOne(
        None, "SELECT MAX(time) d, COUNT(*) n FROM city_quality_data_22_26")
    if not row:
        return None
    return "%s|%s" % (row[0], row[1])


def _load_disk_cache(fingerprint):
    try:
        with _YEAR_CACHE_FILE.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        if payload.get("fingerprint") != fingerprint:
            return None
        return {int(year): {province: float(value)
                            for province, value in provinces.items()}
                for year, provinces in payload["data"].items()}
    except Exception:
        # 文件缺失、损坏、格式变更都当作没有缓存
        return None


def _save_disk_cache(fingerprint, data):
    try:
        _YEAR_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = _YEAR_CACHE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(
            {"fingerprint": fingerprint,
             "data": {str(year): provinces for year, provinces in data.items()}},
            ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, _YEAR_CACHE_FILE)
    except Exception:
        # 缓存写失败不影响主流程
        pass


def _latest_date():
    """城市历史表中最后一个有数据的日期。

    全国页需要跟随 city_quality_data_22_26 的最新日期。
    """
    # 用 time 索引倒序取第一条有效记录；MAX(time)+aqi 条件会退化为全表扫描。
    row = jdbc.selectOne(
        None,
        "SELECT time FROM city_quality_data_22_26 "
        "WHERE " + VALID_AQI + " ORDER BY time DESC LIMIT 1",
    )
    return row[0] if row else None


def _latest_city_rows(columns):
    latest = _latest_date()
    if latest is None:
        return []
    sql = ("SELECT {} FROM city_quality_data_22_26 "
           "WHERE time=%s AND " + VALID_AQI).format(columns)
    return jdbc.selectList(None, sql, latest)


# 获取统计数据
def getOverall():
    # 全部从城市历史表的最新一天聚合；快照表停留在 2024-03-01，不能再用。
    rows = _latest_city_rows("cityName, cityId, aqi")
    if rows:
        city = len({row[0] for row in rows})
        provinces = {province_of(row[0], row[1]) for row in rows}
        provinces.discard(None)
        values = [float(row[2]) for row in rows if row[2] is not None]
        aqi = int(round(sum(values) / len(values))) if values else 0
        region = len(provinces)
    else:
        # 极端情况下最新一天没有数据，退回主表全量聚合（旧快照表已删除）。
        rows_all = jdbc.selectList(
            None,
            "SELECT cityName, MAX(cityId) city_id FROM `city_quality_data_22_26` "
            "GROUP BY cityName")
        provinces = {province_of(name, cid) for name, cid in rows_all}
        provinces.discard(None)
        region = len(provinces)
        row = jdbc.selectOne(
            None,
            "SELECT count(DISTINCT cityName) c, ROUND(AVG(aqi)) aqi "
            "FROM `city_quality_data_22_26`")
        city = row.c if row is not None else 0
        aqi = int(row.aqi) if row is not None and row.aqi is not None else 0

    day = jdbc.selectOne(
        entity, "SELECT count(DISTINCT time) dayNum FROM `city_quality_data_22_26`")
    return {
        "region": region,
        "aqi": aqi,
        "city": city,
        "day": day.dayNum if day is not None else 0,
    }


def _rawYearCityRows():
    """从城市日数据聚合出年度行（year, cityName, city_id, aqi, records）。"""
    return jdbc.selectList(
        None,
        "SELECT YEAR(time) year, cityName, MAX(cityId) city_id, "
        "ROUND(AVG(aqi), 1) aqi, COUNT(*) records "
        "FROM city_quality_data_22_26 WHERE " + VALID_AQI + " "
        "GROUP BY YEAR(time), cityName ORDER BY year",
    )


def getYearProvinceAverages():
    """按年/省份计算年均 AQI，供全国页和省份页共用。

    返回 {year: {province: 年均AQI}}。直接从城市日数据现场聚合
    （原 city_year_stats 汇总缓存表已删除）。
    先按记录数把城市年均加权汇总到省份，避免各城市权重不一致。
    单次聚合约 8 秒且结果不随请求变化：进程内缓存 1 小时，同时落盘一份
    （按主表指纹校验），重启进程后也能秒开。
    """
    def load():
        fingerprint = _data_fingerprint()
        cached = _load_disk_cache(fingerprint) if fingerprint else None
        if cached:
            return cached

        rows = _rawYearCityRows()
        by_year = {}
        for row in rows:
            year, name, city_id, aqi, records = row
            if aqi is None:
                continue
            province = province_of(name, city_id)
            if not province:
                continue
            by_year.setdefault(int(year), {}).setdefault(province, []).append(
                (float(aqi), int(records or 0)))

        result = {}
        for year, provinces in by_year.items():
            result[year] = {}
            for province, values in provinces.items():
                total = sum(records for _, records in values)
                if total:
                    result[year][province] = sum(
                        aqi * records for aqi, records in values) / total
                else:
                    result[year][province] = sum(
                        aqi for aqi, _ in values) / len(values)
        if fingerprint:
            _save_disk_cache(fingerprint, result)
        return result

    value, _ = _year_province_cache.get_or_load("year_province", load)
    return value


# 历年AQI排放
def getChinaYearAqi():
    avgList = []
    maxList = []
    years = []

    # 从城市日数据按年聚合到省份，再算全国均值与阈值，
    # 避免单个城市极端值把柱状图拉爆。
    by_year = getYearProvinceAverages()
    if by_year:
        for year in sorted(by_year, reverse=True):
            values = list(by_year[year].values())
            if not values:
                continue
            avg = sum(values) / len(values)
            minimum = min(values)
            years.append(str(year))
            avgList.append(int(round(avg)))
            maxList.append(int(round(max(values) / minimum + avg))
                           if minimum else int(round(avg)))

    if not years:
        # 汇总表不存在或无法映射省份时，退回历史表按年聚合。
        sql = ("SELECT YEAR(time) year, ROUND(AVG(aqi)) avg, "
               "ROUND(MAX(aqi) / MIN(aqi) + AVG(aqi)) max "
               "FROM `city_quality_data_22_26` WHERE " + VALID_AQI + " "
               "GROUP BY YEAR(time) ORDER BY YEAR(time) DESC")
        for row in jdbc.selectList(entity, sql):
            years.append(str(row.year))
            avgList.append(int(row.avg))
            maxList.append(int(row.max))

    return {
        "years": years,
        "avg": avgList,
        "max": maxList,
    }


# 获取省份排名
def getRank():
    # 用最新一天的城市数据动态汇总到省份；不再读取停留在 2024 年的省级快照。
    rows = _latest_city_rows("cityName, cityId, aqi")
    province_values = {}
    for name, city_id, aqi in rows:
        if aqi is None:
            continue
        province = province_of(name, city_id)
        if not province:
            continue
        province_values.setdefault(province, []).append(float(aqi))

    ranked = []
    for province, values in province_values.items():
        ranked.append((province, round(sum(values) / len(values))))
    ranked.sort(key=lambda item: item[1])

    data = []
    for index, (province, aqi) in enumerate(ranked, start=1):
        data.append(SimpleNamespace(place=province, aqi=aqi, rank=index))
    return data


# 雷达图
def getRadar():
    # 最新一天的城市数据求均值，334 行即可完成；历史全表扫描需要数秒。
    sqlAvg = "SELECT avg(aqi) aqi,avg(co) co,avg(no2) no2,avg(o3) o3,avg(pm2_5) pm2_5," \
             "avg(pm10) pm10,avg(so2) so2 FROM `city_quality_data_22_26` " \
             "WHERE time=%s AND " + VALID_AQI
    latest = _latest_date()
    avgData = jdbc.selectOne(entity, sqlAvg, latest) if latest else None
    if avgData is None or any(
            getattr(avgData, key, None) is None
            for key in ("co", "no2", "o3", "pm2_5", "pm10", "so2")):
        # 最新一天缺项时退回历史全表均值。
        sqlAvg = "SELECT avg(aqi) aqi,avg(co) co,avg(no2) no2,avg(o3) o3,avg(pm2_5) pm2_5,avg(pm10) pm10," \
                 "avg(so2) so2 FROM `city_quality_data_22_26` WHERE " + VALID_AQI
        avgData = jdbc.selectOne(entity, sqlAvg)

    # 全局 jdbc 连接异常时 selectOne 会返回 None；再用独立连接查一次，
    # 避免 /get_data 因为 radar 为 None 直接 500，导致地图整块不显示。
    if avgData is None or any(
            getattr(avgData, key, None) is None
            for key in ("co", "no2", "o3", "pm2_5", "pm10", "so2")):
        avgData = _query_radar_avg_fresh(sqlAvg)

    if avgData is None:
        return {"max": [1, 30, 100, 50, 100, 20], "avg": [0, 0, 0, 0, 0, 0]}

    return {
        # "max": [round(float(avgData.co), 1), round(maxData.no2), round(maxData.o3), round(maxData.pm2_5), round(maxData.pm10),
        #         round(maxData.so2)],
        "max": [1,30,100,50,100,20],
        "avg": [round(float(avgData.co), 1), round(avgData.no2), round(avgData.o3), round(avgData.pm2_5), round(avgData.pm10),
                round(avgData.so2)]
    }


def _query_radar_avg_fresh(sql):
    """用独立连接兜底查询雷达图均值，不依赖全局 jdbc。"""
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                row = cur.fetchone()
                return SimpleNamespace(**row) if row else None
    except Exception as e:
        print(e)
        return None


# 污染测度
def getDegree():
    select_sql = '''
        SELECT 
          SUM(CASE WHEN aqi <= 50 THEN 1 ELSE 0 END) AS best,
          SUM(CASE WHEN 50 < aqi AND aqi <= 100 THEN 1 ELSE 0 END) AS better,
          SUM(CASE WHEN 100 < aqi AND aqi < 150 THEN 1 ELSE 0 END) AS mild,
          SUM(CASE WHEN 150 <= aqi AND aqi <= 200 THEN 1 ELSE 0 END) AS middle,
          SUM(CASE WHEN 200 < aqi AND aqi <= 300 THEN 1 ELSE 0 END) AS severe,
          SUM(CASE WHEN aqi > 300 THEN 1 ELSE 0 END) AS serious
        FROM `city_quality_data_22_26` '''
    latest = _latest_date()
    data = None
    if latest is not None:
        data = jdbc.selectOne(
            entity, select_sql + "WHERE time=%s AND " + VALID_AQI, latest)
    if data is None or getattr(data, "best", None) is None:
        # 最新一天没有有效数据（SUM 全为 NULL）时退回历史全表统计。
        data = jdbc.selectOne(entity, select_sql + "WHERE " + VALID_AQI)
    if data is None:
        return SimpleNamespace(best=0, better=0, mild=0, middle=0, severe=0, serious=0)
    return data


# 获取地图数据
def getMap():
    # 直接取历史表最新一天的数据（走 time 索引），这样新导入的城市会自动出现。
    latest = _latest_date()
    jdbc_data = []
    if latest is not None:
        sql = ("SELECT cityName, aqi, longitude, latitude FROM `city_quality_data_22_26` "
               "WHERE time=%s AND " + VALID_AQI +
               " AND longitude IS NOT NULL AND latitude IS NOT NULL")
        jdbc_data = jdbc.selectList(entity, sql, latest)
    if not jdbc_data:
        # 兜底：最新一天无有效坐标时，取全表最后一个有坐标的日期。
        sql = ("SELECT cityName, aqi, longitude, latitude FROM `city_quality_data_22_26` "
               "WHERE time=(SELECT MAX(time) FROM `city_quality_data_22_26` "
               "WHERE longitude IS NOT NULL AND latitude IS NOT NULL) "
               "AND longitude IS NOT NULL AND latitude IS NOT NULL")
        jdbc_data = jdbc.selectList(entity, sql)
    dictData = dict({})
    geoCoordMap = dict({})
    for date in jdbc_data:
        dictData.update({date.cityName: {"value": round(date.aqi)}})
        geoCoordMap.update({date.cityName: [float(date.longitude), float(date.latitude)]})

    return dictData, geoCoordMap


def getYears():
    """历史表覆盖的年份，降序；前端年份选择器据此动态渲染。"""
    row = jdbc.selectOne(
        None, "SELECT MIN(time) mn, MAX(time) mx FROM `city_quality_data_22_26`")
    if not row or row[0] is None or row[1] is None:
        return [2023]
    return list(range(row[1].year, row[0].year - 1, -1))


def getLatestYear():
    latest = _latest_date()
    return latest.year if latest else 2023


def getLatestDate():
    """最新可用数据日期，供页面设置默认时间范围。"""
    return _latest_date()


# 获取综合指标
def getGeneral(year):
    aqi = []
    co = []
    no2 = []
    o3 = []
    pm2_5 = []
    pm10 = []
    so2 = []
    sql = """
        SELECT Month(time) month,avg(aqi) aqi,avg(co) co,avg(no2) no2,avg(o3) o3,avg(pm2_5) pm2_5,avg(pm10) pm10,avg(so2) so2 
        FROM `city_quality_data_22_26`
        WHERE time >= %s AND time < %s AND """ + VALID_AQI + """ GROUP BY Month(time) ORDER BY Month(time);
    """
    try:
        start = int(str(year)[0:4])
    except (TypeError, ValueError):
        start = 0
    popos = jdbc.selectList(entity, sql, "%04d-01-01" % start, "%04d-01-01" % (start + 1))
    by_month = {int(popo.month): popo for popo in popos}

    def _round(value, digits=0):
        if value is None:
            return None
        return round(float(value), digits) if digits else round(float(value))

    # 固定返回 12 个位置，最新年份只有部分月份时其余月份留空，
    # 避免数组直接压缩导致月份错位。
    for month in range(1, 13):
        popo = by_month.get(month)
        if popo is None:
            aqi.append(None)
            co.append(None)
            no2.append(None)
            o3.append(None)
            pm2_5.append(None)
            pm10.append(None)
            so2.append(None)
            continue
        aqi.append(_round(popo.aqi))
        co.append(_round(popo.co, 1))
        no2.append(_round(popo.no2))
        o3.append(_round(popo.o3))
        pm2_5.append(_round(popo.pm2_5))
        pm10.append(_round(popo.pm10))
        so2.append(_round(popo.so2))

    return {
        "aqi": aqi,
        'co': co,
        'no2': no2,
        'o3': o3,
        'pm2_5': pm2_5,
        'pm10': pm10,
        'so2': so2
    }
