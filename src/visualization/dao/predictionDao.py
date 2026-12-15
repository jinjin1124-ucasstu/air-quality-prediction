"""预测结果数据访问层（环节三交付表：model_eval / prediction_result）。

复用 dashboardDao 的 get_connection（每次查询独立连接 + DictCursor）。
"""

from __future__ import annotations

from typing import Dict, List

from dao.dashboardDao import get_connection


class PredictionDao:
    """只负责 SQL；校验与组装放在 service 层。"""

    def __init__(self, connection_factory=get_connection):
        self._connection_factory = connection_factory

    def available_cities(self) -> List[str]:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT DISTINCT city FROM prediction_result ORDER BY city")
                return [r["city"] for r in cur.fetchall()]

    def targets_for(self, city: str) -> List[str]:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT DISTINCT target FROM prediction_result "
                    "WHERE city = %s ORDER BY target",
                    (city,),
                )
                return [r["target"] for r in cur.fetchall()]

    def daily_series(self, city: str, target: str) -> List[Dict]:
        """按 DATE(ts) 聚合。月度数据 ts 存当月首日，聚合后即每月一个点。"""
        sql = """
            SELECT DATE(ts) AS d,
                   ROUND(AVG(y_true), 2) AS y_true,
                   ROUND(AVG(y_pred), 2) AS y_pred
            FROM prediction_result
            WHERE city = %s AND target = %s
            GROUP BY DATE(ts)
            ORDER BY DATE(ts)
        """
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (city, target))
                return cur.fetchall()

    def hourly_series(self, city: str, target: str) -> List[Dict]:
        """原始粒度点（月度数据即逐月 12 个点）。"""
        sql = """
            SELECT ts,
                   ROUND(y_true, 2) AS y_true,
                   ROUND(y_pred, 2) AS y_pred
            FROM prediction_result
            WHERE city = %s AND target = %s
            ORDER BY ts
        """
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (city, target))
                return cur.fetchall()

    def eval_rows(self, city: str, target: str) -> List[Dict]:
        sql = """
            SELECT stage, model_name, rmse, mae, r2,
                   train_rows, test_rows, selected, params
            FROM model_eval
            WHERE (city = %s OR city = 'all') AND target = %s
            ORDER BY FIELD(stage, 'test', 'val', 'train'), model_name
        """
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (city, target))
                return cur.fetchall()
