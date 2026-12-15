"""AQI 计算与等级划分（HJ 633-2012）。

数据表里已经有 aqi 字段，本模块用于：
1. 前端等级/配色统一；
2. 评估脚本用污染物浓度反算 AQI，检查数据自洽性；
3. 答辩时演示 AQI 是如何由 IAQI 得到的。

注意：O3 使用 8 小时滑动平均浓度，超过 800 时标准要求改用 1 小时浓度；
本项目没有 1 小时字段，因此封顶为 500，属于已知简化。
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, Optional

# (浓度下限, 浓度上限, IAQI 下限, IAQI 上限)
BREAKPOINTS: Dict[str, list] = {
    "pm2_5": [(0, 35, 0, 50), (35, 75, 50, 100), (75, 115, 100, 150),
              (115, 150, 150, 200), (150, 250, 200, 300),
              (250, 350, 300, 400), (350, 500, 400, 500)],
    "pm10": [(0, 50, 0, 50), (50, 150, 50, 100), (150, 250, 100, 150),
             (250, 350, 150, 200), (350, 420, 200, 300),
             (420, 500, 300, 400), (500, 600, 400, 500)],
    "so2": [(0, 50, 0, 50), (50, 150, 50, 100), (150, 475, 100, 150),
            (475, 800, 150, 200), (800, 1600, 200, 300),
            (1600, 2100, 300, 400), (2100, 2620, 400, 500)],
    "no2": [(0, 40, 0, 50), (40, 80, 50, 100), (80, 180, 100, 150),
            (180, 280, 150, 200), (280, 565, 200, 300),
            (565, 750, 300, 400), (750, 940, 400, 500)],
    "co": [(0, 2, 0, 50), (2, 4, 50, 100), (4, 14, 100, 150),
           (14, 24, 150, 200), (24, 36, 200, 300),
           (36, 48, 300, 400), (48, 60, 400, 500)],
    "o3": [(0, 100, 0, 50), (100, 160, 50, 100), (160, 215, 100, 150),
           (215, 265, 150, 200), (265, 800, 200, 300)],
}

POLLUTANT_LABELS = {
    "pm2_5": "PM2.5",
    "pm10": "PM10",
    "co": "CO",
    "no2": "NO2",
    "o3": "O3",
    "so2": "SO2",
}

AQI_LEVELS = [
    {"max": 50, "level": 1, "label": "优", "color": "#00E400",
     "advice": "空气质量令人满意，可以正常活动。"},
    {"max": 100, "level": 2, "label": "良", "color": "#FFFF00",
     "advice": "空气质量可接受，极少数敏感人群应减少户外活动。"},
    {"max": 150, "level": 3, "label": "轻度污染", "color": "#FF7E00",
     "advice": "儿童、老年人及心脏病、呼吸系统疾病患者减少长时间户外活动。"},
    {"max": 200, "level": 4, "label": "中度污染", "color": "#FF0000",
     "advice": "敏感人群避免户外活动，一般人群适量减少户外运动。"},
    {"max": 300, "level": 5, "label": "重度污染", "color": "#99004C",
     "advice": "儿童、老年人和病人应留在室内，一般人群减少户外活动。"},
    {"max": 500, "level": 6, "label": "严重污染", "color": "#7E0023",
     "advice": "建议留在室内，避免户外活动，做好健康防护。"},
]

UNKNOWN_LEVEL = {
    "level": 0,
    "label": "无数据",
    "color": "#8A94A6",
    "advice": "暂无有效监测数据。",
}


def grade_aqi(aqi: Optional[float]) -> dict:
    """返回 AQI 对应的等级、颜色和建议。"""
    if aqi is None:
        return dict(UNKNOWN_LEVEL, max=None)
    try:
        value = float(aqi)
    except (TypeError, ValueError):
        return dict(UNKNOWN_LEVEL, max=None)
    if value < 0:
        return dict(UNKNOWN_LEVEL, max=None)
    for item in AQI_LEVELS:
        if value <= item["max"]:
            return dict(item, max=item["max"])
    return dict(AQI_LEVELS[-1], max=500)


def iaqi(pollutant: str, concentration: Optional[float]) -> Optional[float]:
    """单项污染物指数 IAQI。浓度单位：CO 为 mg/m³，其余为 μg/m³。"""
    key = pollutant.lower().replace(".", "_").replace("-", "_")
    if key not in BREAKPOINTS or concentration is None:
        return None
    try:
        value = float(concentration)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    for c_low, c_high, i_low, i_high in BREAKPOINTS[key]:
        if value <= c_high:
            return i_low + (i_high - i_low) * (value - c_low) / (c_high - c_low)
    return 500.0


def compute_aqi(concentrations: Dict[str, Optional[float]]) -> dict:
    """由 6 项污染物浓度反算 AQI。

    返回：
        {"aqi": 117, "primary": "O3", "iaqi": {"pm2_5": 58.8, ...}}
    AQI 按 HJ 633 向上取整。
    """
    values = {}
    for pollutant in BREAKPOINTS:
        value = iaqi(pollutant, concentrations.get(pollutant))
        if value is not None:
            values[pollutant] = value
    if not values:
        return {"aqi": None, "primary": None, "iaqi": {}}

    worst = max(values, key=values.get)
    aqi = int(math.ceil(values[worst]))
    primary = POLLUTANT_LABELS[worst] if aqi > 50 else None
    return {
        "aqi": aqi,
        "primary": primary,
        "iaqi": {POLLUTANT_LABELS[k]: round(v, 1) for k, v in values.items()},
    }


def level_counts(aqis: Iterable[Optional[float]]) -> Dict[str, int]:
    """按 6 个等级统计数量，键为等级名称。"""
    counts = {item["label"]: 0 for item in AQI_LEVELS}
    for value in aqis:
        if value is None:
            continue
        counts[grade_aqi(value)["label"]] += 1
    return counts
