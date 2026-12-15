"""集中配置（从环境变量读取，未设置时沿用项目原有默认值）。

原有 JDBC.py / mainService.py 中的硬编码配置已改为读取本文件，
因此不需要修改代码即可切换数据库或 Redis。
"""

import os
from dataclasses import dataclass

try:
    from config import local_settings as _local_settings
except Exception:  # 本地配置文件不存在时仍然可以启动
    _local_settings = None


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _local(name: str, default):
    """环境变量优先，其次读取 config/local_settings.py。"""
    value = os.getenv(name)
    if value:
        return value
    return getattr(_local_settings, name, default)


@dataclass(frozen=True)
class Settings:
    # MySQL
    db_host: str = os.getenv("AQI_DB_HOST", "localhost")
    db_port: int = _get_int("AQI_DB_PORT", 3306)
    db_user: str = os.getenv("AQI_DB_USER", "root")
    db_password: str = os.getenv("AQI_DB_PASSWORD", "")
    db_name: str = os.getenv("AQI_DB_NAME", "air_quality")
    db_charset: str = os.getenv("AQI_DB_CHARSET", "utf8mb4")
    db_connect_timeout: int = _get_int("AQI_DB_CONNECT_TIMEOUT", 5)
    # 冷启动时百万行聚合可能超过 30 秒（InnoDB buffer pool 未命中），
    # 给读操作留足时间，避免看板直接返回 503。
    db_read_timeout: int = _get_int("AQI_DB_READ_TIMEOUT", 120)

    # Redis（原有页面使用；可视化看板不强依赖）
    redis_host: str = os.getenv("AQI_REDIS_HOST", "localhost")
    redis_port: int = _get_int("AQI_REDIS_PORT", 6379)
    redis_db: int = _get_int("AQI_REDIS_DB", 3)
    redis_password: str = os.getenv("AQI_REDIS_PASSWORD", "")

    # 可视化看板
    # 历史数据基本不变，缓存久一点可以避免反复触发几十万行的现场聚合
    cache_ttl_seconds: int = _get_int("AQI_CACHE_TTL", 1800)
    # 0 表示自动使用数据库中的最新年份；仅在需要固定展示某年时才显式设置。
    default_year: int = _get_int("AQI_DEFAULT_YEAR", 0)
    max_city_limit: int = _get_int("AQI_MAX_CITY_LIMIT", 50)

    # 和风天气 QWeather（实时空气质量 + 天气）
    qweather_api_host: str = _local(
        "QWEATHER_API_HOST", "p32vhhp7ym.re.qweatherapi.com"
    )
    qweather_api_key: str = _local("QWEATHER_API_KEY", "")
    qweather_default_city: str = os.getenv("QWEATHER_DEFAULT_CITY", "沈阳")
    qweather_timeout: int = _get_int("QWEATHER_TIMEOUT", 10)
    qweather_cache_ttl: int = _get_int("QWEATHER_CACHE_TTL", 60)

    # 国家环境监测总站站点级实时数据（补足和风天气没有的站点明细）
    cnemc_station_url: str = os.getenv(
        "CNEMC_STATION_URL",
        "https://air.cnemc.cn:18007/CityData/GetAQIDataPublishLive",
    )
    cnemc_timeout: int = _get_int("CNEMC_TIMEOUT", 8)
    cnemc_cache_ttl: int = _get_int("CNEMC_CACHE_TTL", 300)


settings = Settings()
