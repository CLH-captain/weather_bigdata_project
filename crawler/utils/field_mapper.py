# -*- coding: utf-8 -*-
"""天气后报页面解析 → 与 MySQL weather_data / air_quality_data 对齐。"""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

WEATHER_COLUMNS = [
    'city', 'date', 'day_weather', 'night_weather', 'max_temp', 'min_temp', 'avg_temp',
    'humidity', 'precipitation', 'is_rainy', 'wind_direction', 'wind_speed_ms', 'wind_level',
    'pressure_hpa', 'obs_hours', 'station_count',
]

AIR_COLUMNS = [
    'city', 'date', 'aqi', 'air_quality', 'pm25', 'pm10', 'no2', 'so2', 'co', 'o3', 'valid_hours',
]


def normalize_date(date_str: Any) -> str | None:
    if date_str is None or (isinstance(date_str, float) and pd.isna(date_str)):
        return None
    text = str(date_str).strip()
    if not text:
        return None
    if re.match(r'^\d{4}-\d{2}-\d{2}$', text):
        return text
    m = re.match(r'^(\d{4})年(\d{1,2})月(\d{1,2})日$', text)
    if m:
        y, mo, d = m.groups()
        return f'{int(y):04d}-{int(mo):02d}-{int(d):02d}'
    try:
        ts = pd.to_datetime(text, errors='coerce')
        if pd.isna(ts):
            return None
        return ts.strftime('%Y-%m-%d')
    except Exception:
        return None


def _split_day_night(text: str) -> tuple[str, str]:
    text = re.sub(r'\s+', ' ', str(text or '').strip())
    if '/' in text:
        parts = [p.strip() for p in text.split('/', 1)]
        day = parts[0]
        night = parts[1] if len(parts) > 1 else day
        return day, night
    return text, text


def _parse_temp_pair(text: str) -> tuple[float | None, float | None]:
    day_part, night_part = _split_day_night(text)
    max_temp = _to_float(day_part)
    min_temp = _to_float(night_part)
    if max_temp is not None and min_temp is not None and max_temp < min_temp:
        max_temp, min_temp = min_temp, max_temp
    return max_temp, min_temp


def _parse_wind_pair(text: str) -> tuple[str, str]:
    """解析「南风 1-3级 / 西南风 1-3级」，取白天段。"""
    day_part, _ = _split_day_night(text)
    day_part = re.sub(r'\s+', ' ', day_part.strip())
    direction, level = '', ''
    if not day_part:
        return direction, level
    m = re.match(r'^(.+?)\s+([\d\-]+)\s*级?$', day_part)
    if m:
        direction = m.group(1).strip()
        level = f'{m.group(2)}级'
    elif ',' in day_part:
        parts = day_part.split(',', 1)
        direction = parts[0].strip()
        lm = re.search(r'([\d\-]+)\s*级?', parts[1])
        if lm:
            level = f'{lm.group(1)}级'
    else:
        direction = day_part
    return direction, level


def parse_weather_table_row(cols: list, city_name: str) -> dict[str, Any] | None:
    """天气后报 weather-table 一行四列：日期 / 天气 / 温度 / 风向风力。"""
    if len(cols) < 4:
        return None
    date_text = str(cols[0]).strip()
    day_weather, night_weather = _split_day_night(cols[1])
    max_temp, min_temp = _parse_temp_pair(cols[2])
    wind_direction, wind_level = _parse_wind_pair(cols[3])
    return enrich_weather_row({
        'city': city_name,
        'date': date_text,
        'day_weather': day_weather,
        'night_weather': night_weather,
        'max_temp': max_temp,
        'min_temp': min_temp,
        'wind_direction': wind_direction,
        'wind_level': wind_level,
    })


def parse_air_table_row(cols: list, city_name: str) -> dict[str, Any] | None:
    """天气后报 AQI 历史表。

    新格式(10列): 日期, AQI, 等级, 当日排名, PM2.5, PM10, No2, So2, Co, O3
    旧格式(9列):  日期, AQI, 等级, PM2.5, PM10, No2, So2, Co, O3
    """
    cells = [str(c).strip() for c in cols]
    if len(cells) < 9:
        return None
    if len(cells) >= 10:
        pm_start = 4
    else:
        pm_start = 3
    return enrich_air_row({
        'city': city_name,
        'date': cells[0],
        'aqi': cells[1],
        'air_quality': cells[2],
        'pm25': cells[pm_start],
        'pm10': cells[pm_start + 1],
        'no2': cells[pm_start + 2],
        'so2': cells[pm_start + 3],
        'co': cells[pm_start + 4],
        'o3': cells[pm_start + 5],
    })


