from dao.chinaMapDao import *
from dao.cityCompare import *
from dao.realTimeSpider import *
from dao.chinaCityDao import *
from Public import chinese_to_pinyin, getAllCity, jdbc
from config.settings import settings
import json
import redis
import time

redis_client = redis.Redis(host=settings.redis_host, port=settings.redis_port,
                           db=settings.redis_db, password=settings.redis_password)

# 直辖市/特别行政区没有“省内城市”数据，旧实现依赖 aqistudy 实时接口。
# 接口不可用时退化为数据库快照，保证页面始终可打开。
MUNICIPALITIES = ("上海", "香港", "澳门", "重庆", "北京", "天津")


CACHE_TTL = 600
# 输出结构变化时递增，避免旧缓存继续被读取。
CACHE_VERSION = "v3"


def save_redis(key, data_jdbc):
    # 将整个数组转换为JSON字符串并存储到Redis中
    json_data = json.dumps(data_jdbc)
    # 设置过期时间，避免数据更新后旧结果永久驻留。
    redis_client.setex(key, CACHE_TTL, json_data)


def _data_version():
    """用城市表最新日期作为缓存版本号，导入新数据后自动失效。"""
    try:
        row = jdbc.selectOne(None, "SELECT MAX(time) FROM city_quality_data_22_26")
        return str(row[0]) if row and row[0] is not None else "0"
    except Exception as exc:
        print("读取数据版本失败：", exc)
        return "0"


def _cache_get(key):
    try:
        data = redis_client.get(key)
        return json.loads(data) if data else None
    except Exception as exc:
        # Redis 不可用时直接查库，页面仍能打开。
        print("Redis 读取失败，改为直接查询数据库：", exc)
        return None


def _cache_set(key, data):
    try:
        save_redis(key, data)
    except Exception as exc:
        print("Redis 写入失败：", exc)


def _json_int(value):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _json_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def aqi_quality(aqi):
    """按 HJ 633-2012 把 AQI 数值转换为等级文字。"""
    try:
        value = int(aqi)
    except (TypeError, ValueError):
        return "—"
    if value <= 50:
        return "优"
    if value <= 100:
        return "良"
    if value <= 150:
        return "轻度污染"
    if value <= 200:
        return "中度污染"
    if value <= 300:
        return "重度污染"
    return "严重污染"


def _city_latest_date():
    """城市历史表最后一个有效日期（旧快照表 city_quality_data_all 已删除）。"""
    row = jdbc.selectOne(
        None,
        "SELECT time FROM city_quality_data_22_26 "
        "WHERE aqi > 0 AND aqi <= 500 ORDER BY time DESC LIMIT 1")
    return row[0] if row else None


def get_snapshot_city(city):
    """取城市历史表最新一天该城市的记录，rank 为当日 AQI 名次（现算）。

    返回 12 元组：place, latitude, longitude, aqi, co, no2, o3,
    pm2_5, pm10, so2, pollutant, rank，与旧快照表字段顺序一致。
    """
    latest = _city_latest_date()
    if latest is None:
        return None
    sql = ("SELECT cityName, latitude, longitude, aqi, co, no2, o3, pm2_5, pm10, so2, "
           "primary_pollutant, "
           "(SELECT COUNT(*) + 1 FROM city_quality_data_22_26 b "
           " WHERE b.time=a.time AND b.aqi > a.aqi) AS `rank` "
           "FROM city_quality_data_22_26 a "
           "WHERE time=%s AND cityName=%s AND aqi > 0 AND aqi <= 500 LIMIT 1")
    return jdbc.selectOne(None, sql, latest, city)


