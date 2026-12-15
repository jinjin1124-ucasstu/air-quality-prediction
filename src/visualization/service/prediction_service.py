"""预测结果业务层：参数校验 + TTL 缓存。

数据口径（来自环节三交付表，前端图例必须遵守）：
- prediction_result 为城市月度 AQI 随机森林模型的测试集输出
  （339 城 × 2025 全年 12 个月，ts 存当月首日），不是全历史重算；
- model_eval 中 city=all 为全城统一模型指标（random_forest 与
  baseline_lag1 各 train/val/test 三行），test + selected=1 为正式结果；
- 图例应写「测试集：真实值 vs 预测值」，不要写成「全时段预报」。
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple

from config.settings import settings
from dao.predictionDao import PredictionDao
from service.cache import TTLCache
from service.errors import DashboardError


class PredictionService:
    def __init__(self, dao: Optional[PredictionDao] = None,
                 cache: Optional[TTLCache] = None):
        self.dao = dao or PredictionDao()
        self.cache = cache or TTLCache(settings.cache_ttl_seconds)

    def _cached(self, key: str, loader: Callable, force: bool = False) -> Tuple[Any, bool]:
        if not force:
            value, hit = self.cache.get(key)
            if hit:
                return value, True
        value = loader()
        self.cache.set(key, value)
        return value, False

    def cities(self, force: bool = False) -> Tuple[List[str], bool]:
        """有预测结果的城市列表（339 个，DISTINCT 全表扫较慢，走缓存）。"""
        return self._cached("pred:cities", self.dao.available_cities, force)

    @staticmethod
    def _eval_row(row: Dict) -> Dict:
        return {
            "stage": row["stage"],
            "model_name": row["model_name"],
            "rmse": None if row["rmse"] is None else float(row["rmse"]),
            "mae": None if row.get("mae") is None else float(row["mae"]),
            "r2": None if row["r2"] is None else float(row["r2"]),
            "train_rows": row["train_rows"],
            "test_rows": row["test_rows"],
            "selected": bool(row["selected"]),
            "params": row["params"],
        }

    def series(self, city: str, target: str, agg: str = "day",
               force: bool = False) -> Tuple[Dict, bool]:
        agg = (agg or "day").lower()
        if agg not in ("day", "hour"):
            raise DashboardError(f"agg 仅支持 day / hour，收到：{agg}")

        key = f"pred:{city}:{target}:{agg}"

        def load():
            cities = self.dao.available_cities()
            if city not in cities:
                raise DashboardError(
                    "暂无该城市的预测结果，可选：" + ("、".join(cities) or "（表为空）")
                )
            targets = self.dao.targets_for(city)
            if target not in targets:
                raise DashboardError(
                    f"城市「{city}」暂无目标「{target}」的预测结果，可选：{'、'.join(targets)}"
                )

            rows = self.dao.daily_series(city, target) if agg == "day" \
                else self.dao.hourly_series(city, target)
            points = []
            for row in rows:
                ts = row["d"] if agg == "day" else row["ts"]
                points.append({
                    "date": ts.isoformat() if agg == "day"
                            else ts.isoformat(timespec="minutes"),
                    "y_true": None if row["y_true"] is None else float(row["y_true"]),
                    "y_pred": None if row["y_pred"] is None else float(row["y_pred"]),
                })

            eval_rows = self.dao.eval_rows(city, target)
            test_eval = next((r for r in eval_rows if r["stage"] == "test"
                              and r["model_name"] == "random_forest"), None)
            baseline_test = next((r for r in eval_rows if r["stage"] == "test"
                                  and r["model_name"] == "baseline_lag1"), None)

            return {
                "city": city,
                "target": target,
                "agg": agg,
                "model": (test_eval or {}).get("model_name"),
                "point_count": len(points),
                "range": {
                    "start": points[0]["date"],
                    "end": points[-1]["date"],
                } if points else None,
                "note": "测试集：真实值 vs 预测值（2025 年 1–12 月逐月，339 城月度 AQI 预测，非全时段预报）",
                "metrics": None if test_eval is None else {
                    "rmse": float(test_eval["rmse"]),
                    "mae": None if test_eval.get("mae") is None else float(test_eval["mae"]),
                    "r2": float(test_eval["r2"]),
                    "train_rows": test_eval["train_rows"],
                    "test_rows": test_eval["test_rows"],
                    "baseline_rmse": None if baseline_test is None
                                     else float(baseline_test["rmse"]),
                    "baseline_r2": None if baseline_test is None
                                   else float(baseline_test["r2"]),
                },
                "points": points,
                "eval": [self._eval_row(r) for r in eval_rows],
            }

        return self._cached(key, load, force)