def aqi_level_label(aqi: Any) -> str:
    try:
        v = int(round(float(aqi)))
    except (TypeError, ValueError):
        return ''
    if v <= 50:
        return '优'
    if v <= 100:
        return '良'
    if v <= 150:
        return '轻度污染'
    if v <= 200:
        return '中度污染'
    if v <= 300:
        return '重度污染'
    return '严重污染'


def _to_float(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    text = str(val).strip().replace('℃', '').replace('°', '').replace('C', '').replace('度', '')
    if not text or text.lower() in ('nan', 'none', '-', '--', ''):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _zero_num(val: Any, as_int: bool = False) -> int | float:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0 if as_int else 0.0
    return int(val) if as_int else float(val)


def enrich_weather_row(row: dict[str, Any]) -> dict[str, Any]:
    """网站仅提供：日期、昼夜天气、最高/最低温、白天风向风力；其余数值字段填 0。"""
    city = str(row.get('city', '')).strip()
    date_iso = normalize_date(row.get('date'))
    day_weather = str(row.get('day_weather') or '').strip()
    night_weather = str(row.get('night_weather') or day_weather).strip()

    max_temp = _to_float(row.get('max_temp'))
    min_temp = _to_float(row.get('min_temp'))
    if max_temp is not None and min_temp is not None and max_temp < min_temp:
        max_temp, min_temp = min_temp, max_temp

    wind_direction = str(row.get('wind_direction') or '').strip()
    wind_level = str(row.get('wind_level') or '').strip()
    if wind_level and not wind_level.endswith('级'):
        wind_level = f'{wind_level}级'

    return {
        'city': city,
        'date': date_iso,
        'day_weather': day_weather,
        'night_weather': night_weather,
        'max_temp': _zero_num(max_temp),
        'min_temp': _zero_num(min_temp),
        'avg_temp': 0.0,
        'humidity': 0.0,
        'precipitation': 0.0,
        'is_rainy': 0,
        'wind_direction': wind_direction,
        'wind_speed_ms': 0.0,
        'wind_level': wind_level,
        'pressure_hpa': 0.0,
        'obs_hours': 0,
        'station_count': 0,
    }


def enrich_air_row(row: dict[str, Any]) -> dict[str, Any]:
    aqi = _to_float(row.get('aqi'))
    aqi_int = int(round(aqi)) if aqi is not None else 0
    air_quality = str(row.get('air_quality') or '').strip()
    if not air_quality and aqi_int > 0:
        air_quality = aqi_level_label(aqi_int)

    return {
        'city': str(row.get('city', '')).strip(),
        'date': normalize_date(row.get('date')),
        'aqi': aqi_int,
        'air_quality': air_quality,
        'pm25': _zero_num(_to_float(row.get('pm25'))),
        'pm10': _zero_num(_to_float(row.get('pm10'))),
        'no2': _zero_num(_to_float(row.get('no2'))),
        'so2': _zero_num(_to_float(row.get('so2'))),
        'co': _zero_num(_to_float(row.get('co'))),
        'o3': _zero_num(_to_float(row.get('o3'))),
        'valid_hours': 0,
    }


def normalize_weather_df(df: pd.DataFrame) -> pd.DataFrame:
    rows = [enrich_weather_row(r) for r in df.to_dict('records')]
    out = pd.DataFrame(rows, columns=WEATHER_COLUMNS)
    return out.dropna(subset=['city', 'date'])


def normalize_air_df(df: pd.DataFrame) -> pd.DataFrame:
    rows = [enrich_air_row(r) for r in df.to_dict('records')]
    out = pd.DataFrame(rows, columns=AIR_COLUMNS)
    return out.dropna(subset=['city', 'date'])


def normalize_city_name(name: Any, cities_map: dict[str, str]) -> str:
    text = str(name).strip()
    if text in cities_map.values():
        return text
    code = text.lower()
    if code in cities_map:
        return cities_map[code]
    return text
