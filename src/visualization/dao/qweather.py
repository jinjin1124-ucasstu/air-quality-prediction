"""和风天气 QWeather 客户端。

只负责 HTTP 请求、鉴权、结果缓存和基础错误处理，不掺入页面字段映射。
API Host 默认为项目专属域名，可通过 QWEATHER_API_HOST 覆盖。
"""

import threading
import time

import requests

from config.settings import settings


class QWeatherError(RuntimeError):
    """和风天气请求失败（未配置 Key、网络错误、接口返回非 200 等）。"""


POLLUTANT_LABELS = {
    "pm2p5": "PM2.5",
    "pm10": "PM10",
    "no2": "NO2",
    "o3": "O3",
    "so2": "SO2",
    "co": "CO",
}


def _concentration(pollutants, code):
    for item in pollutants:
        if item.get("code") == code:
            value = (item.get("concentration") or {}).get("value")
            try:
                return float(value)
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def _normalize_air(payload):
    """把新版 /airquality/v1/current 响应映射成旧页面使用的扁平结构。"""
    indexes = payload.get("indexes") or []
    index = next(
        (item for item in indexes if item.get("code") == "cn-mee"),
        indexes[0] if indexes else {},
    )
    pollutants = payload.get("pollutants") or []

    primary = index.get("primaryPollutant")
    if isinstance(primary, dict):
        primary = primary.get("code") or primary.get("name")
    if isinstance(primary, str):
        primary = POLLUTANT_LABELS.get(primary.lower(), primary)

    metadata = payload.get("metadata") or {}
    aqi = index.get("aqi")
    return {
        "aqi": aqi if aqi is not None else 0,
        "level": index.get("level") or "",
        "category": index.get("category") or "",
        "primary": primary,
        "pm2p5": _concentration(pollutants, "pm2p5"),
        "pm10": _concentration(pollutants, "pm10"),
        "no2": _concentration(pollutants, "no2"),
        "o3": _concentration(pollutants, "o3"),
        "so2": _concentration(pollutants, "so2"),
        "co": _concentration(pollutants, "co"),
        "pubTime": metadata.get("updateTime") or payload.get("updateTime") or "",
    }


class QWeatherClient:
    def __init__(self, host=None, key=None, timeout=None, cache_ttl=None,
                 http_get=None):
        self.host = (host or settings.qweather_api_host or "").strip().rstrip("/")
        self.key = key if key is not None else settings.qweather_api_key
        self.timeout = timeout or settings.qweather_timeout
        self.cache_ttl = cache_ttl if cache_ttl is not None else settings.qweather_cache_ttl
        self._http_get = http_get or requests.get
        self._lock = threading.Lock()
        self._cache = {}

    @property
    def enabled(self):
        return bool(self.host and self.key)

    def _request(self, path, params):
        if not self.key:
            raise QWeatherError(
                "未配置 QWEATHER_API_KEY，请设置环境变量后重启服务"
            )
        url = "https://{}{}".format(self.host, path)
        headers = {
            "X-QW-Api-Key": self.key,
            "Accept": "application/json",
        }
        try:
            response = self._http_get(
                url, params=params, headers=headers, timeout=self.timeout
            )
        except requests.RequestException as exc:
            raise QWeatherError("和风天气网络请求失败：{}".format(exc)) from exc

        status = getattr(response, "status_code", 0)
        # 服务端日志留痕：控制台统计有延迟，这里可以确认请求确实发出了。
        print("QWeather GET {} -> HTTP {}".format(path, status), flush=True)
        if status == 401:
            raise QWeatherError("和风天气鉴权失败（401），请检查 QWEATHER_API_KEY")
        if status == 403:
            raise QWeatherError("和风天气无权访问该接口（403），请检查订阅权限")
        if status >= 400:
            raise QWeatherError("和风天气 HTTP {}".format(status))

        try:
            payload = response.json()
        except ValueError as exc:
            raise QWeatherError("和风天气返回的不是 JSON") from exc

        # 旧版接口用 code=200 表示成功；新版 /airquality/v1/* 不返回 code。
        code = payload.get("code")
        if code is not None and str(code) != "200":
            message = payload.get("message") or payload.get("msg") or ""
            raise QWeatherError(
                "和风天气接口返回 {}：{}".format(code, message).strip()
            )
        return payload

    def _cached(self, cache_key, loader):
        if self.cache_ttl <= 0:
            return loader()
        now = time.time()
        with self._lock:
            item = self._cache.get(cache_key)
            if item is not None and now - item[0] < self.cache_ttl:
                return item[1]
        value = loader()
        with self._lock:
            self._cache[cache_key] = (now, value)
        return value

    def lookup_city(self, name):
        """城市名 -> GeoAPI location 对象（包含 id、lat、lon、adm1/adm2）。"""
        name = (name or settings.qweather_default_city or "北京").strip()
        if not name:
            raise QWeatherError("城市名为空")

        def load():
            payload = self._request(
                "/geo/v2/city/lookup",
                {"location": name, "range": "cn", "number": 1, "lang": "zh"},
            )
            locations = payload.get("location") or []
            if not locations:
                raise QWeatherError("和风天气未找到城市：{}".format(name))
            return locations[0]

        return self._cached("geo:{}".format(name), load)

    def air_now(self, latitude, longitude, lang="zh"):
        """实时空气质量（新版 Air Quality API）。

        注意：旧的 /v7/air/now 已被官方废弃（403 Deprecated），
        新接口按经纬度查询：/airquality/v1/current/{lat}/{lon}。
        """
        latitude = str(latitude).strip()
        longitude = str(longitude).strip()

        def load():
            payload = self._request(
                "/airquality/v1/current/{}/{}".format(latitude, longitude),
                {"lang": lang},
            )
            return _normalize_air(payload)

        return self._cached(
            "air:{},{}".format(latitude, longitude), load
        )

    def weather_now(self, location):
        """实况天气，返回 now 对象。"""
        def load():
            payload = self._request(
                "/v7/weather/now", {"location": location, "lang": "zh"}
            )
            now = payload.get("now") or {}
            if not now:
                raise QWeatherError("和风天气没有返回实况天气数据")
            result = dict(now)
            result["updateTime"] = payload.get("updateTime") or now.get("obsTime") or ""
            return result

        return self._cached("weather-now:{}".format(location), load)

    def weather_daily(self, location, days=7):
        """未来天气预报，返回 daily 列表。"""
        days = 7 if days not in (3, 7, 10, 15, 30) else days

        def load():
            payload = self._request(
                "/v7/weather/{}d".format(days),
                {"location": location, "lang": "zh"},
            )
            return payload.get("daily") or []

        return self._cached("weather-{}d:{}".format(days, location), load)


qweather_client = QWeatherClient()
