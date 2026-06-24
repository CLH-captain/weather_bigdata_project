"""构建 ML 训练数据集：tabular 特征 + 图邻居特征 + 灾害标签。"""
import json
import os

import numpy as np
import pandas as pd

from ml.config import ALL_FEATURE_COLS, DATASET_DIR, FEATURE_COLS, GRAPH_FEATURE_COLS, TEST_START_DATE
from ml.data.loader import load_air_quality, load_train_features, load_weather_with_prev
from ml.graph.build_graph import build_city_graph, load_graph, save_graph
from ml.labels.disaster_labels import label_air_rows, label_weather_rows, merge_labels


def _compute_neighbor_features(features_df, labels_df, graph):
    """按日期聚合邻居节点特征。"""
    city_to_idx = graph['city_to_idx']
    adj_list = graph['adj_list']
    idx_to_city = graph['idx_to_city']

    # 城市-日期的快速查找表
    feat_lookup = features_df.set_index(['city', 'feature_date'])
    label_lookup = labels_df.set_index(['city', 'date'])

    neighbor_rows = []
    dates = sorted(features_df['feature_date'].unique())

    for dt in dates:
        dt_ts = pd.Timestamp(dt)
        # 当日各城特征
        day_feat = features_df[features_df['feature_date'] == dt].set_index('city')
        # 近 30 日灾害率（按城市）
        window_start = dt_ts - pd.Timedelta(days=30)
        recent = labels_df[(labels_df['date'] >= window_start) & (labels_df['date'] < dt_ts)]
        city_disaster_rate = recent.groupby('city')['is_disaster'].mean().to_dict()

        for city in day_feat.index:
            if city not in city_to_idx:
                continue
            i = city_to_idx[city]
            neighbors = adj_list.get(i, [])
            if not neighbors:
                neighbor_rows.append({
                    'city': city, 'feature_date': dt_ts,
                    'neighbor_avg_max_temp_lag1': day_feat.loc[city, 'max_temp_lag1'],
                    'neighbor_avg_min_temp_lag1': day_feat.loc[city, 'min_temp_lag1'],
                    'neighbor_avg_precip_7d': day_feat.loc[city, 'sum_precipitation_7d'],
                    'neighbor_disaster_rate_30d': city_disaster_rate.get(city, 0.0),
                })
                continue

            n_max, n_min, n_precip, n_disaster = [], [], [], []
            for j in neighbors:
                nc = idx_to_city[j]
                if nc in day_feat.index:
                    n_max.append(day_feat.loc[nc, 'max_temp_lag1'])
                    n_min.append(day_feat.loc[nc, 'min_temp_lag1'])
                    n_precip.append(day_feat.loc[nc, 'sum_precipitation_7d'])
                n_disaster.append(city_disaster_rate.get(nc, 0.0))

            neighbor_rows.append({
                'city': city, 'feature_date': dt_ts,
                'neighbor_avg_max_temp_lag1': float(np.mean(n_max)) if n_max else 0.0,
                'neighbor_avg_min_temp_lag1': float(np.mean(n_min)) if n_min else 0.0,
                'neighbor_avg_precip_7d': float(np.mean(n_precip)) if n_precip else 0.0,
                'neighbor_disaster_rate_30d': float(np.mean(n_disaster)) if n_disaster else 0.0,
            })

    return pd.DataFrame(neighbor_rows)


def build_dataset(out_dir=DATASET_DIR, rebuild_graph=False):
    os.makedirs(out_dir, exist_ok=True)

    print('加载数据...')
    features = load_train_features()
    weather = load_weather_with_prev()
    air = load_air_quality()

    print('生成标签...')
    w_labels = label_weather_rows(weather)
    a_labels = label_air_rows(air)
    labels = merge_labels(w_labels, a_labels)

    print('构建空间图...')
    cities = sorted(features['city'].unique())
    from ml.config import GRAPH_DIR
    if rebuild_graph or not os.path.exists(os.path.join(GRAPH_DIR, 'graph_meta.json')):
        graph = build_city_graph(cities)
        save_graph(graph, GRAPH_DIR)
    else:
        graph = load_graph(GRAPH_DIR)

    print('计算图邻居特征...')
    neighbor_df = _compute_neighbor_features(features, labels, graph)

    print('合并特征与标签...')
    dataset = features.merge(
        neighbor_df, on=['city', 'feature_date'], how='left',
    ).merge(
        labels[['city', 'date', 'is_disaster', 'primary_type', 'primary_level', 'warning_count']],
        left_on=['city', 'feature_date'],
        right_on=['city', 'date'],
        how='inner',
    ).drop(columns=['date'])

    # 填充图特征缺失
    for col in GRAPH_FEATURE_COLS:
        dataset[col] = dataset[col].fillna(0.0)

    dataset['split'] = np.where(
        dataset['feature_date'] >= pd.Timestamp(TEST_START_DATE), 'test', 'train'
    )

    out_csv = os.path.join(out_dir, 'disaster_dataset.csv')
    dataset.to_csv(out_csv, index=False, encoding='utf-8-sig')

    meta = {
        'total_samples': len(dataset),
        'train_samples': int((dataset['split'] == 'train').sum()),
        'test_samples': int((dataset['split'] == 'test').sum()),
        'disaster_rate': round(float(dataset['is_disaster'].mean()), 4),
        'train_disaster_rate': round(float(dataset.loc[dataset['split'] == 'train', 'is_disaster'].mean()), 4),
        'test_disaster_rate': round(float(dataset.loc[dataset['split'] == 'test', 'is_disaster'].mean()), 4),
        'feature_cols': ALL_FEATURE_COLS,
        'test_start_date': TEST_START_DATE,
        'cities': len(cities),
        'primary_type_distribution': dataset.loc[dataset['is_disaster'] == 1, 'primary_type'].value_counts().to_dict(),
    }
    with open(os.path.join(out_dir, 'dataset_meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f'数据集完成 → {out_csv}')
    print(f'  样本: {meta["total_samples"]} (train {meta["train_samples"]}, test {meta["test_samples"]})')
    print(f'  灾害率: {meta["disaster_rate"]:.2%}')
    return dataset, meta


if __name__ == '__main__':
    build_dataset(rebuild_graph=True)
