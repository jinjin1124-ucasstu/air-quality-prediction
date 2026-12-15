"""国家环境监测总站（CNEMC）站点级实时空气质量客户端。

和风天气只提供城市级 AQI，原项目实时页需要逐个国控站点的明细。
这里调用 CNEMC 的 GetAQIDataPublishLive 接口补齐站点表格和地图标记，
任何失败都由调用方回退到和风天气的城市均值，不影响今日页打开。
"""

import math
import threading
import time

import requests

from config.settings import settings


class CNEMCError(RuntimeError):
    """CNEMC 请求失败或返回结构不符合预期。"""


_INVALID_VALUES = {"", "NA", "N/A", "NONE", "NULL", "—", "-", "--"}


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _number(value):
    text = _text(value)
    if text.upper() in _INVALID_VALUES:
        return None
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _integer(value):
    number = _number(value)
    if number is None:
        return None
    return int(round(number))


def _quality(aqi, category=None):
    text = _text(category)
    if text and text.upper() not in _INVALID_VALUES:
        return text
    if aqi is None:
        return "—"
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


def _city_param(city):
    """CNEMC 的 cityName 需要“武汉市”这种带行政后缀的名称。"""
    city = _text(city)
    if not city:
        return ""
    if city.endswith(("市", "自治州", "地区", "盟", "特别行政区")):
        return city
    return city + "市"


def _normalize_station(item):
    pointname = _text(item.get("PositionName")) or _text(item.get("StationCode"))
    if not pointname:
        return None

    aqi = _integer(item.get("AQI"))
    primary = _text(item.get("PrimaryPollutant"))
    if primary.upper() in _INVALID_VALUES:
        primary = None

    latitude = _number(item.get("Latitude"))
    longitude = _number(item.get("Longitude"))
    timestamp = _text(item.get("TimePoint") or item.get("TimePointStr"))

    return {
        "pointname": pointname,
        "region": _text(item.get("Area")),
        "station_code": _text(item.get("StationCode")),
        "aqi": aqi,
        "quality": _quality(aqi, item.get("Quality")),
        "pm2_5": _integer(item.get("PM2_5")),
        "pm10": _integer(item.get("PM10")),
        "co": _number(item.get("CO")),
        "no2": _integer(item.get("NO2")),
        "o3": _integer(item.get("O3")),
        "so2": _integer(item.get("SO2")),
        "primary_pollutant": primary,
        "latitude": latitude,
        "longitude": longitude,
        "time": timestamp[:16].replace("T", " ") if timestamp else "—",
    }


class CNEMCClient:
    def __init__(self, url=None, timeout=None, cache_ttl=None, http_get=None):
        self.url = (url or settings.cnemc_station_url or "").strip()
        self.timeout = timeout or settings.cnemc_timeout
        self.cache_ttl = (
            cache_ttl if cache_ttl is not None else settings.cnemc_cache_ttl
        )
        self._http_get = http_get or requests.get
        self._cache = {}
        self._failures = {}
        self._lock = threading.Lock()

    def _request(self, city):
        params = {"cityName": _city_param(city)}
        try:
            response = self._http_get(
                self.url, params=params, timeout=self.timeout
            )
        except Exception as exc:
            raise CNEMCError("CNEMC 网络请求失败：{}".format(exc)) from exc

        status = getattr(response, "status_code", 0)
        print(
            "CNEMC GET {} city={} -> HTTP {}".format(
                self.url, params["cityName"], status
            ),
            flush=True,
        )
        if status >= 400:
            raise CNEMCError("CNEMC HTTP {}".format(status))

        try:
            payload = response.json()
        except ValueError as exc:
            raise CNEMCError("CNEMC 返回的不是 JSON") from exc

        if not isinstance(payload, list):
            raise CNEMCError("CNEMC 返回结构不是站点列表")
        return payload

    def stations(self, city):
        """返回站点明细列表；城市不支持或接口失败时由调用方兜底。"""
        city = _text(city)
        if not city:
            return []

        cache_key = _city_param(city)
        now = time.time()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached is not None and now - cached[0] < self.cache_ttl:
                return [dict(row) for row in cached[1]]
            # 接口故障后短暂熔断，避免每次打开页面都等待超时。
            failed_at = self._failures.get(cache_key)
            if failed_at is not None and now - failed_at < min(self.cache_ttl, 60):
                return []

        try:
            payload = self._request(city)
        except Exception:
            with self._lock:
                self._failures[cache_key] = now
            raise

        rows = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            row = _normalize_station(item)
            if row is not None:
                rows.append(row)

        with self._lock:
            self._cache[cache_key] = (now, rows)
        return [dict(row) for row in rows]


cnemc_client = CNEMCClient()
