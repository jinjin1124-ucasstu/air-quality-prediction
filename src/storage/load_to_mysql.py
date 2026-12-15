# -*- coding: utf-8 -*-
"""
环节二：把清洗后的长表导入 MySQL（星型模型结果库）
================================================================
流程：读 parquet → 截取指定月份 → 建库建表 → 清空事实表
      → 写 TSV → LOAD DATA LOCAL INFILE 批量导入 → 建索引 → 校验行数

相比 pandas.to_sql 逐批 INSERT，LOAD DATA 的速度通常快 10 倍以上，
千万行数据从“几十分钟”降到“一到两分钟”。

用法：
    python src/storage/load_to_mysql.py                     # 默认导 2024 年 1-3 月
    python src/storage/load_to_mysql.py --months 1-6        # 导 2024 上半年
    python src/storage/load_to_mysql.py --months all        # 导 2024 全年
    python src/storage/load_to_mysql.py --password 你的密码

连接信息也可用环境变量覆盖：MYSQL_HOST / MYSQL_PORT / MYSQL_USER / MYSQL_PASSWORD
"""
import argparse
import os
import time

import pandas as pd
import pymysql
from sqlalchemy import create_engine

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

BATCH_INSERT_COLUMNS = ["date_key", "hour", "city_id", "indicator", "value",
                        "is_imputed", "is_suspect"]


def parse_months(text):
    """支持 '1-3'、'1,2,3'、'all' 三种写法。"""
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


def run_sql_file(cursor, path, ignore_errors=False):
    """逐条执行 SQL 文件；ignore_errors=True 时单条失败继续（用于索引重复等场景）。"""
    with open(path, "r", encoding="utf-8") as fh:
        sql = fh.read()
    for statement in [s.strip() for s in sql.split(";")]:
        lines = [ln for ln in statement.splitlines() if not ln.strip().startswith("--")]
        body = "\n".join(lines).strip()
        if not body:
            continue
        try:
            cursor.execute(body)
        except Exception as exc:
            if not ignore_errors:
                raise
            print(f"      [跳过] {str(exc)[:80]}")


INDEX_NAMES = ["idx_date", "idx_city", "idx_ind", "idx_city_ind", "idx_ind_city", "idx_ind_val"]


