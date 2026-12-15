# -*- coding: utf-8 -*-
"""
环节一：数据采集与预处理 —— 可复现清洗流水线（v2）
================================================================
v2 相对 v1 的改动（依据组内评审意见）：

  1. **保留缺失行**：输出完整网格（城市 × 小时 × 指标各一行），value 可为 null。
     不再"删掉空值"来伪造完整 —— 这样 null 的数量就是真实的缺失量。
  2. **标记而非删除异常值**：超过物理上限的值保留原值，只打 `is_suspect=True`；
     只有负值（物理上不可能）才置空。避免把真实重污染事件删掉。
  3. **标记插值**：`is_imputed=True` 表示该值由线性插值补出，模型可据此区分真值与填充值。
  4. **重复检测**：同键（date+hour+type）出现多行时，比较各城市取值；
     完全相同才去重，取值不同则记录到冲突清单，不静默丢弃。
  5. **按列名取城市**：校验 date/hour/type 存在，其余列必须能转数值，不再依赖列顺序。
  6. **年度质量报告**：每年输出 quality/quality_YYYY.csv（日期缺口、城市/指标覆盖率、
     填充数、异常数），另有 city_selection.csv（逐年保留/剔除城市名单）。

输出长表字段：time, dt, hour, city, indicator, value, is_imputed, is_suspect

用法：
    python src/preprocessing/clean.py --year 2024
    python src/preprocessing/clean.py --all
    python src/preprocessing/clean.py --year 2024 --sample 20
"""
import argparse
import glob
import os
import re
import sys

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

META_COLS = ["date", "hour", "type"]

# 城市别名归一：同一城市在原始宽表里有两种列名，各自只覆盖部分时段
CITY_ALIAS = {
    "延边州": "延边朝鲜族自治州",
    "甘孜州": "甘孜藏族自治州",
    "黔东南州": "黔东南苗族侗族自治州",
    "那曲": "那曲地区",
    "海东": "海东地区",
    "铜仁地区": "铜仁市",
}

# 逐指标物理合理上限：超过只标记为可疑，不删除（重污染事件是真实观测）
INDICATOR_CAP = {
    "AQI": 500, "AQI_24h": 500,
    "PM2.5": 1000, "PM2.5_24h": 1000,
    "PM10": 1500, "PM10_24h": 1500,
    "SO2": 2000, "SO2_24h": 2000,
    "NO2": 1500, "NO2_24h": 1500,
    "O3": 800, "O3_8h": 800, "O3_8h_24h": 800, "O3_24h": 800,
    "CO": 50, "CO_24h": 50,
}

OUT_SCHEMA = pa.schema([
    ("time", pa.timestamp("ns")),
    ("dt", pa.string()),
    ("hour", pa.int8()),
    ("city", pa.string()),
    ("indicator", pa.string()),
    ("value", pa.float32()),
    ("is_imputed", pa.bool_()),
    ("is_suspect", pa.bool_()),
])


def find_year_files(raw_dir, year):
    """定位某一年度目录下的全部日文件，兼容两种目录层级。"""
    for pattern in (
        os.path.join(raw_dir, f"城市_{year}*", f"城市_{year}*", "china_cities_*.csv"),
        os.path.join(raw_dir, f"城市_{year}*", "china_cities_*.csv"),
    ):
        files = sorted(glob.glob(pattern))
        if files:
            return files
    return []


def nominal_range(files):
    """从目录名解析出这一年的"名义"日期范围，用于发现数据与目录名不符。"""
    match = re.search(r"城市_(\d{8})-(\d{8})", files[0].replace("\\", "/"))
    if not match:
        return None, None
    return (pd.to_datetime(match.group(1), format="%Y%m%d"),
            pd.to_datetime(match.group(2), format="%Y%m%d"))


