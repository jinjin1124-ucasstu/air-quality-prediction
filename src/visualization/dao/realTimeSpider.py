"""实时空气质量 / 天气数据源：和风天气 QWeather。

对外仍保留原来的两个函数：
    spiderWeather(city) -> {"data": {...}}    天气（供今日页图表使用）
    spider(city)        -> 实时 AQI + 污染物 + 监测点行

历史上的 aqistudy 逆向接口已移除，页面不再依赖 PyExecJS / Quality-1.0.0.js。
"""

from dao.cnemc import cnemc_client
from dao.qweather import QWeatherError, qweather_client
from config.settings import settings


def _to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value, default=0):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def _short_time(value):
    if not value:
        return "—"
    return str(value)[:16].replace("T", " ")


def _quality(aqi, category=None):
    if category:
        return category
    if aqi <= 50:
        return "优"
    if aqi <= 100:
        return "良"
    if aqi <= 150:
        return "轻度污染"
    if aqi <= 200:
        return "中度污染"
    if aqi <= 300:
        return "重度污染"
    return "严重污染"


def _primary_pollutant(value):
    text = (value or "").strip()
    if text.upper() in ("", "NA", "N/A", "NONE", "无", "-", "—"):
        return None
    return text


def _build_weather(location, now, daily):
    """把 QWeather 的 now/7d 映射成 today.js 期望的旧结构。"""
    daily_rows = []
    for item in daily or []:
        daily_rows.append({
            "date": item.get("fxDate") or "",
            "high": _to_int(item.get("tempMax"), 0),
            "low": _to_int(item.get("tempMin"), 0),
            "dayText": item.get("textDay") or "",
            "nightText": item.get("textNight") or "",
            "dayWindDirection": item.get("windDirDay") or "",
            "dayWindScale": item.get("windScaleDay") or "",
        })
    return {
        "location": {
            "name": location.get("name") or "",
            "longitude": _to_float(location.get("lon")),
            "latitude": _to_float(location.get("lat")),
            "id": location.get("id") or "",
        },
        "now": {
            "obsTime": now.get("obsTime") or "",
            "temp": _to_int(now.get("temp"), 0),
            "text": now.get("text") or "",
            "windDir": now.get("windDir") or "",
            "windScale": now.get("windScale") or "",
            "humidity": _to_int(now.get("humidity"), 0),
        },
        "daily": daily_rows,
    }


def spiderWeather(city=None):
    """天气接口：保持原有返回结构 {"data": {location, daily, ...}}。"""
    city = city or settings.qweather_default_city or "北京"
    location = qweather_client.lookup_city(city)
    location_id = location.get("id") or city
    now = qweather_client.weather_now(location_id)
    daily = qweather_client.weather_daily(location_id, 7)
    return {"data": _build_weather(location, now, daily)}


def spider(city, with_stations=True):
    """实时空气质量：返回今日页和直辖市页面共用的字段结构。

    with_stations=False 时跳过 CNEMC，供只需要城市级 AQI 的 /chinaCity 使用。
    """
    city = (city or settings.qweather_default_city or "北京").strip()
    print("请求和风天气：{}".format(city))

    location = qweather_client.lookup_city(city)
    location_id = location.get("id") or city
    latitude = _to_float(location.get("lat"))
    longitude = _to_float(location.get("lon"))
    # 新版空气质量接口按经纬度查询，旧版 /v7/air/now 已废弃。
    air = qweather_client.air_now(latitude, longitude)

    # 空气质量可用、天气接口暂时失败时，仍然展示实时 AQI，不整页回退。
    try:
        now = qweather_client.weather_now(location_id)
        daily = qweather_client.weather_daily(location_id, 7)
    except QWeatherError as exc:
        print("和风天气天气接口不可用：", exc)
        now, daily = {}, []

    aqi = _to_int(air.get("aqi"), 0)
    quality = _quality(aqi, air.get("category"))
    pm2_5 = _to_int(air.get("pm2p5"), 0)
    pm10 = _to_int(air.get("pm10"), 0)
    co = _to_float(air.get("co"), 0.0)
    no2 = _to_int(air.get("no2"), 0)
    o3 = _to_int(air.get("o3"), 0)
    so2 = _to_int(air.get("so2"), 0)
    primary = _primary_pollutant(air.get("primary"))
    pub_time = _short_time(
        air.get("pubTime") or now.get("updateTime") or now.get("obsTime")
    )

    place = location.get("name") or city
    city_row = {
        "pointname": "{}（城市均值）".format(place),
        "region": place,
        "aqi": aqi,
        "quality": quality,
        "pm2_5": pm2_5,
        "pm10": pm10,
        "co": co,
        "no2": no2,
        "o3": o3,
        "so2": so2,
        "primary_pollutant": primary,
        "latitude": latitude,
        "longitude": longitude,
        "time": pub_time,
    }

    # 和风天气只有城市级 AQI；站点明细由 CNEMC 补齐。
    # 失败时保持原来的城市均值口径，页面不会因为第三方站点接口不可用而报错。
    station_rows = []
    if with_stations:
        try:
            station_rows = cnemc_client.stations(city)
        except Exception as exc:
            print("CNEMC 站点数据不可用，使用城市均值：", exc)
            station_rows = []
    source = "和风天气"
    station_source = "中国环境监测总站" if station_rows else None

    temp = _to_int(now.get("temp"), 0)
    wind = "{}{}".format(now.get("windDir") or "", now.get("windScale") or "")
    wind = "{}级".format(wind) if wind else "—"

    radar = {
        "co": co,
        "o3": o3,
        "no2": no2,
        "so2": so2,
        "pm2_5": pm2_5,
        "pm10": pm10,
        "aqi": aqi,
    }

    return {
        # rows 保留城市级数据，供 /chinaCity 直辖市统计和地图着色使用；
        # station_rows 才是今日页的站点级明细。
        "rows": [city_row],
        "station_rows": station_rows,
        "station_count": len(station_rows),
        "city": place,
        "time": pub_time,
        "temp": temp,
        "rain": now.get("text") or "—",
        "wd": wind,
        "quality": quality,
        "aqi": aqi,
        "radar": radar,
        "source": source,
        "station_source": station_source,
        "data": _build_weather(location, now, daily),
    }
