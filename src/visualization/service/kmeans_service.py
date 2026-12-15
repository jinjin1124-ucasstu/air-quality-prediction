"""K-Means 聚类结果业务层：结果组装 + TTL 缓存。

数据口径（来自环节三 K-Means 交付，前端必须遵守）：
- 最优 k=2（silhouette=0.4933 最高），全库统一用 2 簇结果；
- 簇 0 = 低污染稳定簇（avg AQI 39.83），簇 1 = 高污染波动簇（avg AQI 66.19）；
- 特征为样本期均值口径，不是实时监测数据。
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple

from config.settings import settings
from dao.kmeansDao import KmeansDao
from service.cache import TTLCache
from service.errors import DashboardError

# 簇业务含义（与交付 README 一致）
CLUSTER_LABELS = {
    0: "低污染稳定簇",
    1: "高污染波动簇",
}


def _f(value) -> Optional[float]:
    return None if value is None else float(value)


class KmeansService:
    def __init__(self, dao: Optional[KmeansDao] = None,
                 cache: Optional[TTLCache] = None):
        self.dao = dao or KmeansDao()
        self.cache = cache or TTLCache(settings.cache_ttl_seconds)

    def _cached(self, key: str, loader: Callable, force: bool = False) -> Tuple[Any, bool]:
        if not force:
            value, hit = self.cache.get(key)
            if hit:
                return value, True
        value = loader()
        self.cache.set(key, value)
        return value, False

    # ------------------------------------------------------------------
    # /api/kmeans/eval：k=2~8 聚类效果评估
    # ------------------------------------------------------------------
    def evaluation(self, force: bool = False) -> Tuple[Dict, bool]:
        def load():
            rows = self.dao.evaluation()
            if not rows:
                raise DashboardError("kmeans_evaluation 表为空，请先执行 load_kmeans.sql")
            items = [{"k": r["k"],
                      "silhouette": _f(r["silhouette"]),
                      "wssse": _f(r["wssse"])} for r in rows]
            best = max(items, key=lambda x: x["silhouette"])
            return {
                "best_k": best["k"],
                "best_silhouette": best["silhouette"],
                "best_wssse": best["wssse"],
                "note": "轮廓系数越大越好，WSSSE 越小越好；本项目按轮廓系数选定 k",
                "rows": items,
            }

        return self._cached("kmeans:eval", load, force)

    # ------------------------------------------------------------------
    # /api/kmeans/cities：342 城市散点数据（可选按簇过滤）
    # ------------------------------------------------------------------
    def cities(self, cluster: Optional[int], force: bool = False) -> Tuple[Dict, bool]:
        if cluster is not None and cluster not in CLUSTER_LABELS:
            raise DashboardError(f"cluster 仅支持 0 / 1，收到：{cluster}")

        key = f"kmeans:cities:{cluster}"

        def load():
            rows = self.dao.cities(cluster=cluster)
            if not rows:
                raise DashboardError("kmeans_city_cluster 表为空，请先执行 load_kmeans.sql")

            points = [{
                "city": r["city"],
                "aqi": _f(r["aqi"]),
                "pm25_24h": _f(r["pm25_24h"]),
                "pm10_24h": _f(r["pm10_24h"]),
                "so2_24h": _f(r["so2_24h"]),
                "no2_24h": _f(r["no2_24h"]),
                "co_24h": _f(r["co_24h"]),
                "o3_8h": _f(r["o3_8h"]),
                "cluster": r["cluster"],
            } for r in rows]

            clusters = []
            for c in sorted({p["cluster"] for p in points}):
                sub = [p for p in points if p["cluster"] == c]
                clusters.append({
                    "cluster": c,
                    "label": CLUSTER_LABELS.get(c, f"簇 {c}"),
                    "city_count": len(sub),
                })

            return {
                "total_cities": len(points),
                "clusters": clusters,
                "note": "特征为样本期均值；AQI 与各项污染物均为城市级平均",
                "points": points,
            }

        return self._cached(key, load, force)

    # ------------------------------------------------------------------
    # /api/kmeans/profile：簇画像（城市数 + 污染物统计）
    # ------------------------------------------------------------------
    def profiles(self, force: bool = False) -> Tuple[Dict, bool]:
        def load():
            rows = self.dao.profiles()
            if not rows:
                raise DashboardError("kmeans_city_cluster 表为空，请先执行 load_kmeans.sql")

            items = []
            for r in rows:
                item = {
                    "cluster": r["cluster"],
                    "label": CLUSTER_LABELS.get(r["cluster"], f"簇 {r['cluster']}"),
                    "city_count": r["city_count"],
                    "aqi": {"avg": _f(r["avg_aqi"]), "min": _f(r["min_aqi"]),
                            "max": _f(r["max_aqi"])},
                }
                for k in ("pm25_24h", "pm10_24h", "so2_24h", "no2_24h", "co_24h"):
                    item[k] = {"avg": _f(r[f"avg_{k}"]), "min": _f(r[f"min_{k}"]),
                               "max": _f(r[f"max_{k}"])}
                item["o3_8h"] = {"avg": _f(r["avg_o3_8h"]), "min": _f(r["min_o3_8h"]),
                                 "max": _f(r["max_o3_8h"])}
                items.append(item)

            return {
                "cluster_count": len(items),
                "note": "各污染物按簇内城市均值口径统计（min/max 为城市级极值）",
                "clusters": items,
            }

        return self._cached("kmeans:profile", load, force)
