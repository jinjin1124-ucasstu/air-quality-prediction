"""看板业务层：聚合、排名、等级、缓存。

API 层只负责参数解析和 JSON 输出，所有计算集中在这里，便于测试。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from calculate.aqi import AQI_LEVELS, compute_aqi, grade_aqi
from config.settings import settings
from dao.dashboardDao import DashboardDao
from service.cache import TTLCache
from service.errors import CityNotFound, DashboardError, YearOutOfRange
from service.region import PROVINCES, canonical_city, province_of


def _int(value: Any, default: Optional[int] = None) -> Optional[int]:
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(value: Any, digits: Optional[int] = None) -> Optional[float]:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return round(result, digits) if digits is not None else result


def _date_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _level_payload(aqi: Any) -> dict:
    info = grade_aqi(_float(aqi))
    return {
        "level": info["level"],
        "label": info["label"],
        "color": info["color"],
        "advice": info["advice"],
    }


class DashboardService:
    def __init__(self, dao: Optional[DashboardDao] = None,
                 cache: Optional[TTLCache] = None):
        self.dao = dao or DashboardDao()
        self.cache = cache or TTLCache(settings.cache_ttl_seconds)

    # ---------- 缓存 ----------
    def _cached(self, key: str, loader, force: bool = False):
        if force:
            value = loader()
            self.cache.set(key, value)
            return value, False
        # get_or_load 带单飞：首屏并发请求不会各自重算一遍聚合
        return self.cache.get_or_load(key, loader)

    # ---------- 元信息 ----------
    def meta(self, force: bool = False):
        def load():
            rng = self.dao.data_range()
            min_date = rng.get("min_date")
            max_date = rng.get("max_date")
            fallback_year = settings.default_year or date.today().year
            min_year = min_date.year if min_date else fallback_year
            max_year = max_date.year if max_date else fallback_year
            years = list(range(max_year, min_year - 1, -1))
            default_year = (settings.default_year
                            if settings.default_year in years else max_year)
            return {
                "years": years,
                "min_year": min_year,
                "max_year": max_year,
                "default_year": default_year,
                "latest_city_date": _date_str(max_date),
                "first_city_date": _date_str(min_date),
                "total_city_records": self.dao.table_rows(
                    "city_quality_data_22_26"),
                "provinces": PROVINCES,
                "city_names": sorted({canonical_city(name)
                                      for name in self.dao.city_names()}),
                "level_standard": "HJ 633-2012",
                "cache_ttl_seconds": self.cache.ttl,
            }
        return self._cached("meta", load, force)

    def _validate_year(self, year: Optional[Any], force: bool = False) -> int:
        meta, _ = self.meta(force=False)
        if year is None or str(year).strip() == "":
            return int(meta["default_year"])
        try:
            value = int(year)
        except (TypeError, ValueError):
            raise YearOutOfRange("year 必须是整数，例如 2023")
        if value < meta["min_year"] or value > meta["max_year"]:
            raise YearOutOfRange(
                f"year 超出数据范围 {meta['min_year']}-{meta['max_year']}")
        return value

    @staticmethod
    def _window(year: int) -> tuple:
        return f"{year:04d}-01-01", f"{year + 1:04d}-01-01"

    def _avg(self, year: int, force: bool = False) -> Optional[float]:
        def load():
            start, end = self._window(year)
            return _float(self.dao.avg_aqi(start, end), 1)
        value, _ = self._cached(f"avg:{year}", load, force)
        return value

    # ---------- 概览 ----------
    def overview(self, year: Optional[Any] = None, force: bool = False):
        year = self._validate_year(year, force)
        key = f"overview:{year}"

        def load():
            start, end = self._window(year)
            row = self.dao.overview(start, end)
            prev_avg = self._avg(year - 1, force)
            province_payload, _ = self._province_rows(year, force)
            provinces = province_payload["items"]
            records = _int(row.get("records"), 0)
            good = _int(row.get("good"), 0)
            avg_aqi = _float(row.get("avg_aqi"), 1)
            distribution = [
                {"name": "优", "value": _int(row.get("excellent"), 0),
                 "color": "#00E400"},
                {"name": "良", "value": max(good - _int(row.get("excellent"), 0), 0),
                 "color": "#FFFF00"},
                {"name": "轻度污染", "value": _int(row.get("mild"), 0),
                 "color": "#FF7E00"},
                {"name": "中度污染", "value": _int(row.get("middle"), 0),
                 "color": "#FF0000"},
                {"name": "重度污染", "value": _int(row.get("severe"), 0),
                 "color": "#99004C"},
                {"name": "严重污染", "value": _int(row.get("serious"), 0),
                 "color": "#7E0023"},
            ]
            for item in distribution:
                item["percent"] = (round(item["value"] / records * 100, 1)
                                   if records else 0.0)
            concentrations = {
                "pm2_5": row.get("pm2_5"), "pm10": row.get("pm10"),
                "o3": row.get("o3"), "no2": row.get("no2"),
                "so2": row.get("so2"), "co": row.get("co"),
            }
            computed = compute_aqi(concentrations)
            best = provinces[0] if provinces else None
            worst = provinces[-1] if provinces else None
            yoy = None
            if avg_aqi is not None and prev_avg:
                yoy = round((avg_aqi - prev_avg) / prev_avg * 100, 1)
            return {
                "year": year,
                "avg_aqi": avg_aqi,
                "max_aqi": _int(row.get("max_aqi")),
                "min_aqi": _int(row.get("min_aqi")),
                "records": records,
                "cities": _int(row.get("cities"), 0),
                "good_days": good,
                "good_rate": round(good / records * 100, 1) if records else 0.0,
                "prev_avg_aqi": prev_avg,
                "yoy": yoy,
                "grade": _level_payload(avg_aqi),
                "dominant_pollutant": computed["primary"],
                "pollutants": {
                    k: _float(v, 2) for k, v in concentrations.items()
                },
                "distribution": distribution,
                "best_province": best,
                "worst_province": worst,
            }
        return self._cached(key, load, force)

    # ---------- 趋势 ----------
    def trend(self, year: Optional[Any] = None, force: bool = False):
        year = self._validate_year(year, force)
        key = f"trend:{year}"

        def load():
            start, end = self._window(year)
            prev_start, prev_end = self._window(year - 1)
            rows = self.dao.monthly_trend(prev_start, end)
            current = {int(r["month"]): r for r in rows
                       if int(r["year"]) == year}
            previous = {int(r["month"]): r for r in rows
                        if int(r["year"]) == year - 1}
            months = list(range(1, 13))
            fields = ["aqi", "pm2_5", "pm10", "o3", "no2", "so2", "co"]
            result = {
                "year": year,
                "months": [f"{m}月" for m in months],
                "month_keys": months,
                "aqi": [_float(current.get(m, {}).get("aqi"), 1) for m in months],
                "prev_aqi": [_float(previous.get(m, {}).get("aqi"), 1) for m in months],
                "records": [_int(current.get(m, {}).get("records"), 0) for m in months],
                "pollutants": {
                    field: [_float(current.get(m, {}).get(field), 2)
                            for m in months]
                    for field in fields
                },
            }
            result["change"] = [
                (round(a - b, 1) if a is not None and b is not None else None)
                for a, b in zip(result["aqi"], result["prev_aqi"])
            ]
            return result
        return self._cached(key, load, force)

    # ---------- 省份 ----------
    def _province_rows_from_cities(self, year: int, force: bool = False):
        """省份排行统一从城市日数据按省份聚合（省级历史表已退役）。"""
        fields = ("pm2_5", "pm10", "o3", "no2", "so2", "co")
        groups: Dict[str, dict] = {}
        for city in self._normalized_cities(year, force):
            province = city.get("province")
            aqi = city.get("aqi")
            records = city.get("records") or 0
            if not province or aqi is None or records <= 0:
                continue
            group = groups.setdefault(province, {
                "name": province,
                "records": 0,
                "aqi_sum": 0.0,
                "values": {field: [0.0, 0] for field in fields},
            })
            group["records"] += records
            group["aqi_sum"] += aqi * records
            for field in fields:
                value = city.get(field)
                if value is not None:
                    group["values"][field][0] += value * records
                    group["values"][field][1] += records
            for field in ("max_aqi", "min_aqi"):
                value = city.get(field)
                if value is None:
                    continue
                if group.get(field) is None:
                    group[field] = value
                elif field == "max_aqi":
                    group[field] = max(group[field], value)
                else:
                    group[field] = min(group[field], value)

        rows = []
        for group in groups.values():
            records = group["records"]
            if not records:
                continue
            row = {
                "name": group["name"],
                "aqi": round(group["aqi_sum"] / records, 1),
                "max_aqi": group.get("max_aqi"),
                "min_aqi": group.get("min_aqi"),
                "records": records,
            }
            for field in fields:
                total, weight = group["values"][field]
                row[field] = round(total / weight, 2) if weight else None
            rows.append(row)
        rows.sort(key=lambda row: (row["aqi"] is None, row["aqi"]))
        return rows

    def _province_rows(self, year: int, force: bool = False):
        def load():
            rows = self._province_rows_from_cities(year, force)
            items = []
            for index, row in enumerate(rows, start=1):
                aqi = _float(row.get("aqi"), 1)
                level = _level_payload(aqi)
                items.append({
                    "name": row.get("name"),
                    "aqi": aqi,
                    "max_aqi": _int(row.get("max_aqi")),
                    "min_aqi": _int(row.get("min_aqi")),
                    "records": _int(row.get("records"), 0),
                    "rank": index,
                    "level": level["label"],
                    "level_code": level["level"],
                    "color": level["color"],
                    "pm2_5": _float(row.get("pm2_5"), 1),
                    "pm10": _float(row.get("pm10"), 1),
                    "o3": _float(row.get("o3"), 1),
                    "no2": _float(row.get("no2"), 1),
                    "so2": _float(row.get("so2"), 1),
                    "co": _float(row.get("co"), 2),
                })
            total_records = sum(i["records"] for i in items)
            national_avg = (round(sum(i["aqi"] * i["records"] for i in items)
                                  / total_records, 1)
                            if total_records else None)
            payload = {
                "year": year,
                "items": items,
                "national_avg": national_avg,
            }
            return payload
        value, hit = self._cached(f"provinces:{year}", load, force)
        return value, hit

    def provinces(self, year: Optional[Any] = None, force: bool = False):
        year = self._validate_year(year, force)
        payload, hit = self._province_rows(year, force)
        items = payload["items"]
        data = {
            "year": year,
            "items": items,
            "map": [{"name": item["name"], "value": item["aqi"]} for item in items],
            "national_avg": payload["national_avg"],
            "best": items[0] if items else None,
            "worst": items[-1] if items else None,
            "count": len(items),
        }
        return data, hit

    # ---------- 城市 ----------
    def _normalized_cities(self, year: int, force: bool = False):
        def load():
            start, end = self._window(year)
            rows = self.dao.city_stats(start, end)
            chosen: Dict[str, dict] = {}
            for row in rows:
                raw_name = (row.get("name") or "").strip()
                if not raw_name:
                    continue
                name = canonical_city(raw_name)
                if name in chosen:
                    # 同时存在简称和全称时，优先保留有 cityId 的记录
                    if not chosen[name].get("city_id") and row.get("city_id"):
                        chosen[name] = row
                    continue
                chosen[name] = row

            items = []
            for name, row in chosen.items():
                province = province_of(name, row.get("city_id"))
                aqi = _float(row.get("aqi"), 1)
                level = _level_payload(aqi)
                items.append({
                    "name": name,
                    "city_id": row.get("city_id"),
                    "province": province,
                    "aqi": aqi,
                    "max_aqi": _int(row.get("max_aqi")),
                    "min_aqi": _int(row.get("min_aqi")),
                    "records": _int(row.get("records"), 0),
                    "level": level["label"],
                    "level_code": level["level"],
                    "color": level["color"],
                    "pm2_5": _float(row.get("pm2_5"), 1),
                    "pm10": _float(row.get("pm10"), 1),
                    "o3": _float(row.get("o3"), 1),
                    "no2": _float(row.get("no2"), 1),
                    "so2": _float(row.get("so2"), 1),
                    "co": _float(row.get("co"), 2),
                })
            items.sort(key=lambda item: (item["aqi"] is None, item["aqi"]))
            for index, item in enumerate(items, start=1):
                item["national_rank"] = index
            return items
        value, _ = self._cached(f"cities:{year}", load, force)
        return value

    def cities(self, year: Optional[Any] = None, province: Optional[str] = None,
               order: str = "desc", limit: int = 10,
               q: Optional[str] = None, force: bool = False):
        year = self._validate_year(year, force)
        order = "asc" if str(order).lower() == "asc" else "desc"
        try:
            limit = max(1, min(int(limit), settings.max_city_limit))
        except (TypeError, ValueError):
            limit = 10
        items = self._normalized_cities(year, force)
        filtered = items
        if province:
            filtered = [i for i in filtered if i["province"] == province]
        if q:
            keyword = str(q).strip()
            if keyword:
                filtered = [i for i in filtered if keyword in i["name"]]
        filtered = [item for item in filtered if item["aqi"] is not None]
        filtered = sorted(filtered, key=lambda i: i["aqi"],
                          reverse=(order == "desc"))
        ranked = []
        for index, item in enumerate(filtered[:limit], start=1):
            copy = dict(item)
            copy["rank"] = index
            ranked.append(copy)
        data = {
            "year": year,
            "province": province,
            "order": order,
            "limit": limit,
            "total": len(filtered),
            "items": ranked,
            "national_total": len(items),
            "national_avg": self._avg(year, force),
        }
        return data

    def snapshot(self, year: Optional[Any] = None, force: bool = False):
        year = self._validate_year(year, force)
        key = f"snapshot:{year}"

        def load():
            start, end = self._window(year)
            rows = self.dao.latest_snapshot(start, end)
            items = []
            for row in rows:
                aqi = _int(row.get("aqi"))
                level = _level_payload(aqi)
                lon = _float(row.get("longitude"))
                lat = _float(row.get("latitude"))
                if lon is None or lat is None:
                    continue
                items.append({
                    "name": row.get("name"),
                    "province": province_of(row.get("name"), row.get("city_id")),
                    "aqi": aqi,
                    "level": level["label"],
                    "color": level["color"],
                    "primary_pollutant": row.get("primary_pollutant") or None,
                    "date": _date_str(row.get("time")),
                    "value": [lon, lat, aqi],
                    "pm2_5": _int(row.get("pm2_5")),
                    "pm10": _int(row.get("pm10")),
                })
            return {
                "year": year,
                "date": _date_str(rows[0]["time"]) if rows else None,
                "count": len(items),
                "items": items,
            }
        return self._cached(key, load, force)

    def city_detail(self, city_name: str, year: Optional[Any] = None,
                    force: bool = False):
        year = self._validate_year(year, force)
        if not city_name or not str(city_name).strip():
            raise CityNotFound("城市名不能为空")
        requested = str(city_name).strip()
        canonical = canonical_city(requested)
        cities = self._normalized_cities(year, force)
        lookup = {item["name"]: item for item in cities}
        item = lookup.get(canonical) or lookup.get(requested)
        if item is None:
            raise CityNotFound(f"未找到城市：{requested}（{year} 年）")

        start, end = self._window(year)
        monthly = self.dao.city_monthly(item["name"], start, end)
        overall = self.dao.city_overall(item["name"], start, end)
        if not monthly and canonical != requested:
            monthly = self.dao.city_monthly(requested, start, end)
            overall = self.dao.city_overall(requested, start, end)
        if not monthly:
            raise CityNotFound(f"{item['name']} 在 {year} 年没有有效数据")

        latest = self.dao.city_latest(item["name"], start, end)
        national_avg = self._avg(year, force)
        concentrations = {
            "pm2_5": overall.get("pm2_5"), "pm10": overall.get("pm10"),
            "o3": overall.get("o3"), "no2": overall.get("no2"),
            "so2": overall.get("so2"), "co": overall.get("co"),
        }
        computed = compute_aqi(concentrations)
        iaqi_list = sorted(
            [{"name": k, "value": v} for k, v in computed["iaqi"].items()],
            key=lambda x: x["value"], reverse=True,
        )
        aqi = _float(overall.get("aqi"), 1)
        records = _int(overall.get("records"), 0)
        good_days = _int(overall.get("good_days"), 0)
        months = list(range(1, 13))
        month_map = {int(r["month"]): r for r in monthly}
        diff = (round(aqi - national_avg, 1)
                if aqi is not None and national_avg is not None else None)
        return {
            "year": year,
            "name": item["name"],
            "province": item["province"],
            "aqi": aqi,
            "max_aqi": _int(overall.get("max_aqi")),
            "min_aqi": _int(overall.get("min_aqi")),
            "records": records,
            "good_rate": round(good_days / records * 100, 1) if records else 0.0,
            "grade": _level_payload(aqi),
            "national_avg": national_avg,
            "diff_from_national": diff,
            "national_rank": item["national_rank"],
            "national_total": len(cities),
            "dominant_pollutant": computed["primary"],
            "pollutants": {k: _float(v, 2) for k, v in concentrations.items()},
            "iaqi": iaqi_list,
            "monthly": {
                "months": [f"{m}月" for m in months],
                "aqi": [_float(month_map.get(m, {}).get("aqi"), 1)
                        for m in months],
                "pm2_5": [_float(month_map.get(m, {}).get("pm2_5"), 1)
                          for m in months],
                "pm10": [_float(month_map.get(m, {}).get("pm10"), 1)
                         for m in months],
            },
            "latest": {
                "date": _date_str(latest.get("time")) if latest else None,
                "aqi": _int(latest.get("aqi")) if latest else None,
                "grade": _level_payload(latest.get("aqi") if latest else None),
                "primary_pollutant": (latest.get("primary_pollutant") or None)
                if latest else None,
                "pm2_5": _int(latest.get("pm2_5")) if latest else None,
                "pm10": _int(latest.get("pm10")) if latest else None,
                "o3": _int(latest.get("o3")) if latest else None,
                "no2": _int(latest.get("no2")) if latest else None,
                "so2": _int(latest.get("so2")) if latest else None,
                "co": _float(latest.get("co"), 1) if latest else None,
            },
        }

    # ---------- 四季对比 ----------
    def seasons(self, force: bool = False):
        """四年各季汇总 + 逐年四季趋势 + 关键指标（冬夏差等）。"""
        def load():
            four = self.dao.season_four_year()
            yearly = self.dao.season_by_year()
            by_season = {row["season"]: row["avg_aqi"] for row in four}
            winter = by_season.get("冬季")
            summer = by_season.get("夏季")
            gap = round((winter - summer) / summer * 100, 1) \
                if winter and summer else None
            ranked = sorted(four, key=lambda r: r["avg_aqi"], reverse=True)
            return {
                "four_year": four,
                "by_year": yearly,
                "ranking": [
                    {"season": r["season"], "avg_aqi": r["avg_aqi"]}
                    for r in ranked
                ],
                "best_season": ranked[-1]["season"] if ranked else None,
                "worst_season": ranked[0]["season"] if ranked else None,
                "winter_summer_gap_percent": gap,
                "years": sorted({r["year"] for r in yearly}),
            }

        return self._cached("seasons", load, force)

    # ---------- 污染物加权统计表（报告 5.3.4） ----------
    # 报告口径的展示名与单位：μg/m³（CO 为 mg/m³，AQI 无量纲）。
    POLLUTANT_META = {
        "AQI":   ("AQI", "—"),
        "PM2.5": ("PM2.5", "μg/m³"),
        "PM10":  ("PM10", "μg/m³"),
        "SO2":   ("SO2", "μg/m³"),
        "NO2":   ("NO2", "μg/m³"),
        "CO":    ("CO", "mg/m³"),
        "O3_8h": ("O₃", "μg/m³"),
    }
    # GB 3095—2012 二级日均限值，仅用于浓度的相对比较（非超标倍数）。
    # 只列报告 5.3.4 明确给出的四项；CO(mg/m³)、NO2、AQI 不参与比值，避免口径外推。
    LIMIT_24H = {"PM2.5": 75.0, "PM10": 150.0, "O3_8h": 160.0, "SO2": 150.0}

    def pollutant_summary(self, force: bool = False):
        """六项污染物 + AQI 的「四年总体 + 逐年」加权均值统计表。"""
        def load():
            rows = self.dao.pollutant_summary()
            # 统计范围列：四年总体在前，其后按年份升序
            scopes = ["四年总体"] + sorted(
                {r["year"] for r in rows if r["scope"] == "年度统计"}
            )
            # 用「显示列名」做 key：四年总体 / 2022 / 2023 / 2024 / 2025
            lookup = {
                ("四年总体" if r["scope"] == "四年总体" else r["year"],
                 r["indicator"]): r
                for r in rows
            }
            overall_row = next(
                (r for r in rows if r["scope"] == "四年总体"), None
            )

            table = []
            for order in self.dao.POLLUTANT_INDICATORS:
                label, unit = self.POLLUTANT_META[order]
                values = []
                for sc in scopes:
                    rec = lookup.get((sc, order))
                    values.append(rec["weighted_avg"] if rec else None)
                four = values[0]
                ratio = round(four / self.LIMIT_24H[order], 2) \
                    if four is not None and order in self.LIMIT_24H else None
                table.append({
                    "indicator": order,
                    "label": label,
                    "unit": unit,
                    "values": values,
                    "limit_ratio": ratio,
                })

            meta = {}
            if overall_row:
                meta = {
                    "city_count": overall_row["city_count"],
                    "city_month_count": overall_row["city_month_count"],
                    "total_records": overall_row["total_records"],
                    "imputed_rate_percent": overall_row["imputed_rate_percent"],
                }
            return {
                "scopes": scopes,          # 四年总体 / 2022 / 2023 / 2024 / 2025
                "table": table,            # 7 行
                "meta": meta,
            }

        return self._cached("pollutant_summary", load, force)

    # ---------- 健康检查 ----------
    def health(self):
        try:
            ok = self.dao.health()
            rng = self.dao.data_range()
            return {
                "status": "ok" if ok else "degraded",
                "database": "up" if ok else "down",
                "data_min": _date_str(rng.get("min_date")),
                "data_max": _date_str(rng.get("max_date")),
                "cache": self.cache.stats(),
            }
        except Exception as exc:  # 健康检查不抛 500，返回可诊断信息
            return {
                "status": "error",
                "database": "down",
                "error": str(exc),
                "cache": self.cache.stats(),
            }
