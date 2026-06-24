"""灾害预警标签：复用 backend 规则引擎，生成 ML 训练用标签。"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'backend'))
from utils.warning_rules import classify_weather_row, classify_air_row  # noqa: E402

# 多分类主类型（取优先级最高的一条预警）
PRIMARY_TYPES = [
    'heat', 'cold', 'cold_wave', 'storm', 'rain', 'convection',
    'wind', 'fog', 'sand', 'pollution',
]

LEVEL_PRIORITY = {'red': 4, 'orange': 3, 'yellow': 2, 'blue': 1}


def _pick_primary(warnings):
    """多条预警时取等级最高的一条作为主类型。"""
    if not warnings:
        return None
    return max(warnings, key=lambda w: (LEVEL_PRIORITY.get(w['level'], 0), w.get('level_priority', 0)))


def label_weather_rows(weather_df):
    """weather DataFrame → 标签 DataFrame。"""
    records = []
    for row in weather_df.to_dict('records'):
        warnings = classify_weather_row(row)
        primary = _pick_primary(warnings)
        records.append({
            'city': row['city'],
            'date': pd.to_datetime(row['date']),
            'is_disaster': 1 if warnings else 0,
            'warning_count': len(warnings),
            'primary_type': primary['warning_type'] if primary else 'none',
            'primary_level': primary['level'] if primary else 'none',
            'max_level_priority': max((LEVEL_PRIORITY.get(w['level'], 0) for w in warnings), default=0),
        })
    return pd.DataFrame(records)


def label_air_rows(air_df):
    """空气 DataFrame → 标签（仅污染类，与气象标签合并时取 OR）。"""
    records = []
    for row in air_df.to_dict('records'):
        warnings = classify_air_row(row)
        primary = _pick_primary(warnings)
        records.append({
            'city': row['city'],
            'date': pd.to_datetime(row['date']),
            'is_air_disaster': 1 if warnings else 0,
            'air_primary_type': primary['warning_type'] if primary else 'none',
        })
    return pd.DataFrame(records)


def merge_labels(weather_labels, air_labels):
    """合并气象与空气标签，任一触发即 is_disaster=1。"""
    merged = weather_labels.merge(
        air_labels[['city', 'date', 'is_air_disaster', 'air_primary_type']],
        on=['city', 'date'],
        how='left',
    )
    merged['is_air_disaster'] = merged['is_air_disaster'].fillna(0).astype(int)
    merged['is_disaster'] = ((merged['is_disaster'] == 1) | (merged['is_air_disaster'] == 1)).astype(int)
    # 空气触发且气象未触发时更新主类型
    mask = (merged['is_disaster'] == 1) & (merged['primary_type'] == 'none')
    merged.loc[mask, 'primary_type'] = merged.loc[mask, 'air_primary_type']
    return merged
