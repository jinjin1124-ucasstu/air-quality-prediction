# -*- coding: utf-8 -*-
"""
实时采集脚本（答辩演示 / 加分项）
==============================
功能：调用 Open-Meteo 免费公开接口，采集若干个城市的实时空气质量与气象数据，
      保存为 CSV，用于演示"数据采集 -> 落盘"的完整数据管道。

数据来源：https://open-meteo.com/   （公开免费接口，无需 API Key）
输出文件：data/collect/air_quality_live_YYYYMMDD.csv

说明：
  - 本项目主体数据是离线 CNEMC 历史数据集（通过 git 拉取），本脚本用于
    演示"实时采集"能力，作为答辩时可运行的加分项。
  - 输出字段：city, date, hour, aqi_eaqi, level_eaqi, pm2_5, pm10, so2,
    no2, o3, co, temp, humi, wind_speed, pressure。
  - 【重要】Open-Meteo 只提供**欧洲 AQI（EAQI）**，不是中国 AQI（HJ 633-2012）。
    两者分级阈值完全不同（例如 PM2.5=139 μg/m³ 时 EAQI≈100，而中国 AQI≈183），
    因此本脚本的列名写成 aqi_eaqi / level_eaqi，避免与主体数据里的中国 AQI 混用。
    若要得到中国 AQI，需用六项污染物浓度按 HJ 633-2012 的分段线性公式自行计算。
  - 依赖：requests（Anaconda base 环境已自带）。
"""

import csv
import os
import sys
from datetime import datetime

import requests

# 演示城市及其经纬度（可自行增删）
CITIES = {
    "北京": (39.90, 116.41),
    "上海": (31.23, 121.47),
    "广州": (23.13, 113.26),
    "沈阳": (41.80, 123.43),
}

# Open-Meteo 两个接口地址
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

# 输出字段到 Open-Meteo 接口字段名的映射
POLLUTANTS = {
    "pm2_5": "pm2_5",
    "pm10": "pm10",
    "so2": "sulphur_dioxide",
    "no2": "nitrogen_dioxide",
    "o3": "ozone",
    "co": "carbon_monoxide",
}


def get_level_eaqi(eaqi):
    """按欧洲 AQI（EAQI）六段划分给出等级，仅用于演示，不等价于中国 AQI 等级"""
    if eaqi is None:
        return "无数据"
    if eaqi <= 20:
        return "优"
    if eaqi <= 40:
        return "良"
    if eaqi <= 60:
        return "轻度污染"
    if eaqi <= 80:
        return "中度污染"
    if eaqi <= 100:
        return "重度污染"
    return "严重污染"


def fetch_city(name, lat, lon):
    """采集单个城市当前时刻的空气质量与气象数据，返回一行字典"""
    air_params = {
        "latitude": lat,
        "longitude": lon,
        "current": "european_aqi," + ",".join(POLLUTANTS.values()),
    }
    wea_params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,surface_pressure",
    }

    resp_air = requests.get(AIR_URL, params=air_params, timeout=15)
    resp_air.raise_for_status()
    air_cur = resp_air.json()["current"]

    resp_wea = requests.get(WEATHER_URL, params=wea_params, timeout=15)
    resp_wea.raise_for_status()
    wea_cur = resp_wea.json()["current"]

    ts = air_cur["time"]
    eaqi = air_cur["european_aqi"]
    co = air_cur["carbon_monoxide"]
    return {
        "city": name,
        "date": ts[:10],
        "hour": ts[11:13],
        "aqi_eaqi": eaqi,
        "level_eaqi": get_level_eaqi(eaqi),
        "pm2_5": air_cur["pm2_5"],
        "pm10": air_cur["pm10"],
        "so2": air_cur["sulphur_dioxide"],
        "no2": air_cur["nitrogen_dioxide"],
        "o3": air_cur["ozone"],
        # Open-Meteo 的 CO 单位为 µg/m³，文章口径为 mg/m³，故除以 1000 统一单位
        "co": round(co / 1000.0, 3) if co is not None else None,
        "temp": wea_cur["temperature_2m"],
        "humi": wea_cur["relative_humidity_2m"],
        "wind_speed": wea_cur["wind_speed_10m"],
        "pressure": wea_cur["surface_pressure"],
    }


def main():
    rows = []
    for city, (lat, lon) in CITIES.items():
        try:
            row = fetch_city(city, lat, lon)
            rows.append(row)
            print(f"[OK] {city}: EAQI={row['aqi_eaqi']}, PM2.5={row['pm2_5']}")
        except Exception as e:
            print(f"[失败] {city}: {e}")

    if not rows:
        print("所有城市采集失败，请检查网络后重试。")
        sys.exit(1)

    # 输出字段顺序（与文章字段一致）
    fields = ["city", "date", "hour", "aqi_eaqi", "level_eaqi", "pm2_5", "pm10",
              "so2", "no2", "o3", "co", "temp", "humi", "wind_speed", "pressure"]

    os.makedirs("data/collect", exist_ok=True)
    out_file = os.path.join(
        "data/collect", f"air_quality_live_{datetime.now():%Y%m%d}.csv")

    with open(out_file, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n采集完成，共 {len(rows)} 条，已保存到：{out_file}")


if __name__ == "__main__":
    main()
