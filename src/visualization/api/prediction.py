"""预测结果 API（数据来自环节三随机森林交付表）。

- GET /api/prediction?city=北京&target=AQI&agg=day
- GET /api/prediction/eval?city=北京&target=AQI
"""

from __future__ import annotations

import time
from datetime import datetime

import pymysql
from flask import Blueprint, jsonify, request

from service.errors import DashboardError
from service.prediction_service import PredictionService

prediction_bp = Blueprint("prediction", __name__, url_prefix="/api/prediction")
service = PredictionService()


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


@prediction_bp.errorhandler(DashboardError)
def handle_prediction_error(exc: DashboardError):
    return jsonify({
        "code": exc.code,
        "message": exc.message,
        "data": None,
    }), exc.status_code


@prediction_bp.errorhandler(pymysql.MySQLError)
def handle_db_error(exc: pymysql.MySQLError):
    return jsonify({
        "code": 5031,
        "message": "数据库查询失败，请检查 MySQL 是否运行、配置是否正确",
        "detail": str(exc),
        "data": None,
    }), 503


@prediction_bp.route("/cities")
def prediction_cities():
    started = time.perf_counter()
    cities, cached = service.cities(_force())
    default = "沈阳" if "沈阳" in cities else (cities[0] if cities else None)
    return _ok({"cities": cities, "default": default, "count": len(cities)},
               cached, started)


@prediction_bp.route("/eval")
def prediction_eval():
    started = time.perf_counter()
    city = request.args.get("city", "北京")
    target = request.args.get("target", "AQI")
    data, cached = service.series(city, target, "day", _force())
    payload = {k: v for k, v in data.items() if k != "points"}
    return _ok(payload, cached, started)


@prediction_bp.route("", strict_slashes=False)
@prediction_bp.route("/", strict_slashes=False)
def prediction_series():
    started = time.perf_counter()
    city = request.args.get("city", "北京")
    target = request.args.get("target", "AQI")
    agg = request.args.get("agg", "day")
    data, cached = service.series(city, target, agg, _force())
    return _ok(data, cached, started)