def get_snapshot_province(name):
    """从城市历史表最新一天聚合省份（直辖市）汇总行。

    statu_quality_data_all 快照表已删除；返回 10 元组
    place, aqi, co, no2, o3, pm2_5, pm10, so2, pollutant, rank，
    字段顺序与旧快照表一致，rank 为当日各省 AQI 升序名次。
    """
    latest = _city_latest_date()
    if latest is None:
        return None
    rows = jdbc.selectList(
        None,
        "SELECT cityName, cityId, aqi, co, no2, o3, pm2_5, pm10, so2, "
        "primary_pollutant FROM city_quality_data_22_26 "
        "WHERE time=%s AND aqi > 0 AND aqi <= 500", latest)
    if not rows:
        return None
    by_province = {}
    for row in rows:
        province = province_of(row[0], row[1])
        if province:
            by_province.setdefault(province, []).append(row)

    def _avg(idx, items):
        values = [float(r[idx]) for r in items if r[idx] is not None]
        return round(sum(values) / len(values), 1) if values else None

    ordered = sorted(by_province,
                     key=lambda p: _avg(2, by_province[p]) or 10 ** 9)
    rank = ordered.index(name) + 1 if name in ordered else None
    items = by_province.get(name)
    if not items:
        return None
    # 首要污染物取该省当日 AQI 最高城市的主导污染物。
    top = max(items, key=lambda r: r[2] if r[2] is not None else -1)
    return (name, _avg(2, items), _avg(3, items), _avg(4, items),
            _avg(5, items), _avg(6, items), _avg(7, items), _avg(8, items),
            top[9] or "—", rank)


def get_latest_city_snapshot(city):
    """按城市名（可带“市”后缀差异）读取最新一天的城市记录。"""
    row = get_snapshot_city(city)
    if row is not None:
        return row
    latest = _city_latest_date()
    if latest is None:
        return None
    name = city
    if name.endswith("市"):
        name = name[:-1]
    sql = ("SELECT cityName, latitude, longitude, aqi, co, no2, o3, pm2_5, pm10, so2, "
           "primary_pollutant, "
           "(SELECT COUNT(*) + 1 FROM city_quality_data_22_26 b "
           " WHERE b.time=a.time AND b.aqi > a.aqi) AS `rank` "
           "FROM city_quality_data_22_26 a "
           "WHERE time=%s AND cityName LIKE %s AND aqi > 0 AND aqi <= 500 LIMIT 1")
    return jdbc.selectOne(None, sql, latest, name + "%")


class ChinaMap:
    def getChinaMap(self):
        version = _data_version()
        key = "chinaMap:%s:text:%s" % (CACHE_VERSION, version)
        data = _cache_get(key)
        if data is None:
            overall = getOverall()  # 综合数据
            rankData = []  # 获取排名
            for rank in getRank():
                rankData.append({
                    "aqi": round(rank.aqi),
                    "place": rank.place,
                    "rank": rank.rank
                })
            years = getYears()
            data = {
                "rank": rankData,
                "overall": overall,
                "years": years,
                "default_year": getLatestYear(),
                "latest_date": version,
            }
            _cache_set(key, data)
        return data

    def ajaxChinaMap(self):
        version = _data_version()
        key = 'chinaMap:%s:echarts:%s' % (CACHE_VERSION, version)
        data = _cache_get(key)
        if data is None:
            mapData, geoData = getMap()  # 获取地图数据
            yearAqi = getChinaYearAqi()  # 历年AQI排放量
            radar = getRadar()  # 雷达图
            degree = getDegree()  # 污染程度
            general = getGeneral(getLatestYear())  # 默认最新年份的 AQI 综合指标
            data = {
                "map": mapData,
                "geo": geoData,
                "aqi": yearAqi,
                "radar": radar,
                "degree": {
                    "best": int(degree.best or 0),
                    "better": int(degree.better or 0),
                    "mild": int(degree.mild or 0),
                    "middle": int(degree.middle or 0),
                    "severe": int(degree.severe or 0),
                    "serious": int(degree.serious or 0)
                },
                "general": general
            }
            _cache_set(key, data)
        return data

    def getAqi(self, year):
        key = 'chinaMap:%s:year:%s:%s' % (CACHE_VERSION, _data_version(), year)
        data = _cache_get(key)
        if data is None:
            data = {"general": getGeneral(year)}
            _cache_set(key, data)
        return data


