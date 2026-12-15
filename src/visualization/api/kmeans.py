"""K-Means 聚类结果 API（数据来自环节三 K-Means 交付表）。

- GET /api/kmeans/eval            k=2~8 聚类效果评估
- GET /api/kmeans/cities?cluster= 342 城市特征 + 簇标签（cluster 可选 0/1）
- GET /api/kmeans/profile         簇画像（城市数 + 7 项污染物统计）
"""

from __future__ import annotations

import time
from datetime import datetime

import pymysql
from flask import Blueprint, jsonify, request

from service.errors import DashboardError
from service.kmeans_service import KmeansService

kmeans_bp = Blueprint("kmeans", __name__, url_prefix="/api/kmeans")
service = KmeansService()


def _ok(data, cached: bool, started: float):
    payload = {
        "code": 0,
        "message": "ok",
        "data": data,
        "meta": {
            "cached": cached,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
            "server_time": datetime.now().isoformat(timespec="seconds"),
        },
    }
    return jsonify(payload)


def _force():
    return str(request.args.get("force", "")).lower() in {"1", "true", "yes"}


@kmeans_bp.errorhandler(DashboardError)
def handle_kmeans_error(exc: DashboardError):
    return jsonify({
        "code": exc.code,
        "message": exc.message,
        "data": None,
    }), exc.status_code


@kmeans_bp.errorhandler(pymysql.MySQLError)
def handle_db_error(exc: pymysql.MySQLError):
    return jsonify({
        "code": 5032,
        "message": "数据库查询失败，请检查 MySQL 是否运行、配置是否正确",
        "detail": str(exc),
        "data": None,
    }), 503


@kmeans_bp.route("/eval")
def kmeans_eval():
    started = time.perf_counter()
    data, cached = service.evaluation(_force())
    return _ok(data, cached, started)


@kmeans_bp.route("/cities")
def kmeans_cities():
    started = time.perf_counter()
    raw = request.args.get("cluster")
    cluster = None
    if raw is not None and raw != "":
        try:
            cluster = int(raw)
        except ValueError:
            raise DashboardError(f"cluster 须为整数（0/1），收到：{raw}")
    data, cached = service.cities(cluster, _force())
    return _ok(data, cached, started)


@kmeans_bp.route("/profile")
def kmeans_profile():
    started = time.perf_counter()
    data, cached = service.profiles(_force())
    return _ok(data, cached, started)


@kmeans_bp.route("", strict_slashes=False)
@kmeans_bp.route("/", strict_slashes=False)
def kmeans_summary():
    """一次取全：评估 + 簇画像 + 散点（页面首屏用，省 3 次请求）。"""
    started = time.perf_counter()
    force = _force()
    evaluation, c1 = service.evaluation(force)
    profiles, c2 = service.profiles(force)
    cities, c3 = service.cities(None, force)
    data = {
        "evaluation": evaluation,
        "profiles": profiles,
        "cities": cities,
    }
    return _ok(data, c1 and c2 and c3, started)
