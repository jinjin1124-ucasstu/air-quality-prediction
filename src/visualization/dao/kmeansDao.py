"""K-Means 聚类结果数据访问层（环节三交付表：kmeans_evaluation /
kmeans_city_cluster；簇画像由 city_cluster 现场聚合，不再单独建表）。

复用 dashboardDao 的 get_connection（每次查询独立连接 + DictCursor）。
"""

from __future__ import annotations

from typing import Dict, List

from dao.dashboardDao import get_connection


class KmeansDao:
    """只负责 SQL；校验与组装放在 service 层。"""

    def __init__(self, connection_factory=get_connection):
        self._connection_factory = connection_factory

    def evaluation(self) -> List[Dict]:
        """k=2~8 的聚类效果评估，按 k 升序。"""
        sql = """
            SELECT k, silhouette, wssse
            FROM kmeans_evaluation
            ORDER BY k
        """
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchall()

    def cities(self, cluster: int = None) -> List[Dict]:
        """342 城市特征 + 簇标签，按 AQI 降序；可选按簇过滤。"""
        sql = """
            SELECT city, aqi, pm25_24h, pm10_24h, so2_24h,
                   no2_24h, co_24h, o3_8h, cluster
            FROM kmeans_city_cluster
            {where}
            ORDER BY aqi DESC
        """
        params: tuple = ()
        where = ""
        if cluster is not None:
            where = "WHERE cluster = %s"
            params = (cluster,)
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(sql.format(where=where), params)
                return cur.fetchall()

    def profiles(self) -> List[Dict]:
        """簇画像（城市数 + 7 项污染物统计），按簇标签升序。

        不再保存 kmeans_cluster_profile 汇总副本：由 city_cluster 的 342 行
        现场 GROUP BY cluster 聚合，字段名/顺序与原画像表完全一致，
        保持 service 层组装逻辑与前端返回结构不变。
        """
        sql = """
            SELECT cluster, COUNT(*) AS city_count,
                   ROUND(AVG(aqi), 3) AS avg_aqi,
                   ROUND(MIN(aqi), 3) AS min_aqi,
                   ROUND(MAX(aqi), 3) AS max_aqi,
                   ROUND(AVG(pm25_24h), 3) AS avg_pm25_24h,
                   ROUND(MIN(pm25_24h), 3) AS min_pm25_24h,
                   ROUND(MAX(pm25_24h), 3) AS max_pm25_24h,
                   ROUND(AVG(pm10_24h), 3) AS avg_pm10_24h,
                   ROUND(MIN(pm10_24h), 3) AS min_pm10_24h,
                   ROUND(MAX(pm10_24h), 3) AS max_pm10_24h,
                   ROUND(AVG(so2_24h), 3) AS avg_so2_24h,
                   ROUND(MIN(so2_24h), 3) AS min_so2_24h,
                   ROUND(MAX(so2_24h), 3) AS max_so2_24h,
                   ROUND(AVG(no2_24h), 3) AS avg_no2_24h,
                   ROUND(MIN(no2_24h), 3) AS min_no2_24h,
                   ROUND(MAX(no2_24h), 3) AS max_no2_24h,
                   ROUND(AVG(co_24h), 3) AS avg_co_24h,
                   ROUND(MIN(co_24h), 3) AS min_co_24h,
                   ROUND(MAX(co_24h), 3) AS max_co_24h,
                   ROUND(AVG(o3_8h), 3) AS avg_o3_8h,
                   ROUND(MIN(o3_8h), 3) AS min_o3_8h,
                   ROUND(MAX(o3_8h), 3) AS max_o3_8h
            FROM kmeans_city_cluster
            GROUP BY cluster
            ORDER BY cluster
        """
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchall()