class CityCompare:

    def __init__(self):
        self.colName = ["aqi", "co", "no2", "o3", "pm2_5", "pm10", "so2"]

    def selectNum(self, dictData, city, datas):
        for data in datas:
            for index, col in enumerate(self.colName):
                if col == "co":
                    dictData[city][col].append(round(data[index], 1))
                else:
                    dictData[city][col].append(round(data[index]))
        return dictData

    def getCityLine(self, city1, city2, date1, date2, dataType="DAY"):
        dictData = {
            city1: {"aqi": [], "co": [], "no2": [], "o3": [], "pm2_5": [], "pm10": [], "so2": [], "class": None},
            city2: {"aqi": [], "co": [], "no2": [], "o3": [], "pm2_5": [], "pm10": [], "so2": [], "class": None},
            "x_list": []
        }
        if dataType == "MONTH":
            data1 = getDataMonth(city1, date1, date2)
            data2 = getDataMonth(city2, date1, date2)
            dictData = self.selectNum(dictData, city1, data1)
            dictData = self.selectNum(dictData, city2, data2)
            for data in data2:
                dictData["x_list"].append(
                    str(data[-2]) + ("-0" if data[-1] < 10 else "-") + str(data[-1]))  # 2020-09-01
            # dictData["x_list"] = ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月']
        else:
            data1 = getDataDay(city1, date1, date2)
            data2 = getDataDay(city2, date1, date2)
            dictData = self.selectNum(dictData, city1, data1)
            for data in data2:
                dictData["x_list"].append(str(data[-1])[5:])
            dictData = self.selectNum(dictData, city2, data2)
        classData1 = getDataBar(city1, date1, date2)
        classData2 = getDataBar(city2, date1, date2)
        dictData[city1]["class"] = [classData1.best, classData1.better, classData1.mild, classData1.middle,
                                    classData1.severe, classData1.serious]
        dictData[city2]["class"] = [classData2.best, classData2.better, classData2.mild, classData2.middle,
                                    classData2.severe, classData2.serious]
        return dictData


class TodayInfo:

    def getInfo(self, city=None):
        city = (city or settings.qweather_default_city or "北京").strip()
        try:
            # spider() 内部同时取实时空气质量、实况天气和 7 天预报，
            # 结果都来自和风天气，避免同一页面请求两次不同数据源。
            return spider(city)
        except Exception as exc:
            print("和风天气实时接口不可用，使用数据库快照：", exc)

        weather = None
        try:
            weather = spiderWeather(city).get("data")
        except Exception as weather_exc:
            print("天气接口不可用：", weather_exc)
        return self.getLocalInfo(weather, city)

    def getLocalInfo(self, weather, city):
        """实时接口失败时的本地兜底数据，字段与 today.html / today.js 保持一致。"""
        row = get_latest_city_snapshot(city)
        if row is None:
            row = get_latest_city_snapshot("北京")
            city = row[0] if row is not None else city

        if row is None:
            # 数据库也没有对应城市：仍然返回完整结构，避免模板 500。
            return {
                "city": city, "time": "—", "temp": "—", "rain": "—", "wd": "—",
                "quality": "—", "aqi": 0, "rows": [],
                "station_rows": [], "station_count": 0, "station_source": None,
                "source": "数据库快照",
                "data": weather or {"location": {"name": city}, "daily": []},
            }

        place, latitude, longitude, aqi, co, no2, o3, pm2_5, pm10, so2, pollutant, _rank = row
        latest = jdbc.selectOne(None, "SELECT max(time) t FROM city_quality_data_22_26")
        latest_date = latest[0] if latest else "—"

        daily = (weather or {}).get("daily") or []
        today = daily[0] if daily else {}
        data = weather or {
            "location": {"name": place, "longitude": float(longitude), "latitude": float(latitude)},
            "daily": [],
        }
        if "location" in data:
            data.setdefault("location", {})["name"] = place
            data["location"].setdefault("longitude", float(longitude))
            data["location"].setdefault("latitude", float(latitude))

        rows = [{
            "pointname": place,
            "region": place,
            "aqi": int(aqi or 0),
            "quality": aqi_quality(aqi),
            "pm2_5": _json_int(pm2_5),
            "pm10": _json_int(pm10),
            "co": _json_float(co),
            "no2": _json_int(no2),
            "o3": _json_int(o3),
            "so2": _json_int(so2),
            "primary_pollutant": pollutant or None,
            "latitude": float(latitude),
            "longitude": float(longitude),
            "time": str(latest_date),
        }]
        return {
            "city": place,
            "time": str(latest_date),
            "temp": today.get("high", "—"),
            "rain": today.get("dayText", "—"),
            "wd": "{}{}".format(today.get("dayWindDirection", ""), today.get("dayWindScale", "")) or "—",
            "quality": aqi_quality(aqi),
            "aqi": int(aqi or 0),
            "source": "数据库快照",
            "rows": rows,
            "station_rows": [],
            "station_count": 0,
            "station_source": None,
            "data": data,
        }


