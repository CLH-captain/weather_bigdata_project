"""历史快照缺失字段的合理估算（API 关闭时使用，尽量符合气象客观规律）。"""
from __future__ import annotations

import math
import re
from datetime import date, datetime

# 与 cleaning_utils 一致的气压基准（hPa）
CITY_PRESSURE_BASE = {
    '拉萨': 650, '西宁': 775, '兰州': 850, '克拉玛依': 905,
    '库尔勒': 910, '酒泉': 850, '张掖': 850, '银川': 890, '赤峰': 905,
    '哈尔滨': 995, '大同': 900, '张家口': 920, '绵阳': 925, '安康': 960,
    '北京': 1015, '天津': 1016, '石家庄': 1012, '唐山': 1010, '保定': 1012,
    '沈阳': 1010, '丹东': 1010, '包头': 900, '安庆': 1012,
    '安阳': 1012, '岳阳': 1012, '常德': 1012, '广州': 1012, '深圳': 1012,
    '海口': 1010, '三亚': 1010, '汕头': 1010, '上海': 1015, '南通': 1014,
    '盐城': 1014, '温州': 1012, '潍坊': 1012, '济南': 1010, '徐州': 1012,
    '福州': 1012, '赣州': 1010, '长沙': 1012, '西安': 970, '成都': 945,
}

MONTHLY_PRESSURE_DELTA = {
    1: 4, 2: 2, 3: 0, 4: -2, 5: -4, 6: -6, 7: -7, 8: -6, 9: -3, 10: 0, 11: 3, 12: 5,
}

# 风力等级 → 典型风速（km/h，取等级区间中值）
BEAUFORT_KMH = {
    0: 0.5, 1: 3.0, 2: 8.5, 3: 15.5, 4: 24.0, 5: 33.5,
    6: 44.0, 7: 55.5, 8: 67.5, 9: 80.0, 10: 92.0, 11: 105.0, 12: 118.0,
}

# 天气关键词 → 典型日降水量（mm，无实测时按天气描述推断）
WX_PRECIP_MM = {
    '大暴雨': 55, '暴雨': 35, '大雨': 18, '中雨': 8, '小雨': 2.5, '阵雨': 3,
    '雷阵雨': 6, '暴雪': 8, '大雪': 5, '中雪': 2, '小雪': 0.8, '雨夹雪': 4,
    '冻雨': 3, '毛毛雨': 1,
}


def _parse_obs_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def _parse_wind_level(level: str | None) -> int | None:
    if not level:
        return None
    m = re.search(r'(\d+)', str(level))
    if not m:
        return None
    return min(12, int(m.group(1)))


def _vapor_pressure_hpa(temp_c: float, rh: float) -> float:
    return (rh / 100.0) * 6.112 * math.exp(17.67 * temp_c / (temp_c + 243.5))


def representative_temp(row: dict) -> float | None:
    """日快照代表温度：优先日均温，否则用最高/最低均值。"""
    avg = row.get('avg_temp')
    if avg is not None:
        return round(float(avg), 1)
    mx, mn = row.get('max_temp'), row.get('min_temp')
    if mx is not None and mn is not None:
        return round((float(mx) + float(mn)) / 2, 1)
    if mx is not None:
        return round(float(mx), 1)
    if mn is not None:
        return round(float(mn), 1)
    return None


def estimate_feels_like(temp_c: float | None, humidity, wind_speed_kmh) -> float | None:
    """体感温度：低温用风冷效应，高温高湿用简化热指数，其余用 Steadman 体感公式。"""
    if temp_c is None:
        return None
    rh = float(humidity) if humidity is not None else 65.0
    wind_kmh = float(wind_speed_kmh) if wind_speed_kmh is not None else 0.0
    wind_ms = wind_kmh / 3.6

    if temp_c <= 10.0 and wind_kmh >= 4.8:
        wc = (
            13.12 + 0.6215 * temp_c
            - 11.37 * (wind_kmh ** 0.16)
            + 0.3965 * temp_c * (wind_kmh ** 0.16)
        )
        return round(max(temp_c - 12.0, min(temp_c, wc)), 1)

    if temp_c >= 27.0 and rh >= 40.0:
        e = _vapor_pressure_hpa(temp_c, rh)
        hi = temp_c + 0.5555 * (e - 10.0)
        return round(hi, 1)

    e = _vapor_pressure_hpa(temp_c, rh)
    at = temp_c + 0.33 * e - 0.70 * wind_ms - 4.0
    return round(at, 1)


