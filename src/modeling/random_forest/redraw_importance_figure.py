# -*- coding: utf-8 -*-
"""仅根据 feature_importance.csv 重画重要性图（无需 Spark）。"""

from __future__ import annotations

import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import FIGURE_DIR, IMPORTANCE_CSV, ensure_dirs
from importlib import import_module

# 复用 04 中的绘图逻辑
mod = import_module("04_predict_aqi") if False else None


def main():
    # 直接 import 同目录模块名以数字开头不便，内联调用文件内函数
    import importlib.util

    path = os.path.join(os.path.dirname(__file__), "04_predict_aqi.py")
    spec = importlib.util.spec_from_file_location("rf04", path)
    rf04 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rf04)

    ensure_dirs()
    if not os.path.exists(IMPORTANCE_CSV):
        raise FileNotFoundError(IMPORTANCE_CSV)

    rows = []
    with open(IMPORTANCE_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append(
                {"feature": row["feature"], "importance": float(row["importance"])}
            )

    out = os.path.join(FIGURE_DIR, "feature_importance.png")
    rf04.save_importance_plot(rows, out)
    print("[done]")


if __name__ == "__main__":
    main()