class ChinaCity:
    def __init__(self):
        self.alldata = None
        self.alldata_city = None
        self.spider_failed_at = {}

    def getSpiderData(self, city_name):
        """实时接口可用则返回数据，否则返回 None（不抛异常）。

        失败后 5 分钟内不再重试，避免每次打开页面都等待 JS 引擎启动。
        """
        if self.alldata is not None and self.alldata_city == city_name:
            return self.alldata
        failed_at = self.spider_failed_at.get(city_name, 0)
        if time.time() - failed_at < 300:
            return None
        try:
            # 直辖市政府页只用城市级 AQI，不需要再请求 CNEMC 站点明细。
            self.alldata = spider(city_name, with_stations=False)
            self.alldata_city = city_name
            return self.alldata
        except Exception as exc:
            print("实时城市数据接口不可用，使用数据库快照：", exc)
            self.spider_failed_at[city_name] = time.time()
            self.alldata = None
            self.alldata_city = None
            return None

    def calculate(self, pollutant, dataPollutant, aqi, dataClass):
        # AQI<=50 时数据库里的 primary_pollutant 是 “—”，如果直接作为
        # 饼图分类会出现一条没有名字的黄色扇区，统一显示为可读文案。
        name = str(pollutant).strip() if pollutant is not None else ""
        if not name or name in ("—", "-", "无", "None"):
            name = "无主要污染物"
        if name in dataPollutant.keys():
            dataPollutant[name] += 1
        else:
            dataPollutant[name] = 1
        if aqi <= 50:
            dataClass["优"] += 1
        elif aqi <= 100:
            dataClass["良"] += 1
        elif aqi <= 150:
            dataClass["轻度污染"] += 1
        elif aqi <= 200:
            dataClass["中度污染"] += 1
        elif aqi <= 300:
            dataClass["重度污染"] += 1
        else:
            dataClass["严重污染"] += 1
        return dataPollutant, dataClass

    def getStatuInfo(self, statu):
        key = "chinaStatus:%s:Info:%s:%s" % (
            CACHE_VERSION, _data_version(), statu)
        data = redis_client.get(key)
        if data:
            data = json.loads(data)
        else:
            dataPollutant = {}
            dataClass = {"优": 0, "良": 0, "轻度污染": 0, "中度污染": 0, "重度污染": 0, "严重污染": 0, }
            if statu in MUNICIPALITIES:
                alldata = self.getSpiderData(statu)
                if alldata and alldata.get("rows"):
                    cityList = alldata["rows"]
                    radar = alldata['radar']
                    avgAqi = radar['aqi']
                    # 和风天气没有省级排名，用数据库最新省份快照补一个参考值；
                    # AQI 本身仍是实时值。
                    province_row = get_snapshot_province(statu)
                    rank = province_row[9] if province_row is not None else None
                    radar = {"co": radar['co'], "o3": radar['o3'], "no2": radar['no2'],
                             "so2": radar['so2'], "pm2_5": radar['pm2_5'], "pm10": radar['pm10']}
                    for city in cityList:
                        pollutant = city['primary_pollutant']
                        if pollutant is None:
                            pollutant = "无"
                        dataPollutant, dataClass = self.calculate(
                            pollutant, dataPollutant, int(city['aqi']), dataClass)
                else:
                    row = get_snapshot_province(statu)
                    if row is not None:
                        place, aqi, co, no2, o3, pm2_5, pm10, so2, pollutant, rank = row
                        if not pollutant:
                            cityRow = get_snapshot_city(statu)
                            if cityRow is not None:
                                pollutant = cityRow[10]
                        cityList = [place]
                        avgAqi = aqi
                        radar = {"co": float(co or 0), "o3": o3, "no2": no2,
                                 "so2": so2, "pm2_5": pm2_5, "pm10": pm10}
                        dataPollutant, dataClass = self.calculate(
                            pollutant or "—", dataPollutant, int(aqi or 0), dataClass)
                    else:
                        cityList = []
                        avgAqi = 0
                        rank = 0
                        radar = {"co": 0, "o3": 0, "no2": 0, "so2": 0, "pm2_5": 0, "pm10": 0}
            else:
                cityList = getAllCity(statu)
                radar, avgAqi, rank = getAvgAqi(statu)
                if radar:
                    # Decimal 不能直接嵌入 JS，统一转成 float。
                    radar = {key: float(value) if value is not None else 0
                             for key, value in radar.items()}
                for city in cityList:
                    popo = getPollutant(city)
                    if popo is None:
                        continue
                    pollutant = popo.pollutant
                    aqi = popo.aqi
                    dataPollutant, dataClass = self.calculate(pollutant, dataPollutant, aqi, dataClass)
            if not radar:
                radar = {"co": 0, "o3": 0, "no2": 0, "so2": 0, "pm2_5": 0, "pm10": 0}
            if avgAqi is None:
                avgAqi = 0
            if rank is None:
                rank = 0
            data = {
                "info": {
                    "num": len(cityList),
                    "avg": avgAqi,
                    "rank": rank,
                },
                "radar": radar,
                "radarMax": getMaxAqi(),
                "pollute": dataPollutant,
                "aqiClass": dataClass
            }
            if statu not in MUNICIPALITIES:
                save_redis(key, data)
        return data

    def getChinaCity(self, city_name):
        key = "chinaStatus:%s:chinaCity:%s:%s" % (
            CACHE_VERSION, _data_version(), city_name)
        data = redis_client.get(key)
        if data:
            data = json.loads(data)
        else:
            dataList = []
            nameList = []
            jsonData = {"map": {}, "city_name": city_name}
            if city_name in MUNICIPALITIES:
                alldata = self.getSpiderData(city_name)
                rows = (alldata or {}).get("rows") or []
                if rows:
                    rows.reverse()
                    for data in rows:
                        if data["region"] is None:
                            continue
                        if data["region"] in nameList:
                            continue
                        if data["region"] in ["延庆县", "宁河县", "荣昌县"]:
                            data["region"] = str(data["region"]).replace("县", "区")
                        nameList.append(data["region"])
                        data["place"] = data["region"]
                        data["rank"] = len(nameList)
                        if data["primary_pollutant"] is None:
                            data["pollutant"] = "—"
                        else:
                            data["pollutant"] = data["primary_pollutant"]
                        dataList.append(data)
                        jsonData["map"].update({data['region']: data['aqi']})
                    # 和风天气只提供市级实时 AQI；直辖市没有区县明细时，
                    # 用同一个实时值给全部区县着色，避免地图整块空白。
                    if len(dataList) == 1:
                        city_aqi = dataList[0].get("aqi")
                        if city_aqi is not None:
                            jsonData["map"] = {
                                district: city_aqi
                                for district in getAllCity(city_name)
                            }
                else:
                    row = get_snapshot_province(city_name)
                    if row is not None:
                        place, aqi, co, no2, o3, pm2_5, pm10, so2, pollutant, rank = row
                        if not pollutant:
                            cityRow = get_snapshot_city(city_name)
                            if cityRow is not None:
                                pollutant = cityRow[10]
                        dataList.append({
                            'aqi': aqi, 'place': place, 'pollutant': pollutant or "—", 'rank': 1,
                        })
                        # 没有区县实时数据时，用全市 AQI 给每个区县着色，避免地图整块空白。
                        jsonData["map"] = {district: aqi for district in getAllCity(city_name)}
            else:
                cityList = getAllCity(city_name)
                for city in cityList:
                    popo = getCityData(city)
                    if popo is None:
                        continue
                    dataList.append(
                        {'aqi': popo.aqi, 'place': popo.place, 'pollutant': popo.pollutant})
                    jsonData["map"].update({city: popo.aqi})
                # 榜单按省内 AQI 升序排名，而不是沿用全国城市排名。
                dataList.sort(key=lambda item: (item['aqi'] is None, item['aqi']))
                for index, item in enumerate(dataList, start=1):
                    item['rank'] = index
            data = {
                "city_name": city_name,
                "city_pinyin": chinese_to_pinyin(city_name) + ("_.js" if city_name == "山西" else ".js"),
                "jsonData": jsonData,
                "dataList": dataList
            }
            if city_name not in ["上海", "香港", "澳门", "重庆", "北京", "天津"]:
                save_redis(key, data)
        return data

    def getStatuLine(self, statu):
        key = "chinaStatus:%s:line:%s:%s" % (
            CACHE_VERSION, _data_version(), statu)
        data = _cache_get(key)
        if data is None:
            data = getYearAqi(statu)
            if statu not in MUNICIPALITIES:
                _cache_set(key, data)
        return data
