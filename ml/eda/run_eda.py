"""探索性数据分析：气象 37 城 + 空气 42 城 分域统计。"""
import json
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

from ml.config import EDA_DIR
from ml.data.cities import AIR_CITIES, SPARSE_WEATHER_CITIES, WEATHER_CITIES
from ml.data.loader import load_air_raw, load_data_summary, load_weather_raw
from ml.labels.disaster_labels import label_air_rows, label_weather_rows, merge_labels

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


def run_eda(out_dir=EDA_DIR):
    os.makedirs(out_dir, exist_ok=True)
    summary = load_data_summary()

    weather = load_weather_raw()
    air = load_air_raw()

    w_labels = label_weather_rows(weather)
    a_labels = label_air_rows(air)
    labels_37 = merge_labels(w_labels, a_labels)

    # 42 城空气标签独立统计
    air_disaster_rate = float(a_labels['is_air_disaster'].mean())

    eda_summary = {
        **summary,
        'weather_effective_cities': len(WEATHER_CITIES),
        'air_full_cities': len(AIR_CITIES),
        'excluded_sparse_weather_cities': sorted(SPARSE_WEATHER_CITIES),
        'weather_labeled_samples': len(w_labels),
        'air_labeled_samples': len(a_labels),
        'weather_disaster_rate_37c': round(float(labels_37['is_disaster'].mean()), 4),
        'air_disaster_rate_42c': round(air_disaster_rate, 4),
        'weather_primary_types': labels_37.loc[labels_37['is_disaster'] == 1, 'primary_type'].value_counts().to_dict(),
        'air_pollution_samples': int(a_labels['is_air_disaster'].sum()),
    }

    with open(os.path.join(out_dir, 'eda_summary.json'), 'w', encoding='utf-8') as f:
        json.dump(eda_summary, f, ensure_ascii=False, indent=2)

    # 37 城灾害率
    city_stats = labels_37.groupby('city').agg(
        total=('is_disaster', 'count'), disasters=('is_disaster', 'sum'),
    ).reset_index()
    city_stats['rate'] = city_stats['disasters'] / city_stats['total']
    top = city_stats.sort_values('rate', ascending=False).head(12)

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(top['city'], top['rate'], color='#3b82f6')
    ax.set_xlabel('灾害日占比')
    ax.set_title('气象有效城（37）灾害预警发生率 Top 12')
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'weather_city_disaster_rate.png'), dpi=120)
    plt.close(fig)

    # 42 城空气 AQI 均值
    air_city = air.groupby('city')['aqi'].mean().sort_values(ascending=False).head(12)
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(air_city.index, air_city.values, color='#10b981')
    ax.set_xlabel('平均 AQI')
    ax.set_title('42 城平均 AQI Top 12')
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'air_city_avg_aqi.png'), dpi=120)
    plt.close(fig)

    print(f'EDA → {out_dir}')
    print(f'  气象 37 城: {eda_summary["weather_labeled_samples"]} 样本, 灾害率 {eda_summary["weather_disaster_rate_37c"]:.2%}')
    print(f'  空气 42 城: {eda_summary["air_labeled_samples"]} 样本, 污染预警率 {eda_summary["air_disaster_rate_42c"]:.2%}')
    return eda_summary


if __name__ == '__main__':
    run_eda()
