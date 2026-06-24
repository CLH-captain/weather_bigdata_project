"""气象域特征与 7 日预测样本（37 城）。"""
import json
import os

import numpy as np
import pandas as pd

from ml.config import (
    DATASET_DIR, FORECAST_HORIZON, GRAPH_WEATHER_DIR, HISTORY_LONG,
    TEST_START_DATE, WEATHER_ALL_TARGETS, WEATHER_INPUT_COLS, WEATHER_REG_TARGETS,
)
from ml.data.cities import WEATHER_CITIES
from ml.data.loader import load_weather_raw
from ml.features.common import blend_mean, compute_split, encode_weather, encode_wind_direction, get_season
from ml.features.precip_probability import PrecipProbCalibrator, add_precip_prob_targets
from ml.graph.build_graph import build_city_graph, load_graph, save_graph


def _build_city_series(df):
    df = df.sort_values('date').reset_index(drop=True)
    if len(df) < HISTORY_LONG + FORECAST_HORIZON + 1:
        return []

    city = df['city'].iloc[0]
    rows = []
    for i in range(HISTORY_LONG, len(df) - FORECAST_HORIZON):
        cur = df.iloc[i]
        h7 = df.iloc[i - 7:i]
        h14 = df.iloc[i - 14:i]
        h21 = df.iloc[i - 21:i]

        feat = {
            'city': city,
            'date': cur['date'],
            'month_num': int(cur['date'].month),
            'season_num': get_season(cur['date'].month),
            'weekday_num': int(cur['date'].weekday()) + 1,
            'max_temp_lag1': float(df.iloc[i - 1]['max_temp']),
            'max_temp_lag2': float(df.iloc[i - 2]['max_temp']),
            'max_temp_lag3': float(df.iloc[i - 3]['max_temp']),
            'min_temp_lag1': float(df.iloc[i - 1]['min_temp']),
            'min_temp_lag2': float(df.iloc[i - 2]['min_temp']),
            'min_temp_lag3': float(df.iloc[i - 3]['min_temp']),
            'humidity_lag1': float(df.iloc[i - 1]['humidity'] or 0),
            'precipitation_lag1': float(df.iloc[i - 1]['precipitation'] or 0),
            'avg_max_temp_7d': blend_mean(h7['max_temp'].mean(), h14['max_temp'].mean(), h21['max_temp'].mean()),
            'avg_min_temp_7d': blend_mean(h7['min_temp'].mean(), h14['min_temp'].mean(), h21['min_temp'].mean()),
            'avg_humidity_7d': blend_mean(
                h7['humidity'].mean() or 0, h14['humidity'].mean() or 0, h21['humidity'].mean() or 0),
            'sum_precipitation_7d': float(h7['precipitation'].sum() * 0.55 + h14['precipitation'].sum() * 0.45),
            'rainy_ratio_7d': float(h7['is_rainy'].mean() if h7['is_rainy'].notna().any() else 0),
            'wind_speed_lag1': float(df.iloc[i - 1]['wind_speed_ms'] or 0),
            'avg_wind_speed_7d': float(h7['wind_speed_ms'].mean() or 0),
            'wind_direction_lag1': encode_wind_direction(df.iloc[i - 1]['wind_direction']),
        }

        for h in range(1, FORECAST_HORIZON + 1):
            tgt = df.iloc[i + h]
            for t in WEATHER_REG_TARGETS:
                feat[f'target_{t}_h{h}'] = float(tgt[t] if pd.notna(tgt.get(t)) else 0)
            feat[f'target_is_rainy_h{h}'] = int(tgt['is_rainy'] or 0)
            feat[f'target_day_weather_code_h{h}'] = encode_weather(tgt['day_weather'])
            feat[f'target_wind_direction_code_h{h}'] = encode_wind_direction(tgt['wind_direction'])

        rows.append(feat)
    return rows


def _add_neighbor_features(samples_df, graph):
    city_to_idx = graph['city_to_idx']
    adj = graph['adj_list']
    idx_to_city = graph['idx_to_city']
    out = []
    for _, day_df in samples_df.groupby('date'):
        day_map = day_df.set_index('city')
        for _, row in day_df.iterrows():
            city = row['city']
            r = row.to_dict()
            if city not in city_to_idx:
                r['neighbor_avg_max_temp'] = row['max_temp_lag1']
                r['neighbor_avg_precip_7d'] = row['sum_precipitation_7d']
            else:
                n_max, n_precip = [], []
                for j in adj.get(city_to_idx[city], []):
                    nc = idx_to_city[j]
                    if nc in day_map.index:
                        n_max.append(day_map.loc[nc, 'max_temp_lag1'])
                        n_precip.append(day_map.loc[nc, 'sum_precipitation_7d'])
                r['neighbor_avg_max_temp'] = float(np.mean(n_max)) if n_max else row['max_temp_lag1']
                r['neighbor_avg_precip_7d'] = float(np.mean(n_precip)) if n_precip else row['sum_precipitation_7d']
            out.append(r)
    return pd.DataFrame(out)


def build_weather_forecast_dataset(rebuild_graph=True, out_dir=DATASET_DIR):
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(GRAPH_WEATHER_DIR, exist_ok=True)

    raw = load_weather_raw()
    print(f'气象原始: {len(raw)} 行, {raw["city"].nunique()} 城')

    if rebuild_graph or not os.path.exists(os.path.join(GRAPH_WEATHER_DIR, 'graph_meta.json')):
        graph = build_city_graph(sorted(WEATHER_CITIES))
        save_graph(graph, GRAPH_WEATHER_DIR)
    else:
        graph = load_graph(GRAPH_WEATHER_DIR)

    all_rows = []
    for city in sorted(WEATHER_CITIES):
        cdf = raw[raw['city'] == city]
        rows = _build_city_series(cdf)
        all_rows.extend(rows)
        print(f'  {city}: {len(rows)} 样本')

    df = pd.DataFrame(all_rows)
    df = _add_neighbor_features(df, graph)
    df = compute_split(df, 'date', TEST_START_DATE)

    # 降水概率：在训练集上拟合校准器，写入各 horizon 目标
    train_mask = df['split'] == 'train'
    calibrator = PrecipProbCalibrator()
    calibrator.fit(
        df.loc[train_mask, 'target_precipitation_h1'],
        df.loc[train_mask, 'target_is_rainy_h1'],
    )
    df = add_precip_prob_targets(df, calibrator, FORECAST_HORIZON)
    calibrator.save(os.path.join(out_dir, 'precip_prob_calibrator.pkl'))

    out_path = os.path.join(out_dir, 'weather_forecast_h7.csv')
    df.to_csv(out_path, index=False, encoding='utf-8-sig')

    meta = {
        'domain': 'weather',
        'cities': len(WEATHER_CITIES),
        'samples': len(df),
        'train_samples': int((df['split'] == 'train').sum()),
        'test_samples': int((df['split'] == 'test').sum()),
        'input_cols': WEATHER_INPUT_COLS,
        'targets': WEATHER_ALL_TARGETS,
        'horizon': FORECAST_HORIZON,
        'test_start_date': TEST_START_DATE,
        'precip_prob_method': 'logistic_on_precip + blend_with_is_rainy',
    }
    with open(os.path.join(out_dir, 'weather_forecast_meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f'气象预测集 → {out_path} ({len(df)} 样本，含风向/降水概率)')
    return df, meta
