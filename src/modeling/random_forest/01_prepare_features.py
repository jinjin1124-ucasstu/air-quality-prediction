# -*- coding: utf-8 -*-
"""
01_prepare_features.py

环节三 / 随机森林：从 Hive DWS 城市月度指标（或本地清洗明细聚合）构造特征。

目标：用历史月数据预测「下一个月」城市平均 AQI（防泄漏：预测 M 月只能用 M-1 及更早）。

特征（对齐方案）：
  AQI_lag1/2/3，PM25/PM10/SO2/NO2/CO/O3_lag1，近 3 月滚动均值，month，city（后续 One-Hot）

用法（仓库根目录）：
  /home/ubuntu/software/aqi-ml/bin/python \
    src/modeling/random_forest/01_prepare_features.py
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    ANALYSIS_YEARS,
    FEATURE_PATH,
    INDICATOR_MAP,
    LOCAL_DWS_DIR,
    MONTHLY_LONG_PATH,
    PROCESSED_DIR,
    ensure_dirs,
)


def _hdfs_available(path: str) -> bool:
    try:
        from subprocess import run

        r = run(
            ["hdfs", "dfs", "-test", "-e", path.replace("hdfs://localhost:9000", "")],
            capture_output=True,
            timeout=8,
        )
        return r.returncode == 0
    except Exception:
        return False


def load_dws_long_from_hdfs() -> pa.Table | None:
    """优先读 HDFS DWS（与 K-Means 同学同一入口）。"""
    hdfs_path = "hdfs://localhost:9000/warehouse/air/dws/city_month_indicator"
    if not _hdfs_available(hdfs_path):
        print("[info] HDFS DWS 不可用，跳过")
        return None
    try:
        from pyspark.sql import SparkSession
        from pyspark.sql import functions as F

        spark = (
            SparkSession.builder.appName("rf_prepare_dws")
            .config("spark.sql.session.timeZone", "UTC")
            .getOrCreate()
        )
        df = (
            spark.read.parquet(hdfs_path)
            .filter(F.col("year").isin(*ANALYSIS_YEARS))
            .filter(F.col("indicator").isin(*list(INDICATOR_MAP.keys())))
            .select("city", "year", "month", "indicator", "avg_value", "record_count")
        )
        pdf = df.toPandas()
        spark.stop()
        if pdf.empty:
            return None
        table = pa.Table.from_pandas(pdf, preserve_index=False)
        print(f"[info] 从 HDFS DWS 读取 {table.num_rows} 行")
        return table
    except Exception as exc:
        print(f"[warn] HDFS DWS 读取失败：{exc}")
        return None


def load_dws_long_from_local_orc() -> pa.Table | None:
    """本地 warehouse 仅有部分年时作为补充（当前常只有 2024）。"""
    if not os.path.isdir(LOCAL_DWS_DIR):
        return None
    # ORC 需 Spark；这里仅探测是否有多分区，不做强依赖
    years = [
        d.replace("stat_year=", "").replace("year=", "")
        for d in os.listdir(LOCAL_DWS_DIR)
        if d.startswith("stat_year=") or d.startswith("year=")
    ]
    print(f"[info] 本地 DWS 分区年：{years or '无'}")
    return None


def aggregate_from_processed() -> pa.Table:
    """
    从 data/processed/china_air_YYYY.parquet 聚合为城市×月×指标均值，
    口径对齐 DWS：排除 is_suspect，保留插补；指标与 K-Means 一致。
    """
    wanted = set(INDICATOR_MAP.keys())
    # key: (city, year, month, indicator) -> [sum, count]
    acc: dict[tuple, list] = defaultdict(lambda: [0.0, 0])

    for year in ANALYSIS_YEARS:
        path = os.path.join(PROCESSED_DIR, f"china_air_{year}.parquet")
        if not os.path.exists(path):
            raise FileNotFoundError(f"缺少清洗数据：{path}")
        print(f"[info] 聚合 {path}")
        pf = pq.ParquetFile(path)
        cols = ["dt", "city", "indicator", "value", "is_suspect"]
        for i in range(pf.num_row_groups):
            rg = pf.read_row_group(i, columns=cols)
            ind = rg.column("indicator")
            mask_ind = pc.is_in(ind, value_set=pa.array(list(wanted)))
            suspect = rg.column("is_suspect")
            # is_suspect 可能为 null；只要不是 True 即保留
            mask_ok = pc.invert(pc.fill_null(suspect, False))
            value = rg.column("value")
            mask_val = pc.is_valid(value)
            mask = pc.and_(pc.and_(mask_ind, mask_ok), mask_val)
            if not pc.any(mask).as_py():
                continue
            filtered = rg.filter(mask)
            cities = filtered.column("city").to_pylist()
            indicators = filtered.column("indicator").to_pylist()
            dts = filtered.column("dt").to_pylist()
            values = filtered.column("value").to_pylist()
            for city, indicator, dt, val in zip(cities, indicators, dts, values):
                if not dt or len(dt) < 7:
                    continue
                y, m = dt[:4], dt[5:7]
                if y != year:
                    continue
                key = (city, y, m, indicator)
                acc[key][0] += float(val)
                acc[key][1] += 1
            if (i + 1) % 10 == 0:
                print(f"  ... row_group {i + 1}/{pf.num_row_groups}")

    cities, years, months, indicators, avgs, counts = [], [], [], [], [], []
    for (city, y, m, ind), (s, c) in acc.items():
        if c <= 0:
            continue
        cities.append(city)
        years.append(y)
        months.append(m)
        indicators.append(ind)
        avgs.append(s / c)
        counts.append(c)

    table = pa.table(
        {
            "city": cities,
            "year": years,
            "month": months,
            "indicator": indicators,
            "avg_value": avgs,
            "record_count": counts,
        }
    )
    print(f"[info] 月度长表行数：{table.num_rows}")
    return table


def long_to_feature_table(long_tbl: pa.Table):
    """宽表化 + 连续月滞后 + 滚动特征；label = 当月 AQI（由历史特征预测）。"""
    import pandas as pd

    pdf = long_tbl.to_pandas()
    pdf["indicator_col"] = pdf["indicator"].map(INDICATOR_MAP)
    pdf = pdf.dropna(subset=["indicator_col"])
    wide = (
        pdf.pivot_table(
            index=["city", "year", "month"],
            columns="indicator_col",
            values="avg_value",
            aggfunc="first",
        )
        .reset_index()
    )
    wide.columns.name = None
    for col in INDICATOR_MAP.values():
        if col not in wide.columns:
            wide[col] = pd.NA

    wide["year_i"] = wide["year"].astype(int)
    wide["month_i"] = wide["month"].astype(int)
    wide["ym_idx"] = wide["year_i"] * 12 + (wide["month_i"] - 1)
    wide = wide.sort_values(["city", "ym_idx"]).reset_index(drop=True)

    g = wide.groupby("city", sort=False)
    for lag in (1, 2, 3):
        wide[f"AQI_lag{lag}"] = g["AQI"].shift(lag)
        wide[f"_ym_lag{lag}"] = g["ym_idx"].shift(lag)

    for pol in ("PM25", "PM10", "SO2", "NO2", "CO", "O3"):
        wide[f"{pol}_lag1"] = g[pol].shift(1)

    # 近 3 个月滚动（不含当月，用 lag1~lag3 均值，避免泄漏）
    wide["AQI_roll3"] = wide[["AQI_lag1", "AQI_lag2", "AQI_lag3"]].mean(axis=1)
    wide["PM25_roll3"] = (
        g["PM25"].shift(1) + g["PM25"].shift(2) + g["PM25"].shift(3)
    ) / 3.0
    wide["PM10_roll3"] = (
        g["PM10"].shift(1) + g["PM10"].shift(2) + g["PM10"].shift(3)
    ) / 3.0

    # 连续月约束：ym_idx - lag_k == k
    cont = (
        (wide["ym_idx"] - wide["_ym_lag1"] == 1)
        & (wide["ym_idx"] - wide["_ym_lag2"] == 2)
        & (wide["ym_idx"] - wide["_ym_lag3"] == 3)
    )
    wide["label"] = wide["AQI"]
    wide["month"] = wide["month_i"].astype(float)
    # 注意：year 从 parquet 读出来可能是整型，pandas 3.x 不再支持 int + str 自动转字符串，
    # 这里显式转 str；后面的 split 划分也是按 "2022"/"2023" 字符串比较的。
    wide["pred_year"] = wide["year"].astype(str)
    wide["pred_month"] = wide["month_i"].map(lambda x: f"{int(x):02d}")
    wide["year_month"] = wide["pred_year"] + "-" + wide["pred_month"]

    feat_cols = [
        "AQI_lag1",
        "AQI_lag2",
        "AQI_lag3",
        "PM25_lag1",
        "PM10_lag1",
        "SO2_lag1",
        "NO2_lag1",
        "CO_lag1",
        "O3_lag1",
        "AQI_roll3",
        "PM25_roll3",
        "PM10_roll3",
        "month",
    ]
    keep = ["city", "year", "year_month", "pred_year", "pred_month", "label"] + feat_cols
    out = wide.loc[cont, keep].dropna(subset=["label"] + feat_cols).copy()
    out["split"] = out["pred_year"].map(
        lambda y: "train"
        if y in ("2022", "2023")
        else "val"
        if y == "2024"
        else "test"
        if y == "2025"
        else "other"
    )
    out = out[out["split"] != "other"]
    print("[info] 特征表行数：", len(out))
    print(out["split"].value_counts().to_string())
    return out


def main():
    parser = argparse.ArgumentParser(description="构造随机森林月度 AQI 特征表")
    parser.add_argument(
        "--force-processed",
        action="store_true",
        help="强制从 data/processed 聚合，不尝试 HDFS",
    )
    args = parser.parse_args()
    ensure_dirs()

    long_tbl = None
    if not args.force_processed:
        long_tbl = load_dws_long_from_hdfs()
        if long_tbl is None:
            load_dws_long_from_local_orc()

    if long_tbl is None:
        print("[info] 使用本地清洗明细聚合为 DWS 月度口径")
        long_tbl = aggregate_from_processed()

    pq.write_table(long_tbl, MONTHLY_LONG_PATH)
    print(f"[ok] 月度长表 -> {MONTHLY_LONG_PATH}")

    feat = long_to_feature_table(long_tbl)
    feat_table = pa.Table.from_pandas(feat, preserve_index=False)
    pq.write_table(feat_table, FEATURE_PATH)
    print(f"[ok] 特征表 -> {FEATURE_PATH}")


if __name__ == "__main__":
    main()
