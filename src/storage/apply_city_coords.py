# -*- coding: utf-8 -*-
"""
环节二：把 data/city_coords.csv 里的坐标写进 MySQL 的 dim_city
================================================================
用途：人工改了坐标之后，不必重灌 1000 万行事实表，只更新维表即可。

用法：
    python src/storage/apply_city_coords.py --dry-run   # 只看会改哪些，不动库
    python src/storage/apply_city_coords.py             # 实际写入
"""
import argparse
import os

import pandas as pd
import pymysql

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def main():
    parser = argparse.ArgumentParser(description="把城市坐标写入 MySQL dim_city")
    parser.add_argument("--coords", default=os.path.join(ROOT, "data", "city_coords.csv"))
    parser.add_argument("--host", default=os.environ.get("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.environ.get("MYSQL_USER", "root"))
    parser.add_argument("--password", default=os.environ.get("MYSQL_PASSWORD", "123456"))
    parser.add_argument("--database", default="air_quality")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    coords = pd.read_csv(args.coords, encoding="utf-8-sig")
    coords = coords.dropna(subset=["lat", "lon"])
    print(f"坐标表：{len(coords)} 行（{args.coords}）")

    conn = pymysql.connect(
        host=args.host, port=args.port, user=args.user, password=args.password,
        database=args.database, charset="utf8mb4", autocommit=False,
    )
    cur = conn.cursor()

    cur.execute("SELECT city_name, lat, lon FROM dim_city")
    db = {name: (lat, lon) for name, lat, lon in cur.fetchall()}

    # 表里可能还没有 lat/lon 列
    for col in ("lat", "lon"):
        cur.execute(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema=%s AND table_name='dim_city' AND column_name=%s",
            (args.database, col),
        )
        if cur.fetchone()[0] == 0:
            if args.dry_run:
                print(f"[dry-run] 需要新增列 {col}")
            else:
                cur.execute(f"ALTER TABLE dim_city ADD COLUMN {col} DECIMAL(8,4) NULL")
                print(f"已新增列 {col}")

    to_update, missing_in_db, unchanged = [], [], 0
    for row in coords.itertuples(index=False):
        if row.city not in db:
            missing_in_db.append(row.city)
            continue
        old = db[row.city]
        new = (round(float(row.lat), 4), round(float(row.lon), 4))
        if old[0] is not None and old[1] is not None and \
                float(old[0]) == new[0] and float(old[1]) == new[1]:
            unchanged += 1
            continue
        to_update.append((new[0], new[1], row.city))

    print(f"待更新：{len(to_update)} 个   已一致：{unchanged} 个   库中不存在：{len(missing_in_db)} 个")

    if missing_in_db:
        print("  [提示] 这些城市不在 dim_city 里（可能尚未导入该年份数据）：")
        print("   " + "、".join(missing_in_db[:30]) + (" ..." if len(missing_in_db) > 30 else ""))

    if args.dry_run:
        for lat, lon, city in to_update[:20]:
            print(f"  [dry-run] {city} -> ({lat}, {lon})")
        print("\n未写入。去掉 --dry-run 才会真正更新。")
    elif to_update:
        cur.executemany("UPDATE dim_city SET lat=%s, lon=%s WHERE city_name=%s", to_update)
        conn.commit()
        print(f"已更新 {len(to_update)} 行")

    cur.execute("SELECT COUNT(*), COUNT(lat) FROM dim_city")
    total, with_coord = cur.fetchone()
    print(f"dim_city：{total} 行，其中 {with_coord} 行有坐标")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