def estimate_visibility(weather_text: str | None, humidity, precip_mm) -> int:
    """能见度（km）：按天气现象、湿度与降水综合估算。"""
    wx = weather_text or ''
    h = float(humidity) if humidity is not None else 65.0
    p = float(precip_mm) if precip_mm is not None else 0.0

    if '大暴雨' in wx or '特大暴雨' in wx:
        base = 2.5
    elif '暴雨' in wx:
        base = 4.0
    elif '大雨' in wx:
        base = 6.0
    elif '中雨' in wx:
        base = 9.0
    elif '雨' in wx or '阵雨' in wx:
        base = 12.0
    elif '暴雪' in wx:
        base = 3.5
    elif '雪' in wx:
        base = 7.0
    elif '雾' in wx or '霾' in wx:
        base = max(1.5, 6.0 - h / 18.0)
    elif '阴' in wx:
        base = 11.0
    elif '多云' in wx:
        base = 17.0
    elif '晴' in wx:
        base = 22.0
    else:
        base = 14.0

    if p >= 25:
        base = min(base, 4.0)
    elif p >= 8:
        base = min(base, 7.0)
    elif p > 0:
        base = min(base, 10.0)

    if h >= 90 and '晴' not in wx:
        base *= 0.82
    elif h >= 80 and ('霾' in wx or '雾' in wx):
        base *= 0.75

    return int(max(2, min(30, round(base))))


def estimate_precipitation(weather_text: str | None, precipitation, obs_date) -> float:
    """降水量：有实测用实测，否则按天气描述推断。"""
    if precipitation is not None:
        val = float(precipitation)
        if val >= 0:
            return round(val, 1)

    wx = weather_text or ''
    for key, mm in WX_PRECIP_MM.items():
        if key in wx:
            return mm
    if '雨' in wx:
        return 2.0
    if '雪' in wx:
        return 1.0
    return 0.0


def estimate_pressure_hpa(city: str, obs_date, pressure_hpa) -> int:
    if pressure_hpa is not None:
        val = float(pressure_hpa)
        if 870 <= val <= 1085:
            return int(round(val))
    base = CITY_PRESSURE_BASE.get(str(city).strip(), 1013.0)
    d = _parse_obs_date(obs_date)
    month = d.month if d else datetime.now().month
    return int(round(base + MONTHLY_PRESSURE_DELTA.get(month, 0)))


def estimate_wind_speed_kmh(wind_speed_ms, wind_level) -> float | None:
    if wind_speed_ms is not None:
        val = float(wind_speed_ms) * 3.6
        if val >= 0:
            return round(val, 1)
    lvl = _parse_wind_level(wind_level)
    if lvl is not None:
        return BEAUFORT_KMH.get(lvl, 15.5)
    return 8.0


def estimate_humidity(humidity, weather_text: str | None, temp_c: float | None) -> int:
    if humidity is not None:
        return int(max(5, min(100, round(float(humidity)))))
    wx = weather_text or ''
    if '雨' in wx or '雪' in wx:
        return 82
    if '雾' in wx or '霾' in wx:
        return 88
    if '阴' in wx:
        return 72
    if '多云' in wx:
        return 62
    if temp_c is not None and temp_c >= 32:
        return 55
    return 65


def enrich_history_row(row: dict) -> dict:
    """将 weather_data 日记录转为实况展示结构，缺失字段做合理补全。"""
    city = row['city']
    wx = row.get('day_weather') or ''
    obs_date = row.get('date')
    temp = representative_temp(row)
    humidity = estimate_humidity(row.get('humidity'), wx, temp)
    wind_kmh = estimate_wind_speed_kmh(row.get('wind_speed_ms'), row.get('wind_level'))
    precip = estimate_precipitation(wx, row.get('precipitation'), obs_date)
    pressure = estimate_pressure_hpa(city, obs_date, row.get('pressure_hpa'))
    feels = estimate_feels_like(temp, humidity, wind_kmh)
    vis = estimate_visibility(wx, humidity, precip)

    estimated = []
    if row.get('humidity') is None:
        estimated.append('humidity')
    if row.get('wind_speed_ms') is None and not row.get('wind_level'):
        estimated.append('wind_speed')
    if row.get('pressure_hpa') is None:
        estimated.append('pressure')
    if row.get('precipitation') is None:
        estimated.append('precip')
    estimated.extend(['feels_like', 'vis'])

    return {
        'city': city,
        'obs_time': str(obs_date or ''),
        'temp': temp,
        'max_temp': row.get('max_temp'),
        'min_temp': row.get('min_temp'),
        'feels_like': feels,
        'humidity': humidity,
        'precip': precip,
        'pressure': pressure,
        'vis': vis,
        'wind_dir': row.get('wind_direction') or '东南风',
        'wind_scale': row.get('wind_level') or '',
        'wind_speed': wind_kmh,
        'weather_text': wx,
        'weather_icon': '',
        'updated_at': str(obs_date or ''),
        'source': 'history',
        'estimated_fields': estimated,
    }
