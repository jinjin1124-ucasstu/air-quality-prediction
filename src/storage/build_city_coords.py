# -*- coding: utf-8 -*-
"""
环节二：生成城市维表坐标（city_coords.csv）
================================================================
数据源：https://github.com/zhuyf8899/China_City_Geolocation_List
        包含 3,000+ 个区县/地级市的中文名 → 经纬度（经纬度精度到市级驻地，够画地图）

难点：本项目的城市名是**简称**（北京、杭州、巴音郭楞州），而源数据是**全称**
      （北京市、杭州市、巴音郭楞蒙古自治州），直接匹配命中率很低，必须做规则匹配。

匹配顺序：
  1. 原名精确匹配
  2. 加行政后缀（市/地区/盟/自治州）
  3. 前两字 + 后缀的模糊匹配（处理"伊犁哈萨克州"→"伊犁哈萨克自治州"这类）
  4. 仍匹配不上 → 标记 UNMATCHED，交给人工补

输出：data/city_coords.csv         城市坐标表（342 行）
      data/city_coords_unmatched.csv  需要人工核对的清单

用法：
    python src/storage/build_city_coords.py
    python src/storage/build_city_coords.py --cross 2024
"""
import argparse
import json
import os

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SOURCE_URL = ("https://raw.githubusercontent.com/zhuyf8899/"
              "China_City_Geolocation_List/master/geo.txt")

SUFFIXES = ["市", "地区", "盟", "自治州", "新区", "特别行政区"]


def load_source(cache_path):
    """下载并解析源数据（约 180KB），结果缓存到本地避免重复请求。"""
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    print("下载坐标源数据 ...")
    resp = requests.get(SOURCE_URL, timeout=60)
    resp.raise_for_status()
    data = json.loads(resp.text.encode("utf-8").decode("unicode_escape"))
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    return data


def match_city(city, keys):
    """返回 (匹配到的全称, 匹配类型)，匹配不上返回 (None, 'UNMATCHED')。"""
    if city in keys:
        return city, "exact"

    for suffix in SUFFIXES:
        candidate = city + suffix
        if candidate in keys:
            return candidate, "suffix"

    # 简称 → 全称：同前两字、以行政后缀结尾
    stem = city[:2]
    candidates = [k for k in keys
                  if k.startswith(stem) and any(k.endswith(s) for s in SUFFIXES)]
    if len(candidates) == 1:
        return candidates[0], "fuzzy"
    if len(candidates) > 1:
        # 优先取最短的（更可能是地级市而不是某个区）
        candidates.sort(key=len)
        return candidates[0], "fuzzy-ambiguous"
    return None, "UNMATCHED"


def main():
    parser = argparse.ArgumentParser(description="生成城市坐标表")
    parser.add_argument("--parquet", default=os.path.join(ROOT, "data", "processed", "china_air_2024.parquet"))
    parser.add_argument("--out", default=os.path.join(ROOT, "data", "city_coords.csv"))
    parser.add_argument("--cache", default=os.path.join(ROOT, "data", "city_geo_source.json"))
    args = parser.parse_args()

    print(f"读取城市列表：{args.parquet}")
    cities = sorted(pd.read_parquet(args.parquet, columns=["city"]).city.unique())
    print(f"待匹配城市：{len(cities)} 个")

    source = load_source(args.cache)
    keys = list(source)
    key_set = set(keys)

    rows, unmatched, ambiguous = [], [], []
    for city in cities:
        matched, kind = match_city(city, key_set)
        if matched is None:
            unmatched.append(city)
            rows.append({"city": city, "full_name": "", "lat": None, "lon": None,
                         "match_type": "UNMATCHED"})
            continue
        lat = float(str(source[matched]["lat"]).strip())
        lon = float(str(source[matched]["lng"]).strip())
        rows.append({"city": city, "full_name": matched, "lat": round(lat, 4),
                     "lon": round(lon, 4), "match_type": kind})
        if kind.startswith("fuzzy"):
            ambiguous.append((city, matched, kind))

    df = pd.DataFrame(rows)

    # 人工补录覆盖（源站点缺失或匹配错误的城市）
    manual_path = os.path.join(os.path.dirname(args.out), "city_coords_manual.csv")
    if os.path.exists(manual_path):
        manual = pd.read_csv(manual_path, encoding="utf-8-sig")
        fix = {r.city: (float(r.lat), float(r.lon), str(getattr(r, "note", "")))
               for r in manual.itertuples(index=False)}
        for idx, row in df.iterrows():
            if row.city in fix:
                lat, lon, note = fix[row.city]
                df.at[idx, "lat"] = round(lat, 4)
                df.at[idx, "lon"] = round(lon, 4)
                df.at[idx, "match_type"] = "manual"
                df.at[idx, "full_name"] = row.city if not row.full_name else row.full_name
        print(f"已应用人工补录：{len(fix)} 条（{manual_path}）")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    df.to_csv(args.out, index=False, encoding="utf-8-sig")

    stats = df.match_type.value_counts().to_dict()
    print("\n匹配结果：")
    for kind, cnt in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"  {kind:16s} {cnt}")

    print(f"\n已写出：{args.out}")

    if unmatched:
        path = os.path.join(os.path.dirname(args.out), "city_coords_unmatched.csv")
        pd.DataFrame({"city": unmatched}).to_csv(path, index=False, encoding="utf-8-sig")
        print(f"需要人工补坐标：{len(unmatched)} 个 → {path}")
        print("  " + "、".join(unmatched))

    if ambiguous:
        print(f"\n模糊匹配（建议抽查）：{len(ambiguous)} 个")
        for city, matched, kind in ambiguous[:20]:
            print(f"  {city} → {matched} ({kind})")


if __name__ == "__main__":
    main()