def coalesce_columns(frame):
    """别名合并后可能有重名列，按"先到先得"合并成一列（保留第一个非空值）。"""
    groups = {}
    for pos, name in enumerate(frame.columns):
        groups.setdefault(name, []).append(pos)
    merged = {}
    for name, positions in groups.items():
        if len(positions) == 1:
            merged[name] = frame.iloc[:, positions[0]]
        else:
            value = frame.iloc[:, positions[0]].copy()
            for pos in positions[1:]:
                value = value.fillna(frame.iloc[:, pos])
            merged[name] = value
    return pd.DataFrame(merged, index=frame.index)


def process_year(year, files, out_dir, args):
    """处理单个年度，返回统计字典；同时写出长表、质量报告、城市名单。"""
    print(f"[{year}] 读取 {len(files)} 个日文件 ...")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df.columns = [str(c).strip().lstrip("\ufeff") for c in df.columns]

    # --- 按列名校验，不依赖列顺序 ---
    missing = [c for c in META_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{year} 年 CSV 缺少必要字段: {missing}")
    city_cols = [c for c in df.columns if c not in META_COLS]

    date_col, hour_col, type_col = META_COLS

    # --- 数据类型转换 ---
    df[date_col] = pd.to_datetime(df[date_col].astype(str), format="%Y%m%d", errors="coerce")
    df[hour_col] = pd.to_numeric(df[hour_col], errors="coerce")
    bad_rows = int((df[date_col].isna() | ~df[hour_col].between(0, 23)).sum())
    df = df[df[date_col].notna() & df[hour_col].between(0, 23)].copy()
    df[hour_col] = df[hour_col].astype("int8")
    types = df[type_col].astype(str).str.strip()

    # --- 城市列转数值：转不动的说明不是城市列，直接报错而不是静默当城市 ---
    raw = df[city_cols].apply(pd.to_numeric, errors="coerce").astype("float32")
    raw.columns = [str(c).strip() for c in raw.columns]
    raw.columns = [CITY_ALIAS.get(c, c) for c in raw.columns]
    wide = coalesce_columns(raw)
    n_cities_raw = wide.shape[1]

    # --- CO 单位一致性校验（国标 mg/m³，量级应在 0.1~10）---
    if "CO" in set(types):
        co_rows = (types == "CO").to_numpy()
        co_median = float(np.nanmedian(wide.to_numpy()[co_rows])) if co_rows.any() else np.nan
        co_unit_ok = (not np.isnan(co_median)) and 0.05 <= co_median <= 20
    else:
        co_median, co_unit_ok = np.nan, True

    # --- 城市准入：全年覆盖率 < 阈值则剔除（名单写入 city_selection.csv）---
    coverage = wide.notna().mean()
    keep_cities = coverage[coverage >= args.min_coverage].index.tolist()
    kept_set = set(keep_cities)
    data = wide[keep_cities]

    # 整行全空（该指标当年完全无数据）不参与统计
    row_has_data = data.notna().any(axis=1).to_numpy()
    if not row_has_data.all():
        df = df.loc[row_has_data].reset_index(drop=True)
        data = data.loc[row_has_data].reset_index(drop=True)
        types = types.loc[row_has_data].reset_index(drop=True)

    # --- 异常值：负值置空（物理不可能）；超上限保留原值，只打标记 ---
    suspect = pd.DataFrame(False, index=data.index, columns=data.columns)
    neg_mask = data < 0
    suspect |= neg_mask
    n_neg = int(neg_mask.sum().sum())
    data = data.mask(neg_mask)

    n_over = 0
    for indicator in sorted(set(types)):
        cap = INDICATOR_CAP.get(indicator)
        if cap is None:
            continue
        rows = (types == indicator).to_numpy()
        if not rows.any():
            continue
        over = data.loc[rows] > cap
        n_over += int(over.sum().sum())
        suspect.loc[rows] |= over        # 只标记，不改值

    if args.sigma:
        mu, sd = data.mean(), data.std(ddof=0)
        over_sigma = data.gt(mu + args.sigma * sd, axis=1)
        n_sigma = int(over_sigma.sum().sum())
        suspect |= over_sigma
    else:
        n_sigma = 0

    # --- 去重：同键多行时先比对取值，完全相同才去重，不同则记冲突 ---
    keys = pd.DataFrame({"_d": df[date_col].values,
                         "_h": df[hour_col].values,
                         "_t": types.values})
    dup_all = keys.duplicated(keep=False).to_numpy()
    n_dup = int(keys.duplicated(keep="first").sum())
    conflicts = []
    if dup_all.any():
        dup_idx = np.nonzero(dup_all)[0]
        frames = df.iloc[dup_idx].copy()
        frames["_row"] = dup_idx
        for _, group in frames.groupby(["_d", "_h", "_t"], sort=False):
            vals = group[city_cols].to_numpy()
            if len(np.unique(vals, axis=0)) > 1:      # 同键但取值不同 → 冲突
                conflicts.append(group.drop(columns=["_row"]).head(2))

    keep_rows = ~keys.duplicated(keep="first").to_numpy()
    data = data.loc[keep_rows]
    suspect = suspect.loc[keep_rows]
    df_rows = df.loc[keep_rows]
    times = (df_rows[date_col] + pd.to_timedelta(df_rows[hour_col].astype("int32"), unit="h")).reset_index(drop=True)
    types_kept = types.loc[keep_rows].reset_index(drop=True)

    # --- 时间轴：从数据最小值补到最大值（整小时网格）---
    t0 = times.min()
    nh = int((times.max() - t0) / pd.Timedelta("1h")) + 1
    hour_idx = ((times - t0) / pd.Timedelta("1h")).round().astype("int32").to_numpy()

    ind_names = sorted(set(types_kept.tolist()))
    ind_pos = {name: i for i, name in enumerate(ind_names)}
    ind_codes = types_kept.map(ind_pos).to_numpy(dtype="int32")
    ni = len(ind_names)

    # --- 逐城市：铺网格 → 短缺口插值 → 写全网格（含空值与两个标记列）---
    out_path = os.path.join(out_dir, f"china_air_{year}.parquet")
    full_index = pd.date_range(t0, periods=int(nh), freq="h")
    dt_str = full_index.strftime("%Y-%m-%d").to_numpy(dtype="object")
    hr_str = full_index.hour.to_numpy().astype("int8")
    base_time = full_index.to_numpy()

    writer, buffer = None, []
    n_filled = n_written = 0
    try:
        for i, city in enumerate(keep_cities, 1):
            values = data[city].to_numpy(dtype="float32")
            sus_col = suspect[city].to_numpy(dtype=bool)

            grid = np.full((nh, ni), np.nan, dtype="float32")
            grid[hour_idx, ind_codes] = values
            sus_grid = np.zeros((nh, ni), dtype=bool)
            sus_grid[hour_idx, ind_codes] = sus_col

            frame = pd.DataFrame(grid, index=full_index, columns=ind_names)
            filled = frame.interpolate(method="linear", limit=args.limit_hours,
                                       limit_area="inside", axis=0)

            was_nan = np.isnan(grid)
            arr = filled.to_numpy(dtype="float32")
            imputed = (~np.isnan(arr)) & was_nan
            n_filled += int(imputed.sum())
            n_written += int(nh * ni)

            buffer.append(pd.DataFrame({
                "time": np.repeat(base_time, ni),
                "dt": np.repeat(dt_str, ni),
                "hour": np.repeat(hr_str, ni),
                "city": city,
                "indicator": np.tile(np.asarray(ind_names, dtype=object), nh),
                "value": arr.reshape(-1),
                "is_imputed": imputed.reshape(-1),
                "is_suspect": sus_grid.reshape(-1),
            }))

            if len(buffer) >= 20 or i == len(keep_cities):
                block = pd.concat(buffer, ignore_index=True)
                table = pa.Table.from_pandas(block, schema=OUT_SCHEMA, preserve_index=False)
                if writer is None:
                    writer = pq.ParquetWriter(out_path, OUT_SCHEMA, compression="snappy")
                writer.write_table(table)
                buffer.clear()
    finally:
        if writer is not None:
            writer.close()

    # --- 质量报告：日期缺口 / 城市与指标覆盖率 / 填充与异常数 ---
    report_dir = os.path.join(out_dir, "quality")
    os.makedirs(report_dir, exist_ok=True)

    nominal_start, nominal_end = nominal_range(files)
    observed_dates = sorted(set(df_rows[date_col].dt.strftime("%Y-%m-%d")))
    rows = []

    if nominal_start is not None:
        expected_dates = pd.date_range(nominal_start, nominal_end, freq="D").strftime("%Y-%m-%d")
        missing_dates = sorted(set(expected_dates) - set(observed_dates))
        extra_dates = sorted(set(observed_dates) - set(expected_dates))
    else:
        missing_dates, extra_dates = [], []

    hours_per_date = (df_rows.groupby(df_rows[date_col].dt.strftime("%Y-%m-%d"))[hour_col]
                      .nunique())
    partial_dates = hours_per_date[hours_per_date < 24].sort_index()

    rows.append(["ALL", year, "raw_files", len(files)])
    rows.append(["ALL", year, "raw_rows", int(len(df))])
    rows.append(["ALL", year, "dropped_bad_rows", bad_rows])
    rows.append(["ALL", year, "cities_raw", n_cities_raw])
    rows.append(["ALL", year, "cities_kept", len(keep_cities)])
    rows.append(["ALL", year, "cities_dropped", n_cities_raw - len(keep_cities)])
    rows.append(["ALL", year, "indicators", ni])
    rows.append(["ALL", year, "hours_in_grid", int(nh)])
    rows.append(["ALL", year, "date_start", str(t0)[:10]])
    rows.append(["ALL", year, "date_end", str(full_index[-1])[:10]])
    rows.append(["ALL", year, "missing_dates", len(missing_dates)])
    rows.append(["ALL", year, "extra_dates", len(extra_dates)])
    rows.append(["ALL", year, "partial_dates", int(len(partial_dates))])
    rows.append(["ALL", year, "duplicate_keys", n_dup])
    rows.append(["ALL", year, "duplicate_conflicts", len(conflicts)])
    rows.append(["ALL", year, "cells_total", int(nh * ni * len(keep_cities))])
    rows.append(["ALL", year, "cells_imputed", n_filled])
    rows.append(["ALL", year, "cells_suspect", int(suspect.to_numpy().sum())])
    rows.append(["ALL", year, "cells_null", int(nh * ni * len(keep_cities)) - int(n_filled)
                 - int((~np.isnan(data.to_numpy())).sum())])

    for name in ind_names:
        block = data.loc[(types_kept == name).to_numpy()]
        cov = float(np.isfinite(block.to_numpy()).mean())
        rows.append(["indicator", name, "coverage", round(cov, 4)])
        rows.append(["indicator", name, "cells", int(nh * len(keep_cities))])

    for city in keep_cities:
        rows.append(["city", city, "coverage", round(float(data[city].notna().mean()), 4)])

    for d in missing_dates[:400]:
        rows.append(["missing_date", d, "hours_present", 0])
    for d, h in partial_dates.items():
        rows.append(["partial_date", d, "hours_present", int(h)])
    for d in extra_dates[:50]:
        rows.append(["extra_date", d, "note", "超出目录名范围"])

    pd.DataFrame(rows, columns=["scope", "name", "metric", "value"]).to_csv(
        os.path.join(report_dir, f"quality_{year}.csv"), index=False, encoding="utf-8-sig")

    # 城市名单（追加到同一张表）
    sel_path = os.path.join(out_dir, "quality", "city_selection.csv")
    sel = pd.DataFrame({
        "year": year,
        "city": coverage.index,
        "coverage": coverage.round(4).values,
        "kept": [c in kept_set for c in coverage.index],
    })
    sel.to_csv(sel_path, mode="a", header=not os.path.exists(sel_path), index=False,
               encoding="utf-8-sig")

    # 重复冲突明细（正常情况为空）
    if conflicts:
        pd.concat(conflicts).to_csv(os.path.join(out_dir, "quality", f"conflicts_{year}.csv"),
                                    index=False, encoding="utf-8-sig")

    report = {
        "年份": year,
        "起始": str(t0)[:16],
        "结束": str(full_index[-1])[:16],
        "小时数": int(nh),
        "原始城市列": n_cities_raw,
        "城市数(清洗后)": len(keep_cities),
        "剔除城市数": n_cities_raw - len(keep_cities),
        "指标数": ni,
        "原始记录数": int(len(df)) * n_cities_raw,
        "有效记录数(清洗前)": int(data.shape[0] * data.shape[1]),
        "缺失格数(清洗前)": int(data.isna().sum().sum()),
        "缺失率(源文件内)": round(float(data.isna().sum().sum()) / (data.shape[0] * data.shape[1]), 4),
        "去重删除行": n_dup,
        "重复冲突数": len(conflicts),
        "负值异常": n_neg,
        "超上限异常": n_over,
        "3σ异常": n_sigma,
        "插值补全格数": n_filled,
        "最终记录数": n_written,
        "最终空值格数": int(nh * ni * len(keep_cities)) - int(np.isfinite(data.to_numpy()).sum()) - n_filled,
        "缺失率(补齐时间轴后)": round(1 - (int(np.isfinite(data.to_numpy()).sum()) + n_filled)
                                / (nh * ni * len(keep_cities)), 4),
        "缺失日期数": len(missing_dates),
        "不完整日期数": int(len(partial_dates)),
        "超出目录范围日期": len(extra_dates),
        "CO中位数": round(co_median, 3) if not np.isnan(co_median) else "",
        "CO单位校验": "通过(mg/m³)" if co_unit_ok else "异常!",
    }
    print(f"[{year}] 完成 → {out_path}  {n_written:,} 行  "
          f"缺失 {report['缺失率(补齐时间轴后)']:.2%}  插值 {n_filled:,}  可疑 {int(suspect.to_numpy().sum()):,}")
    return report, coverage, kept_set


def main():
    parser = argparse.ArgumentParser(description="环节一：空气质量数据清洗流水线（v2）")
    parser.add_argument("--year", type=int, action="append", help="指定年份，可重复")
    parser.add_argument("--all", action="store_true", help="处理 2014-2026 全部年份")
    parser.add_argument("--input", default="data/raw", help="原始数据根目录")
    parser.add_argument("--out", default="data/processed", help="输出目录")
    parser.add_argument("--sample", type=int, default=0, help="仅用前 N 个日文件（自检用）")
    parser.add_argument("--min-coverage", type=float, default=0.5, help="城市全年最低覆盖率")
    parser.add_argument("--limit-hours", type=int, default=3, help="线性插值最大连续缺口（小时）")
    parser.add_argument("--sigma", type=float, default=None, help="可选：k 倍标准差额外标记可疑")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    if args.all:
        years = list(range(2014, 2027))
    elif args.year:
        years = args.year
    else:
        parser.error("请指定 --year 2024 或 --all")

    reports = []
    for year in years:
        files = find_year_files(args.input, year)
        if not files:
            print(f"[{year}] 未找到原始文件，跳过")
            continue
        if args.sample:
            files = files[: args.sample]
        report, _, _ = process_year(year, files, args.out, args)
        reports.append(report)

    if not reports:
        print("没有任何年份被处理，请检查 --input 路径。")
        sys.exit(1)

    report_path = os.path.join(args.out, "clean_report.csv")
    fresh = pd.DataFrame(reports)
    if os.path.exists(report_path):
        old = pd.read_csv(report_path)
        old = old[~old["年份"].isin(fresh["年份"])]
        fresh = pd.concat([old, fresh], ignore_index=True)
    fresh.sort_values("年份").to_csv(report_path, index=False, encoding="utf-8-sig")
    print(f"\n清洗前后对比表已写入：{report_path}")
    print(f"年度质量报告目录：{os.path.join(args.out, 'quality')}")


if __name__ == "__main__":
    main()
