# -*- coding: utf-8 -*-
"""
环节一（补充）：回补历史气象数据（供环节三/四做气象特征）
================================================================
数据源：Open-Meteo Archive API（ERA5 再分析，免费、无需 Key）
        https://archive-api.open-meteo.com/v1/archive

为什么需要：参考项目的预测特征有四类（时间 / 滞后 / 气象 / 滚动统计），
本项目的空气质量数据里**没有气象字段**，不做这一步，环节三/四只能做三类特征。

输出：
    data/weather/weather_YYYY.parquet
    字段：city, time, dt, hour, temp_c, rh_pct, wind_ms, wind_dir_deg, pressure_hpa
    粒度：城市 × 小时，与空气质量长表一一对应（可直接按 city + time 关联）

特性：
    · 按城市缓存，中断后重跑会跳过已下载的城市（断点续传）
    · 失败自动重试 3 次（指数退避），不中断整体流程
    · 全程约 340 个请求、120 MB 流量、15 分钟左右

用法：
    python src/crawler/fetch_weather.py --year 2024 --limit 3     # 先试 3 个城市
    python src/crawler/fetch_weather.py --year 2024               # 全量
"""
import argparse
import os
import time

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
API = "https://archive-api.open-meteo.com/v1/archive"

HOURLY = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "surface_pressure",
]

# 输出字段名（中文项目里用英文列名，便于 Hive/MySQL 建表）
RENAME = {
    "temperature_2m": "temp_c",
    "relative_humidity_2m": "rh_pct",
    "wind_speed_10m": "wind_ms",
    "wind_direction_10m": "wind_dir_deg",
    "surface_pressure": "pressure_hpa",
}


def fetch_city(city, lat, lon, year, cache_dir, retries=3):
    """取一个城市整年的逐小时气象数据，带本地缓存。"""
    # 按城市缓存：中断后重跑会跳过已下载的城市，不用从头再来
    cache = os.path.join(cache_dir, f"{city}_{year}.parquet")
    if os.path.exists(cache):
        return pd.read_parquet(cache), "cached"

    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": f"{year}-01-01",
        "end_date": f"{year}-12-31",
        "hourly": ",".join(HOURLY),
        "timezone": "Asia/Shanghai",
        "wind_speed_unit": "ms",   # 默认 km/h，这里统一成 m/s
    }

    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(API, params=params, timeout=90)
            if resp.status_code == 429:          # 触发限流
                wait = 10 * attempt
                print(f"    [限流] {city} 等待 {wait}s 重试")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            # 接口默认返回 km/h，用 wind_speed_unit=ms 统一成 m/s，与国内气象口径一致
            data = resp.json()["hourly"]
            frame = pd.DataFrame({
                "time": pd.to_datetime(data["time"]),
                **{RENAME[k]: data[k] for k in HOURLY},
            })
            frame.insert(0, "city", city)
            frame["dt"] = frame["time"].dt.strftime("%Y-%m-%d")
            frame["hour"] = frame["time"].dt.hour.astype("int8")
            frame = frame[["city", "time", "dt", "hour", "temp_c", "rh_pct",
                           "wind_ms", "wind_dir_deg", "pressure_hpa"]]
            frame.to_parquet(cache, index=False)
            return frame, "ok"
        except Exception as exc:
            if attempt == retries:
                return None, f"fail: {exc}"
            time.sleep(2 * attempt)
    return None, "fail: 429"


def main():
    parser = argparse.ArgumentParser(description="回补 Open-Meteo 历史气象数据")
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--coords", default=os.path.join(ROOT, "data", "city_coords.csv"))
    parser.add_argument("--out", default=None, help="默认 data/weather/weather_<year>.parquet")
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 个城市（调试用）")
    parser.add_argument("--sleep", type=float, default=0.3, help="每个城市之间的停顿（秒）")
    args = parser.parse_args()

    out_path = args.out or os.path.join(ROOT, "data", "weather", f"weather_{args.year}.parquet")
    cache_dir = args.cache_dir or os.path.join(ROOT, "data", "weather", "cache")
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    coords = pd.read_csv(args.coords, encoding="utf-8-sig").dropna(subset=["lat", "lon"])
    if args.limit:
        coords = coords.head(args.limit)
    total = len(coords)
    print(f"待采集：{total} 个城市 × {args.year} 年逐小时")

    frames, failed = [], []
    t0 = time.time()
    for i, row in enumerate(coords.itertuples(index=False), 1):
        frame, status = fetch_city(row.city, float(row.lat), float(row.lon), args.year, cache_dir)
        if frame is None:
            failed.append((row.city, status))
            print(f"[{i}/{total}] {row.city} 失败：{status}")
        else:
            frames.append(frame)
            if i % 20 == 0 or status == "ok":
                print(f"[{i}/{total}] {row.city} {status}，已用时 {time.time() - t0:.0f}s")
        if status != "cached":
            time.sleep(args.sleep)

    if not frames:
        raise SystemExit("没有任何城市采集成功")

    # 合并后按 城市 + 时间 排序，方便与空气质量长表按 (city, time) 关联
    merged = pd.concat(frames, ignore_index=True)
    merged = merged.sort_values(["city", "time"]).reset_index(drop=True)
    merged.to_parquet(out_path, index=False)

    print(f"\n完成：{len(merged):,} 行，{merged.city.nunique()} 个城市")
    print(f"时间范围：{merged.time.min()} ~ {merged.time.max()}")
    print(f"输出：{out_path}（{os.path.getsize(out_path) / 1024 / 1024:.1f} MB）")
    print(f"总耗时：{(time.time() - t0) / 60:.1f} 分钟")
    if failed:
        print(f"\n失败 {len(failed)} 个：")
        for city, reason in failed[:20]:
            print(f"  {city}: {reason}")


if __name__ == "__main__":
    main()
