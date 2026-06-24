"""空气域特征与 7 日预测样本（42 城）。"""
import json
import os

import numpy as np
import pandas as pd

from ml.config import (
    AIR_INPUT_COLS, AIR_REG_TARGETS, DATASET_DIR, FORECAST_HORIZON,
    GRAPH_AIR_DIR, HISTORY_LONG, TEST_START_DATE,
)
from ml.data.cities import AIR_CITIES
from ml.data.loader import load_air_raw
from ml.features.common import blend_mean, compute_split, get_season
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
            'aqi_lag1': float(df.iloc[i - 1]['aqi'] or 0),
            'aqi_lag2': float(df.iloc[i - 2]['aqi'] or 0),
            'aqi_lag3': float(df.iloc[i - 3]['aqi'] or 0),
            'pm25_lag1': float(df.iloc[i - 1]['pm25'] or 0),
            'pm25_lag2': float(df.iloc[i - 2]['pm25'] or 0),
            'pm25_lag3': float(df.iloc[i - 3]['pm25'] or 0),
            'pm10_lag1': float(df.iloc[i - 1]['pm10'] or 0),
            'o3_lag1': float(df.iloc[i - 1]['o3'] or 0),
            'avg_aqi_7d': blend_mean(
                h7['aqi'].mean() or 0, h14['aqi'].mean() or 0, h21['aqi'].mean() or 0),
            'avg_pm25_7d': blend_mean(
                h7['pm25'].mean() or 0, h14['pm25'].mean() or 0, h21['pm25'].mean() or 0),
            'avg_pm10_7d': blend_mean(
                h7['pm10'].mean() or 0, h14['pm10'].mean() or 0, h21['pm10'].mean() or 0),
            'avg_o3_7d': blend_mean(
                h7['o3'].mean() or 0, h14['o3'].mean() or 0, h21['o3'].mean() or 0),
        }
        for h in range(1, FORECAST_HORIZON + 1):
            tgt = df.iloc[i + h]
            for t in AIR_REG_TARGETS:
                feat[f'target_{t}_h{h}'] = float(tgt[t] if pd.notna(tgt[t]) else 0)
        rows.append(feat)
    return rows


def _add_neighbor_features(samples_df, graph):
    city_to_idx = graph['city_to_idx']
    adj = graph['adj_list']
    idx_to_city = graph['idx_to_city']
    out = []
    for dt, day_df in samples_df.groupby('date'):
        day_map = day_df.set_index('city')
        for _, row in day_df.iterrows():
            city = row['city']
            r = row.to_dict()
            if city not in city_to_idx:
                r['neighbor_avg_aqi'] = row['aqi_lag1']
                r['neighbor_avg_pm25'] = row['pm25_lag1']
            else:
                n_aqi, n_pm25 = [], []
                for j in adj.get(city_to_idx[city], []):
                    nc = idx_to_city[j]
                    if nc in day_map.index:
                        n_aqi.append(day_map.loc[nc, 'aqi_lag1'])
                        n_pm25.append(day_map.loc[nc, 'pm25_lag1'])
                r['neighbor_avg_aqi'] = float(np.mean(n_aqi)) if n_aqi else row['aqi_lag1']
                r['neighbor_avg_pm25'] = float(np.mean(n_pm25)) if n_pm25 else row['pm25_lag1']
            out.append(r)
    return pd.DataFrame(out)


def build_air_forecast_dataset(rebuild_graph=True, out_dir=DATASET_DIR):
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(GRAPH_AIR_DIR, exist_ok=True)

    raw = load_air_raw()
    print(f'空气原始: {len(raw)} 行, {raw["city"].nunique()} 城')

    if rebuild_graph or not os.path.exists(os.path.join(GRAPH_AIR_DIR, 'graph_meta.json')):
        graph = build_city_graph(sorted(AIR_CITIES))
        save_graph(graph, GRAPH_AIR_DIR)
    else:
        graph = load_graph(GRAPH_AIR_DIR)

    all_rows = []
    for city in sorted(AIR_CITIES):
        cdf = raw[raw['city'] == city]
        rows = _build_city_series(cdf)
        all_rows.extend(rows)
        print(f'  {city}: {len(rows)} 样本')

    df = pd.DataFrame(all_rows)
    df = _add_neighbor_features(df, graph)
    df = compute_split(df, 'date', TEST_START_DATE)

    out_path = os.path.join(out_dir, 'air_forecast_h7.csv')
    df.to_csv(out_path, index=False, encoding='utf-8-sig')

    meta = {
        'domain': 'air',
        'cities': len(AIR_CITIES),
        'samples': len(df),
        'train_samples': int((df['split'] == 'train').sum()),
        'test_samples': int((df['split'] == 'test').sum()),
        'input_cols': AIR_INPUT_COLS,
        'targets': AIR_REG_TARGETS,
        'horizon': FORECAST_HORIZON,
        'test_start_date': TEST_START_DATE,
    }
    with open(os.path.join(out_dir, 'air_forecast_meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f'空气预测集 → {out_path} ({len(df)} 样本)')
    return df, meta
