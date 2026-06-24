"""特征工程公共工具。"""
import numpy as np
import pandas as pd

from ml.config import HISTORY_LONG, HISTORY_MID, HISTORY_SHORT, WEATHER_TYPE_LABELS, WIND_DIRECTION_LABELS


def get_season(month):
    if month in (3, 4, 5):
        return 1
    if month in (6, 7, 8):
        return 2
    if month in (9, 10, 11):
        return 3
    return 4


def blend_mean(short, mid, long):
    return float(short * 0.5 + mid * 0.3 + long * 0.2)


def encode_weather(text):
    if not text or (isinstance(text, float) and np.isnan(text)):
        return len(WEATHER_TYPE_LABELS) - 1
    text = str(text).strip()
    if text in WEATHER_TYPE_LABELS:
        return WEATHER_TYPE_LABELS.index(text)
    for label in WEATHER_TYPE_LABELS[:-1]:
        if label in text:
            return WEATHER_TYPE_LABELS.index(label)
    return len(WEATHER_TYPE_LABELS) - 1


def decode_weather(code):
    idx = int(code)
    if 0 <= idx < len(WEATHER_TYPE_LABELS):
        return WEATHER_TYPE_LABELS[idx]
    return '其他'


def encode_wind_direction(text):
    if not text or (isinstance(text, float) and np.isnan(text)):
        return len(WIND_DIRECTION_LABELS) - 1
    text = str(text).strip()
    if text in WIND_DIRECTION_LABELS:
        return WIND_DIRECTION_LABELS.index(text)
    for label in WIND_DIRECTION_LABELS[:-1]:
        if label in text:
            return WIND_DIRECTION_LABELS.index(label)
    return len(WIND_DIRECTION_LABELS) - 1


def decode_wind_direction(code):
    idx = int(code)
    if 0 <= idx < len(WIND_DIRECTION_LABELS):
        return WIND_DIRECTION_LABELS[idx]
    return '其他'


def add_time_features(df, date_col='date'):
    df = df.copy()
    df['month_num'] = df[date_col].dt.month
    df['season_num'] = df['month_num'].apply(get_season)
    df['weekday_num'] = df[date_col].dt.weekday + 1
    return df


def compute_split(df, date_col='date', test_start='2024-01-01'):
    df = df.copy()
    df['split'] = np.where(df[date_col] >= pd.Timestamp(test_start), 'test', 'train')
    return df
