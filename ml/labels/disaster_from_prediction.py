"""由预测结果推导灾害预警（后处理，非直接分类）。"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'backend'))
from utils.warning_rules import classify_weather_row, classify_air_row  # noqa: E402

from ml.features.common import decode_weather, decode_wind_direction


def weather_pred_to_row(city, date, pred, prev_max_temp=None):
    """模型气象预测 dict → warning_rules 输入行。"""
    wx = decode_weather(pred.get('day_weather_code', 7))
    wd = decode_wind_direction(pred.get('wind_direction_code', 8))
    return {
        'city': city,
        'date': date,
        'day_weather': wx,
        'night_weather': wx,
        'max_temp': float(pred.get('max_temp', 0)),
        'min_temp': float(pred.get('min_temp', 0)),
        'humidity': float(pred.get('humidity', 50)),
        'precipitation': float(pred.get('precipitation', 0)),
        'wind_direction': wd,
        'wind_speed_ms': float(pred.get('wind_speed_ms', 0)),
        'wind_level': pred.get('wind_level', ''),
        'prev_max_temp': prev_max_temp,
    }


def air_pred_to_row(city, date, pred):
    return {
        'city': city,
        'date': date,
        'aqi': int(round(float(pred.get('aqi', 50)))),
        'air_quality': pred.get('air_quality', ''),
        'pm25': float(pred.get('pm25', 0)),
        'pm10': float(pred.get('pm10', 0)),
        'o3': float(pred.get('o3', 0)),
    }


def is_disaster_from_preds(weather_pred=None, air_pred=None, city='', date=None, prev_max_temp=None):
    """预测结果 → 是否触发灾害预警（0/1）。"""
    flags = []
    if weather_pred:
        row = weather_pred_to_row(city, date, weather_pred, prev_max_temp)
        flags.append(1 if classify_weather_row(row) else 0)
    if air_pred:
        row = air_pred_to_row(city, date, air_pred)
        flags.append(1 if classify_air_row(row) else 0)
    return 1 if any(flags) else 0


def is_disaster_from_actual(weather_row=None, air_row=None):
    flags = []
    if weather_row is not None:
        flags.append(1 if classify_weather_row(weather_row) else 0)
    if air_row is not None:
        flags.append(1 if classify_air_row(air_row) else 0)
    return 1 if any(flags) else 0


def extract_h1_weather_pred(row, prefix='pred_'):
    """从预测结果行提取 h1 气象预测 dict（用于 evaluate）。"""
    return {
        'max_temp': row.get(f'{prefix}max_temp') or row.get('target_max_temp_h1'),
        'min_temp': row.get(f'{prefix}min_temp') or row.get('target_min_temp_h1'),
        'precipitation': row.get(f'{prefix}precipitation') or row.get('target_precipitation_h1'),
        'humidity': row.get(f'{prefix}humidity') or row.get('target_humidity_h1'),
        'wind_speed_ms': row.get(f'{prefix}wind_speed_ms') or row.get('target_wind_speed_ms_h1'),
        'day_weather_code': row.get(f'{prefix}day_weather_code') or row.get('target_day_weather_code_h1'),
    }


def extract_h1_air_pred(row, prefix='pred_'):
    return {t: row.get(f'{prefix}{t}') or row.get(f'target_{t}_h1') for t in
            ['aqi', 'pm25', 'pm10', 'no2', 'so2', 'co', 'o3']}