def drop_indexes(cursor):
    """导入前先删索引：边导边维护索引会让 LOAD DATA 慢一个数量级。"""
    for name in INDEX_NAMES:
        try:
            cursor.execute(f"ALTER TABLE fact_air_quality DROP INDEX {name}")
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="导入空气质量清洗结果到 MySQL 星型模型")
    parser.add_argument("--parquet", default=os.path.join(PROJECT_ROOT, "data", "processed", "china_air_2024.parquet"))
    parser.add_argument("--months", default="1-3", help="导入月份，如 1-3 / 1,2,3 / all")
    parser.add_argument("--host", default=os.environ.get("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.environ.get("MYSQL_USER", "root"))
    parser.add_argument("--password", default=os.environ.get("MYSQL_PASSWORD", "123456"))
    parser.add_argument("--db", default="air_quality")
    parser.add_argument("--keep-data", action="store_true", help="不清空事实表，直接追加")
    args = parser.parse_args()

    months = parse_months(args.months)
    t_start = time.time()

    # ---------- 1. 读取清洗结果 ----------
    print(f"[1/7] 读取 {args.parquet}")
    df = pd.read_parquet(args.parquet, columns=["dt", "hour", "city", "indicator",
                                               "value", "is_imputed", "is_suspect"])
    df["month"] = df["dt"].str[5:7].astype("int8")
    df = df[df["month"].isin(months)].copy()
    df["date_key"] = df["dt"].str.replace("-", "", regex=False).astype("int32")
    print(f"      取 {months[0]}~{months[-1]} 月，共 {len(df):,} 行")

    # ---------- 2. 建库建表 ----------
    conn = pymysql.connect(
        host=args.host, port=args.port, user=args.user, password=args.password,
        charset="utf8mb4", local_infile=True, autocommit=False,
    )
    cur = conn.cursor()
    try:
        cur.execute("SET GLOBAL local_infile = 1")
    except Exception as exc:  # 权限不足时不影响后续（服务端可能已开启）
        print(f"      [提示] 无法设置 local_infile：{exc}")

    print("[2/7] 执行建表脚本 schema.sql，并删除旧索引")
    run_sql_file(cur, os.path.join(HERE, "mysql", "schema.sql"))
    drop_indexes(cur)
    conn.commit()

    # ---------- 3. 清空事实表与城市维（保证可重复执行） ----------
    if not args.keep_data:
        print("[3/7] 清空 fact_air_quality / dim_city")
        cur.execute("TRUNCATE TABLE fact_air_quality")
        cur.execute("TRUNCATE TABLE dim_city")

    # ---------- 4. 维度表 ----------
    print("[4/7] 写入维度表")
    cities = pd.DataFrame({"city_name": sorted(df["city"].unique())})

    # 城市坐标（供地图可视化）：由 src/storage/build_city_coords.py 生成
    coord_path = os.path.join(PROJECT_ROOT, "data", "city_coords.csv")
    if os.path.exists(coord_path):
        coords = pd.read_csv(coord_path, encoding="utf-8-sig").set_index("city")
        cities["lat"] = cities["city_name"].map(coords["lat"])
        cities["lon"] = cities["city_name"].map(coords["lon"])
        missing = int(cities["lat"].isna().sum())
        if missing:
            print(f"      [提示] {missing} 个城市没有坐标，lat/lon 置空（可补 data/city_coords_manual.csv）")
        cur.executemany(
            "INSERT INTO dim_city (city_name, lat, lon) VALUES (%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE lat=VALUES(lat), lon=VALUES(lon)",
            [(r.city_name, None if pd.isna(r.lat) else float(r.lat),
              None if pd.isna(r.lon) else float(r.lon)) for r in cities.itertuples(index=False)],
        )
    else:
        print("      [提示] 未找到 data/city_coords.csv，跳过经纬度（可运行 build_city_coords.py 生成）")
        cur.executemany(
            "INSERT IGNORE INTO dim_city (city_name) VALUES (%s)",
            [(name,) for name in cities["city_name"]],
        )
    cur.execute("SELECT city_id, city_name FROM dim_city")
    city_map = {name: cid for cid, name in cur.fetchall()}

    dates = pd.to_datetime(pd.Series(sorted(df["date_key"].unique())).astype(str), format="%Y%m%d")
    dim_date_rows = [
        (int(d.strftime("%Y%m%d")), d.date(), int(d.year), int(d.month), int(d.day), int(d.weekday()))
        for d in dates
    ]
    cur.executemany(
        "INSERT INTO dim_date (date_key, date_value, year, month, day, weekday) "
        "VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE date_value=VALUES(date_value)",
        dim_date_rows,
    )
    conn.commit()
    print(f"      城市 {len(city_map)} 个，日期 {len(dim_date_rows)} 天")

    # ---------- 5. LOAD DATA 批量导入 ----------
    print("[5/7] 生成 TSV 并批量导入")
    fact = pd.DataFrame({
        "date_key": df["date_key"].values,
        "hour": df["hour"].values,
        "city_id": df["city"].map(city_map).values,
        "indicator": df["indicator"].values,
        "value": df["value"].values,
        "is_imputed": df["is_imputed"].astype("int8").values,
        "is_suspect": df["is_suspect"].astype("int8").values,
    })
    del df

    tmp_path = os.path.join(PROJECT_ROOT, "data", "processed", "_mysql_load.tsv").replace("\\", "/")
    fact.to_csv(tmp_path, sep="\t", header=False, index=False, na_rep="\\N", float_format="%.2f")

    load_sql = (
        f"LOAD DATA LOCAL INFILE '{tmp_path}' INTO TABLE fact_air_quality "
        "CHARACTER SET utf8mb4 "
        "FIELDS TERMINATED BY '\\t' LINES TERMINATED BY '\\n' "
        "(date_key, hour, city_id, indicator, value, is_imputed, is_suspect)"
    )
    t0 = time.time()
    try:
        cur.execute(load_sql)
        conn.commit()
        print(f"      LOAD DATA 完成，耗时 {time.time() - t0:.1f}s")
    except Exception as exc:
        print(f"      [警告] LOAD DATA 失败（{exc}），回退到批量 INSERT（会慢很多）")
        conn.rollback()
        engine = create_engine(
            f"mysql+pymysql://{args.user}:{args.password}@{args.host}:{args.port}/{args.db}?charset=utf8mb4"
        )
        fact[BATCH_INSERT_COLUMNS].to_sql(
            "fact_air_quality", engine, if_exists="append", index=False, chunksize=20000
        )

    # ---------- 6. 建索引 ----------
    print("[6/7] 建索引（千万行约 1~2 分钟）")
    t0 = time.time()
    run_sql_file(cur, os.path.join(HERE, "mysql", "indexes.sql"), ignore_errors=True)
    conn.commit()
    print(f"      索引完成，耗时 {time.time() - t0:.1f}s")

    # ---------- 7. 校验 ----------
    print("[7/7] 校验")
    cur.execute("SELECT COUNT(*) FROM fact_air_quality")
    fact_rows = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM dim_city")
    city_rows = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM dim_date")
    date_rows = cur.fetchone()[0]
    print(f"      dim_city = {city_rows} 行")
    print(f"      dim_date = {date_rows} 行")
    print(f"      fact_air_quality = {fact_rows:,} 行")
    print(f"      本次写入 = {len(fact):,} 行")
    print(f"\n总耗时 {(time.time() - t_start) / 60:.1f} 分钟")

    cur.close()
    conn.close()
    if os.path.exists(tmp_path):
        os.remove(tmp_path)


if __name__ == "__main__":
    main()
