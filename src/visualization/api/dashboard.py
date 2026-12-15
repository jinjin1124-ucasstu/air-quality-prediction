"""空气质量可视化 API。"""

from __future__ import annotations

import time
from datetime import datetime

import pymysql
from flask import Blueprint, jsonify, request

from service.dashboard_service import DashboardService
from service.errors import DashboardError

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")
service = DashboardService()


def _unwrap(result):
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], bool):
        return result
    return result, False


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


@dashboard_bp.errorhandler(DashboardError)
def handle_dashboard_error(exc: DashboardError):
    return jsonify({
        "code": exc.code,
        "message": exc.message,
        "data": None,
    }), exc.status_code


@dashboard_bp.errorhandler(pymysql.MySQLError)
def handle_db_error(exc: pymysql.MySQLError):
    return jsonify({
        "code": 5031,
        "message": "数据库查询失败，请检查 MySQL 是否运行、配置是否正确",
        "detail": str(exc),
        "data": None,
    }), 503


@dashboard_bp.route("")
@dashboard_bp.route("/")
def index():
    return jsonify({
        "name": "空气质量可视化 API",
        "version": "1.0.0",
        "endpoints": [
            "/api/dashboard/meta",
            "/api/dashboard/overview?year=2023",
            "/api/dashboard/trend?year=2023",
            "/api/dashboard/provinces?year=2023",
            "/api/dashboard/cities?year=2023&province=河南&order=desc&limit=10",
            "/api/dashboard/snapshot?year=2023",
            "/api/dashboard/city/北京?year=2023",
            "/api/dashboard/seasons",
            "/api/dashboard/pollutant_summary",
            "/api/dashboard/health",
        ],
    })


@dashboard_bp.route("/meta")
def meta():
    started = time.perf_counter()
    data, cached = _unwrap(service.meta(force=_force()))
    return _ok(data, cached, started)


@dashboard_bp.route("/overview")
def overview():
    started = time.perf_counter()
    data, cached = _unwrap(service.overview(request.args.get("year"), _force()))
    return _ok(data, cached, started)


@dashboard_bp.route("/trend")
def trend():
    started = time.perf_counter()
    data, cached = _unwrap(service.trend(request.args.get("year"), _force()))
    return _ok(data, cached, started)


@dashboard_bp.route("/provinces")
def provinces():
    started = time.perf_counter()
    data, cached = _unwrap(service.provinces(request.args.get("year"), _force()))
    return _ok(data, cached, started)


@dashboard_bp.route("/cities")
def cities():
    started = time.perf_counter()
    data = service.cities(
        year=request.args.get("year"),
        province=request.args.get("province"),
        order=request.args.get("order", "desc"),
        limit=request.args.get("limit", 10),
        q=request.args.get("q"),
        force=_force(),
    )
    return _ok(data, False, started)


@dashboard_bp.route("/snapshot")
def snapshot():
    started = time.perf_counter()
    data, cached = _unwrap(service.snapshot(request.args.get("year"), _force()))
    return _ok(data, cached, started)


@dashboard_bp.route("/city/<path:city_name>")
def city_detail(city_name: str):
    started = time.perf_counter()
    data = service.city_detail(
        city_name,
        year=request.args.get("year"),
        force=_force(),
    )
    return _ok(data, False, started)


@dashboard_bp.route("/seasons")
def seasons():
    started = time.perf_counter()
    data, cached = _unwrap(service.seasons(force=_force()))
    return _ok(data, cached, started)


@dashboard_bp.route("/pollutant_summary")
def pollutant_summary():
    started = time.perf_counter()
    data, cached = _unwrap(service.pollutant_summary(force=_force()))
    return _ok(data, cached, started)


@dashboard_bp.route("/health")
def health():
    started = time.perf_counter()
    data = service.health()
    return _ok(data, False, started)
