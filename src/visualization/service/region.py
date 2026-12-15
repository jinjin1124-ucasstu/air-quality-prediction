"""城市 / 省份映射。

城市表没有省份字段，但 cityId 来自中国天气网编码：
10101 北京、10105 黑龙江 …… 前 5 位即可确定省份。
少量城市没有 cityId（或编码有误），用 MANUAL_PROVINCE 兜底。
"""

from __future__ import annotations

import csv
import os
from functools import lru_cache
from typing import Optional

PREFIX_PROVINCE = {
    "10101": "北京",
    "10102": "上海",
    "10103": "天津",
    "10104": "重庆",
    "10105": "黑龙江",
    "10106": "吉林",
    "10107": "辽宁",
    "10108": "内蒙古",
    "10109": "河北",
    "10110": "山西",
    "10111": "陕西",
    "10112": "山东",
    "10113": "新疆",
    "10114": "西藏",
    "10115": "青海",
    "10116": "甘肃",
    "10117": "宁夏",
    "10118": "河南",
    "10119": "江苏",
    "10120": "湖北",
    "10121": "浙江",
    "10122": "安徽",
    "10123": "福建",
    "10124": "江西",
    "10125": "湖南",
    "10126": "贵州",
    "10127": "四川",
    "10128": "广东",
    "10129": "云南",
    "10130": "广西",
    "10131": "海南",
}

# 优先于 cityId 前缀的人工修正
MANUAL_PROVINCE = {
    "兴安盟": "内蒙古",      # 数据中编码误用广西前缀
    "甘南州": "甘肃",        # 数据中编码误用黑龙江前缀
    "五家渠": "新疆",
    "临夏": "甘肃", "仙桃": "湖北", "儋州": "海南", "凉山": "四川",
    "大理": "云南", "天门": "湖北", "山南地区": "西藏", "延边": "吉林",
    "德宏": "云南", "怒江": "云南", "日喀则地区": "西藏", "昌吉": "新疆",
    "昌都地区": "西藏", "林芝地区": "西藏", "果洛": "青海", "济源": "河南",
    "海北": "青海", "海南": "青海", "海西": "青海", "潜江": "湖北",
    "玉树": "青海", "甘南": "甘肃", "甘孜": "四川", "神农架林区": "湖北",
    "红河": "云南", "襄樊": "湖北", "阿坝": "四川", "黄南": "青海",
}

# 历史简称 -> 数据中更完整的名称（用于去重 / 详情查询）
ALIASES = {
    "临夏": "临夏州",
    "凉山": "凉山州",
    "大理": "大理州",
    "山南地区": "山南",
    "延边": "延边州",
    "德宏": "德宏州",
    "怒江": "怒江州",
    "日喀则地区": "日喀则",
    "昌吉": "昌吉州",
    "昌都地区": "昌都",
    "林芝地区": "林芝",
    "果洛": "果洛州",
    "海北": "海北州",
    "海南": "海南州",
    "海西": "海西州",
    "玉树": "玉树州",
    "甘南": "甘南州",
    "甘孜": "甘孜州",
    "红河": "红河州",
    "阿坝": "阿坝州",
    "黄南": "黄南州",
    "襄樊": "襄阳",
}

PROVINCES = [
    "北京", "天津", "上海", "重庆", "河北", "山西", "内蒙古", "辽宁",
    "吉林", "黑龙江", "江苏", "浙江", "安徽", "福建", "江西", "山东",
    "河南", "湖北", "湖南", "广东", "广西", "海南", "四川", "贵州",
    "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆",
]


def canonical_city(city_name: str) -> str:
    """把历史简称统一成数据中更完整的名称。"""
    if not city_name:
        return city_name
    return ALIASES.get(city_name.strip(), city_name.strip())


def city_province_table():
    """城市名 → 省份（由 data/city_province.csv 提供）。

    cityId 在部分数据源里不是中国天气网编码（例如按城市名排序的序号），
    前缀匹配就会全部失效。这张表由省份边界文件反推生成，可离线复现：
    see tools/build_city_province.py。
    """
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))),
        "data", "city_province.csv")
    table = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                city = (row.get("city") or "").strip()
                prov = (row.get("province") or "").strip()
                if city and prov:
                    table[city] = prov
    return table


@lru_cache(maxsize=1)
def _city_province_cached():
    return city_province_table()


@lru_cache(maxsize=1)
def _db_province_cached():
    """从结果库直接读 province 列（与队友 city_day.tsv 的结构对齐）。

    宽表 city_quality_data_22_26 现在带 province 字段，优先用它；
    读库失败（例如库未启动）时返回空字典，回落到 CSV 与编码前缀。
    """
    table = {}
    try:
        import pymysql
        from config import settings

        conn = pymysql.connect(
            host=settings.db_host, port=settings.db_port,
            user=settings.db_user, password=settings.db_password,
            database=settings.db_name, charset=settings.db_charset,
            connect_timeout=settings.db_connect_timeout,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT DISTINCT cityName, province FROM city_quality_data_22_26 "
                    "WHERE province IS NOT NULL AND province <> ''")
                for name, prov in cur.fetchall():
                    table[(name or "").strip()] = (prov or "").strip()
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 —— 读库失败不应影响页面
        return {}
    return table


def province_of(city_name: str, city_id: Optional[str] = None) -> Optional[str]:
    """根据城市名 / 天气网编码推断省份。"""
    name = (city_name or "").strip()
    if name in MANUAL_PROVINCE:
        return MANUAL_PROVINCE[name]
    canonical = canonical_city(name)
    if canonical in MANUAL_PROVINCE:
        return MANUAL_PROVINCE[canonical]
    # 1) 优先用结果库里的 province 列（与交付表结构一致）
    db_table = _db_province_cached()
    if name in db_table:
        return db_table[name]
    if canonical in db_table:
        return db_table[canonical]
    # 2) 回落：按城市名的映射表
    table = _city_province_cached()
    if name in table:
        return table[name]
    if canonical in table:
        return table[canonical]
    # 3) 最后才用天气网编码前缀
    if city_id:
        province = PREFIX_PROVINCE.get(str(city_id)[:5])
        if province:
            return province
    return None


CITY_SUFFIXES = ("自治州", "地区", "林区", "市", "盟", "州")

# 页面使用行政区全称，数据表使用驻地/简称，无法靠后缀匹配的情况在这里兜底。
DATA_CITY_ALIASES = {
    "巴音郭楞蒙古自治州": "库尔勒",
}


def city_name_base(name: str) -> str:
    """去掉行政区后缀，便于把“沈阳市”与“沈阳”对上。"""
    name = (name or "").strip()
    for suffix in CITY_SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[:-len(suffix)]
    return name


def match_data_city(display_name: str, candidates) -> Optional[str]:
    """把页面行政区名称匹配到数据表里的城市名。

    candidates 是当前数据中实际存在的城市名集合，例如
    {'恩施州', '武汉', '神农架林区'}。
    """
    name = (display_name or "").strip()
    candidates = set(candidates or ())
    if not name:
        return None
    if name in candidates:
        return name
    alias = DATA_CITY_ALIASES.get(name)
    if alias in candidates:
        return alias

    base = city_name_base(name)
    if base in candidates:
        return base

    # 数据表使用简称：“恩施土家族苗族自治州” -> “恩施州”，
    # “博尔塔拉蒙古自治州” -> “博州”，“海南藏族自治州” -> “海南州”。
    for candidate in candidates:
        candidate_base = city_name_base(candidate)
        if candidate_base and (base.startswith(candidate_base)
                               or name.startswith(candidate_base)):
            return candidate
    return None
