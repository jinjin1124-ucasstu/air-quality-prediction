# -*- coding: utf-8 -*-
"""
环节二：把清洗后的 parquet 导出成 Hive 可加载的"按日分区"CSV
================================================================
为什么需要这一步：
    Hive 的 LOAD DATA 按分区加载最方便，而我们的清洗结果是"一年一个
    parquet 文件"。本脚本按 dt 拆成
        data/hive/ods/dt=YYYY-MM-DD/data.csv
    并自动生成对应的 LOAD DATA 语句（load_ods.sql），一次性加载全部分区。

用法：
    python src/storage/export_hive_ods.py --year 2024 --months 1-3
    python src/storage/export_hive_ods.py --year 2024 --months all

产出：
    data/hive/ods/dt=YYYY-MM-DD/data.csv
    data/hive/load_ods.sql
"""
import argparse
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def parse_months(text):
    if text.strip().lower() == "all":
        return list(range(1, 13))
    months = set()
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            months.update(range(int(a), int(b) + 1))
        elif part:
            months.add(int(part))
    return sorted(months)


def main():
    parser = argparse.ArgumentParser(description="导出 Hive ODS 分区 CSV")
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--months", default="1-3")
    parser.add_argument("--parquet", default=None, help="默认 data/processed/china_air_<year>.parquet")
    parser.add_argument("--out", default=os.path.join(PROJECT_ROOT, "data", "hive"))
    parser.add_argument("--container-root", default="/data/hive",
                        help="Hive 容器内看到的本目录路径（挂载点）")
    args = parser.parse_args()

    parquet_path = args.parquet or os.path.join(PROJECT_ROOT, "data", "processed", f"china_air_{args.year}.parquet")
    if not os.path.exists(parquet_path):
        raise SystemExit(f"找不到 {parquet_path}，请先运行 src/preprocessing/clean.py --year {args.year}")

    # 只取指定月份：Hive 演示数据量控制在千万行以内，避免单机内存吃紧
    months = parse_months(args.months)
    print(f"读取 {parquet_path}")
    df = pd.read_parquet(parquet_path, columns=["dt", "hour", "city", "indicator",
                                               "value", "is_imputed", "is_suspect"])
    df["month"] = df["dt"].str[5:7].astype("int8")
    df = df[df["month"].isin(months)].drop(columns=["month"])
    df = df.rename(columns={"dt": "date_str"})
    # 布尔标记转 1/0：Hive 的 LOAD DATA 对 True/False 字符串解析不可靠
    df["is_imputed"] = df["is_imputed"].astype("int8")
    df["is_suspect"] = df["is_suspect"].astype("int8")
    print(f"取 {months[0]}~{months[-1]} 月，共 {len(df):,} 行")

    ods_root = os.path.join(args.out, "ods")
    os.makedirs(ods_root, exist_ok=True)
    statements = [
        "-- 由 src/storage/export_hive_ods.py 自动生成，请勿手工修改",
        "-- 用法：beeline -u jdbc:hive2://localhost:10000 -n hive -p hive -f load_ods.sql",
        "USE air_quality;",
        "",
    ]
    # 按 dt 逐日切分：Hive 外部表按 dt 分区，一个目录就是一个分区
    for dt, block in df.groupby("date_str", sort=True):
        block = block.sort_values(["hour", "indicator", "city"])
        folder = os.path.join(ods_root, f"dt={dt}")
        os.makedirs(folder, exist_ok=True)
        # 每个分区一个 data.csv，首行带表头（ODS 表已设 skip.header.line.count=1）
        csv_path = os.path.join(folder, "data.csv")
        # 空值写成空字段，Hive 会解析成 NULL（不能写 0，否则会被当成真实观测）
        block[["date_str", "hour", "city", "indicator", "value",
               "is_imputed", "is_suspect"]].to_csv(
            csv_path, index=False, encoding="utf-8", float_format="%.2f", na_rep=""
        )
        container_path = f"{args.container_root.rstrip('/')}/ods/dt={dt}/data.csv"
        statements.append(
            f"LOAD DATA LOCAL INPATH '{container_path}' "
            f"INTO TABLE ods_air_quality PARTITION (dt='{dt}');"
        )

    # 生成 LOAD 语句时用容器内路径，宿主机路径在容器里不存在
    load_sql = os.path.join(args.out, "load_ods.sql")
    with open(load_sql, "w", encoding="utf-8") as fh:
        fh.write("\n".join(statements) + "\n")

    partitions = df["date_str"].nunique()
    print(f"已导出 {partitions} 个日分区 → {ods_root}")
    print(f"已生成加载脚本 → {load_sql}")


if __name__ == "__main__":
    main()
