"""空气质量看板数据访问层。

与原有 dao 的区别：
- 使用 DictCursor，直接返回字典，便于 JSON 序列化；
- 每次查询使用独立连接，避免 Flask 多线程下共享连接失效；
- 所有查询使用时间范围（可命中 time 索引），而不是 YEAR(time)=?。
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Sequence

import pymysql
from pymysql.cursors import DictCursor

from config.settings import settings


@contextmanager
def get_connection():
    conn = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
        charset=settings.db_charset,
        connect_timeout=settings.db_connect_timeout,
        read_timeout=settings.db_read_timeout,
        autocommit=True,
        cursorclass=DictCursor,
    )
    try:
        yield conn
    finally:
        conn.close()


class DashboardDao:
    """只负责 SQL；业务计算放在 service 层，方便单测替换。"""

    def __init__(self, connection_factory=get_connection):
        self._connection_factory = connection_factory

    def _all(self, sql: str, params: Sequence[Any] = ()) -> List[dict]:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return list(cur.fetchall())

    def _one(self, sql: str, params: Sequence[Any] = ()) -> Optional[dict]:
        rows = self._all(sql, params)
        return rows[0] if rows else None

    # ---------- 元信息 ----------
    def data_range(self) -> dict:
        return self._one(
            "SELECT MIN(time) AS min_date, MAX(time) AS max_date "
            "FROM city_quality_data_22_26"
        ) or {}

    def table_rows(self, table: str) -> int:
        # 表名来自内部白名单，不接受外部输入
        allowed = {"city_quality_data_22_26"}
        if table not in allowed:
            raise ValueError("unexpected table")
        row = self._one(f"SELECT COUNT(*) AS n FROM `{table}`")
        return int(row["n"]) if row else 0

    def health(self) -> bool:
        row = self._one("SELECT 1 AS ok")
        return bool(row and row.get("ok") == 1)

    def city_names(self) -> List[str]:
        rows = self._all(
            "SELECT DISTINCT cityName AS name FROM city_quality_data_22_26 "
            "WHERE cityName <> '' ORDER BY cityName"
        )
        return [row["name"] for row in rows]

    # ---------- 聚合 ----------
    VALID = "aqi > 0 AND aqi <= 500"

    def overview(self, start: str, end: str) -> dict:
        sql = f"""
            SELECT
                COUNT(*) AS records,
                COUNT(DISTINCT cityName) AS cities,
                ROUND(AVG(aqi), 1) AS avg_aqi,
                MAX(aqi) AS max_aqi,
                MIN(aqi) AS min_aqi,
                SUM(CASE WHEN aqi <= 50 THEN 1 ELSE 0 END) AS excellent,
                SUM(CASE WHEN aqi <= 100 THEN 1 ELSE 0 END) AS good,
                SUM(CASE WHEN aqi > 100 AND aqi <= 150 THEN 1 ELSE 0 END) AS mild,
                SUM(CASE WHEN aqi > 150 AND aqi <= 200 THEN 1 ELSE 0 END) AS middle,
                SUM(CASE WHEN aqi > 200 AND aqi <= 300 THEN 1 ELSE 0 END) AS severe,
                SUM(CASE WHEN aqi > 300 THEN 1 ELSE 0 END) AS serious,
                ROUND(AVG(pm2_5), 1) AS pm2_5,
                ROUND(AVG(pm10), 1) AS pm10,
                ROUND(AVG(o3), 1) AS o3,
                ROUND(AVG(no2), 1) AS no2,
                ROUND(AVG(so2), 1) AS so2,
                ROUND(AVG(co), 2) AS co
            FROM city_quality_data_22_26
            WHERE time >= %s AND time < %s AND {self.VALID}
        """
        return self._one(sql, (start, end)) or {}

    def avg_aqi(self, start: str, end: str) -> Optional[float]:
        row = self._one(
            f"SELECT ROUND(AVG(aqi), 1) AS avg_aqi FROM city_quality_data_22_26 "
            f"WHERE time >= %s AND time < %s AND {self.VALID}",
            (start, end),
        )
        return row["avg_aqi"] if row else None

    def monthly_trend(self, start: str, end: str) -> List[dict]:
        sql = f"""
            SELECT
                YEAR(time) AS year,
                MONTH(time) AS month,
                ROUND(AVG(aqi), 1) AS aqi,
                ROUND(AVG(pm2_5), 1) AS pm2_5,
                ROUND(AVG(pm10), 1) AS pm10,
                ROUND(AVG(o3), 1) AS o3,
                ROUND(AVG(no2), 1) AS no2,
                ROUND(AVG(so2), 1) AS so2,
                ROUND(AVG(co), 2) AS co,
                COUNT(*) AS records
            FROM city_quality_data_22_26
            WHERE time >= %s AND time < %s AND {self.VALID}
            GROUP BY YEAR(time), MONTH(time)
            ORDER BY year, month
        """
        return self._all(sql, (start, end))

    def city_stats(self, start: str, end: str) -> List[dict]:
        # 强制走 idx_city_time（time 前缀）：优化器默认会选 idx_city_name_time
        # 来省掉 GROUP BY 的排序，结果变成全索引扫 66 万行再回表过滤时间范围，
        # 实测 4.4s；走 time 范围只扫一年约 25 万行，降到 1.5s 左右。
        sql = f"""
            SELECT
                cityName AS name,
                MAX(cityId) AS city_id,
                ROUND(AVG(aqi), 1) AS aqi,
                MAX(aqi) AS max_aqi,
                MIN(aqi) AS min_aqi,
                ROUND(AVG(pm2_5), 1) AS pm2_5,
                ROUND(AVG(pm10), 1) AS pm10,
                ROUND(AVG(o3), 1) AS o3,
                ROUND(AVG(no2), 1) AS no2,
                ROUND(AVG(so2), 1) AS so2,
                ROUND(AVG(co), 2) AS co,
                COUNT(*) AS records
            FROM city_quality_data_22_26 FORCE INDEX (idx_city_time)
            WHERE time >= %s AND time < %s AND {self.VALID}
            GROUP BY cityName
        """
        try:
            return self._all(sql, (start, end))
        except Exception:
            # 索引被改名/删除时退回普通查询，保证功能可用
            return self._all(sql.replace(" FORCE INDEX (idx_city_time)", ""),
                             (start, end))

    # ---------- 单城市 ----------
    def city_monthly(self, city: str, start: str, end: str) -> List[dict]:
        sql = f"""
            SELECT
                MONTH(time) AS month,
                ROUND(AVG(aqi), 1) AS aqi,
                ROUND(AVG(pm2_5), 1) AS pm2_5,
                ROUND(AVG(pm10), 1) AS pm10,
                ROUND(AVG(o3), 1) AS o3,
                ROUND(AVG(no2), 1) AS no2,
                ROUND(AVG(so2), 1) AS so2,
                ROUND(AVG(co), 2) AS co,
                COUNT(*) AS records
            FROM city_quality_data_22_26
            WHERE cityName=%s AND time >= %s AND time < %s AND {self.VALID}
            GROUP BY MONTH(time)
            ORDER BY month
        """
        return self._all(sql, (city, start, end))

    def city_overall(self, city: str, start: str, end: str) -> dict:
        sql = f"""
            SELECT
                COUNT(*) AS records,
                ROUND(AVG(aqi), 1) AS aqi,
                MAX(aqi) AS max_aqi,
                MIN(aqi) AS min_aqi,
                ROUND(AVG(pm2_5), 1) AS pm2_5,
                ROUND(AVG(pm10), 1) AS pm10,
                ROUND(AVG(o3), 1) AS o3,
                ROUND(AVG(no2), 1) AS no2,
                ROUND(AVG(so2), 1) AS so2,
                ROUND(AVG(co), 2) AS co,
                SUM(CASE WHEN aqi <= 100 THEN 1 ELSE 0 END) AS good_days
            FROM city_quality_data_22_26
            WHERE cityName=%s AND time >= %s AND time < %s AND {self.VALID}
        """
        return self._one(sql, (city, start, end)) or {}

    def city_latest(self, city: str, start: Optional[str] = None,
                    end: Optional[str] = None) -> Optional[dict]:
        sql = """
            SELECT cityName AS name, cityId AS city_id, time,
                   aqi, co, no2, o3, pm2_5, pm10, so2,
                   primary_pollutant, latitude, longitude
            FROM city_quality_data_22_26
            WHERE cityName=%s AND aqi > 0
        """
        params = [city]
        if start and end:
            sql += " AND time >= %s AND time < %s"
            params.extend([start, end])
        sql += " ORDER BY time DESC LIMIT 1"
        return self._one(sql, params)

    def latest_snapshot(self, start: Optional[str] = None,
                        end: Optional[str] = None) -> List[dict]:
        if start and end:
            row = self._one(
                "SELECT MAX(time) AS d FROM city_quality_data_22_26 "
                f"WHERE time >= %s AND time < %s AND {self.VALID}",
                (start, end),
            )
        else:
            row = self._one(
                "SELECT MAX(time) AS d FROM city_quality_data_22_26 "
                f"WHERE {self.VALID}"
            )
        snapshot_date = row.get("d") if row else None
        if not snapshot_date:
            return []
        sql = f"""
            SELECT cityName AS name, cityId AS city_id, time,
                   aqi, co, no2, o3, pm2_5, pm10, so2,
                   primary_pollutant, latitude, longitude
            FROM city_quality_data_22_26
            WHERE time = %s
              AND {self.VALID}
              AND latitude IS NOT NULL AND longitude IS NOT NULL
            ORDER BY aqi DESC
        """
        return self._all(sql, (snapshot_date,))

    # ---------- 分析：四季对比（来自 SparkSQL 统计结果表） ----------
    def season_four_year(self) -> List[dict]:
        """四年各季加权 AQI 汇总（春/夏/秋/冬）。

        不再单独保存汇总副本：直接由 stat_aqi_seasonal 的 16 行（4 季 × 4 年）
        现场聚合，与原 stat_aqi_season_four_year 的 4 行逐值一致，避免两份口径漂移。
        """
        return self._all(
            "SELECT season_code, season, "
            "ROUND(AVG(avg_aqi), 2) AS avg_aqi, "
            "ROUND(MIN(avg_aqi), 2) AS min_year_aqi, "
            "ROUND(MAX(avg_aqi), 2) AS max_year_aqi "
            "FROM stat_aqi_seasonal "
            "GROUP BY season_code, season "
            "ORDER BY season_code"
        )

    def season_by_year(self) -> List[dict]:
        """逐年四季 AQI（2022—2025，4×4=16 行），来自 stat 结果表。"""
        return self._all(
            "SELECT `year`, season_code, season, "
            "ROUND(avg_aqi, 2) AS avg_aqi, city_count "
            "FROM stat_aqi_seasonal ORDER BY `year`, season_code"
        )

    # ---------- 分析：污染物加权统计表（报告 5.3.4，四年总体 + 逐年） ----------
    # 只取 7 个报告口径的核心指标：AQI、六项污染物（O3 用 8h 值）。
    # 24h/小时值等派生口径不在表内展示，避免同一指标多口径混淆。
    POLLUTANT_INDICATORS = (
        "AQI", "PM2.5", "PM10", "SO2", "NO2", "CO", "O3_8h",
    )

    def pollutant_summary(self) -> List[dict]:
        """stat_pollutant_summary 中 7 核心指标 × 五年范围的加权均值与质量指标。"""
        ph = ",".join(["%s"] * len(self.POLLUTANT_INDICATORS))
        return self._all(
            "SELECT scope, `year`, indicator, "
            "city_count, city_month_count, total_records, "
            "ROUND(weighted_avg, 2) AS weighted_avg, "
            "ROUND(min_value, 2) AS min_value, "
            "ROUND(max_value, 2) AS max_value, "
            "ROUND(stddev_value, 2) AS stddev_value, "
            "ROUND(imputed_rate_percent, 2) AS imputed_rate_percent "
            "FROM stat_pollutant_summary "
            f"WHERE indicator IN ({ph}) "
            "ORDER BY FIELD(scope, '四年总体', '年度统计'), `year`, "
            "FIELD(indicator, 'AQI', 'PM2.5', 'PM10', 'SO2', 'NO2', 'CO', 'O3_8h')",
            list(self.POLLUTANT_INDICATORS),
        )
