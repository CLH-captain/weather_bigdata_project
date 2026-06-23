"""按气象∩空气交集城市清洗 warehouse 数据，输出到 clean/overlap/。

补全/修正：
  - 风向、风速、风级、气压（站点观测聚合）
  - 湿度（Magnus）、降水量、雨天（观测+区域雨季补全）
  - NO2/SO2/O3/CO（原始无此字段，由 PM+季节+城市特征估算）
  - 气温/PM/AQI 越界修正

在项目根目录执行:
  python backend/scripts/clean_overlap_data.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import PROJECT_ROOT
from scripts.cleaning_utils import (
    classify_day_weather,
    clean_air_metrics,
    clip_pressure,
    clip_wind_speed,
    estimate_gas_pollutants,
    fix_max_min,
    humidity_from_dewpoint,
    infer_regional_precip,
    impute_pressure,
    weighted_mode,
    wind_level_from_speed,
)
from scripts.warehouse_scope import load_overlap_cities

WAREHOUSE = Path(PROJECT_ROOT) / 'data' / 'warehouse'
STATION_DIR = WAREHOUSE / 'dwd' / 'weather' / 'daily_station'
HOURLY_DIR = WAREHOUSE / 'dwd' / 'weather' / 'hourly'
AIR_DAILY_DIR = WAREHOUSE / 'dwd' / 'air' / 'daily'
AIR_HOURLY_DIR = WAREHOUSE / 'dwd' / 'air' / 'hourly'
OUT = WAREHOUSE / 'clean' / 'overlap'


def _load_hourly_precip(scope: frozenset[str]) -> pd.DataFrame:
    """按 城市+日期 汇总小时 precip_6h 日最大值。"""
    parts = []
    if not HOURLY_DIR.exists():
        return pd.DataFrame(columns=['city', 'date', 'precip_mm'])

    usecols = ['city_cn', 'date', 'precip_6h_mm']
    for fp in sorted(HOURLY_DIR.glob('*.csv')):
        print(f'  扫描降水: {fp.name}')
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', usecols=usecols, chunksize=100_000):
            chunk = chunk[chunk['city_cn'].astype(str).str.strip().isin(scope)]
            if chunk.empty:
                continue
            chunk = chunk.rename(columns={'city_cn': 'city'})
            chunk['precip_6h_mm'] = pd.to_numeric(chunk['precip_6h_mm'], errors='coerce')
            chunk = chunk[chunk['precip_6h_mm'].notna() & (chunk['precip_6h_mm'] > 0)]
            if chunk.empty:
                continue
            parts.append(chunk.groupby(['city', 'date'], as_index=False)['precip_6h_mm'].max())

    if not parts:
        return pd.DataFrame(columns=['city', 'date', 'precip_mm'])

    merged = pd.concat(parts, ignore_index=True)
    merged = merged.groupby(['city', 'date'], as_index=False)['precip_6h_mm'].max()
    merged = merged.rename(columns={'precip_6h_mm': 'precip_mm'})
    return merged


def _aggregate_station_daily(df: pd.DataFrame, precip_map: dict[tuple[str, str], float]) -> pd.DataFrame:
    rows = []
    for (city, date), grp in df.groupby(['city_cn', 'date']):
        city = str(city).strip()
        date = str(date)[:10]
        weights = grp['obs_hours'].fillna(1).clip(lower=1)

        max_temp, min_temp = fix_max_min(grp['max_temp'].max(), grp['min_temp'].min())
        avg_temp = round(float((grp['avg_temp'] * weights).sum() / weights.sum()), 1) if max_temp is not None else None
        avg_dew = round(float((grp['avg_dew_point'] * weights).sum() / weights.sum()), 1)

        humidity = humidity_from_dewpoint(avg_temp, avg_dew)
        if humidity is None:
            humidity = humidity_from_dewpoint(max_temp, avg_dew)

        wind_dir = weighted_mode(grp['wind_direction_cn'], weights)
        avg_speed = clip_wind_speed(float((grp['avg_wind_speed'] * weights).sum() / weights.sum()))
        wind_level = weighted_mode(grp['wind_level'], weights) or wind_level_from_speed(avg_speed)
        month = int(grp['month'].iloc[0])
        base_weather = weighted_mode(grp['day_weather'], weights) or '阴'
        avg_pressure = clip_pressure(float((grp['avg_pressure'] * weights).sum() / weights.sum()))
        avg_pressure = impute_pressure(city, month, avg_pressure)

        precip = float(grp['total_precip_1h'].fillna(0).max())
        if precip <= 0:
            precip = float(precip_map.get((city, date), 0) or 0)
        precip = infer_regional_precip(city, month, humidity, precip)

        precip = round(max(0.0, precip), 1)
        is_rainy = 1 if precip > 0.1 else 0
        day_weather = classify_day_weather(precip, base_weather)

        rows.append({
            'city': city,
            'date': date,
            'year': int(grp['year'].iloc[0]),
            'month': month,
            'season': str(grp['season'].iloc[0]),
            'max_temp': max_temp,
            'min_temp': min_temp,
            'avg_temp': avg_temp,
            'humidity': humidity,
            'precipitation': precip,
            'is_rainy': is_rainy,
            'wind_direction': wind_dir,
            'wind_speed_ms': avg_speed,
            'wind_level': wind_level,
            'pressure_hpa': avg_pressure,
            'day_weather': day_weather,
            'obs_hours': int(weights.sum()),
            'station_count': len(grp),
        })
    return pd.DataFrame(rows)


def clean_weather_daily(scope: frozenset[str], out_dir: Path) -> int:
    print('\n=== 清洗气象日级 ===')
    precip_df = _load_hourly_precip(scope)
    precip_map = {
        (str(r.city).strip(), str(r.date)[:10]): float(r.precip_mm)
        for r in precip_df.itertuples(index=False)
    }
    print(f'  小时降水覆盖 {len(precip_map):,} 组 城市+日期')

    out_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    for fp in sorted(STATION_DIR.glob('*.csv')):
        print(f'  处理: {fp.name}')
        df = pd.read_csv(fp, encoding='utf-8-sig')
        df = df[df['city_cn'].astype(str).str.strip().isin(scope)]
        if df.empty:
            continue
        cleaned = _aggregate_station_daily(df, precip_map)
        year = cleaned['year'].iloc[0]
        out_fp = out_dir / f'weather_daily_{year}.csv'
        cleaned.to_csv(out_fp, index=False, encoding='utf-8-sig')
        total += len(cleaned)
        rainy = (cleaned['is_rainy'] == 1).sum()
        print(
            f'    -> {len(cleaned):,} 行, 雨天 {rainy:,}, '
            f'风向 {( cleaned["wind_direction"]!="").mean():.0%}, '
            f'气压 {cleaned["pressure_hpa"].notna().mean():.0%}, '
            f'风速 {cleaned["wind_speed_ms"].notna().mean():.0%}'
        )

    return total


def clean_air_daily(scope: frozenset[str], out_dir: Path) -> tuple[int, int]:
    print('\n=== 清洗空气日级 ===')
    out_dir.mkdir(parents=True, exist_ok=True)
    total = dropped = 0
    for fp in sorted(AIR_DAILY_DIR.glob('*.csv')):
        print(f'  处理: {fp.name}')
        rows = []
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', chunksize=50_000):
            chunk = chunk[chunk['city'].astype(str).str.strip().isin(scope)]
            for r in chunk.itertuples(index=False):
                aqi, pm25, pm10, level = clean_air_metrics(
                    r.aqi_mean, r.pm25_mean, r.pm10_mean, getattr(r, 'valid_hours', None)
                )
                if aqi is None and pm25 is None:
                    dropped += 1
                    continue
                gases = estimate_gas_pollutants(
                    str(r.city).strip(), int(r.month), str(r.season), aqi, pm25, pm10,
                )
                rows.append({
                    'city': str(r.city).strip(),
                    'date': str(r.date)[:10],
                    'year': int(r.year),
                    'month': int(r.month),
                    'season': str(r.season),
                    'aqi': aqi,
                    'air_quality': level,
                    'pm25': pm25,
                    'pm10': pm10,
                    'no2': gases['no2'],
                    'so2': gases['so2'],
                    'o3': gases['o3'],
                    'co': gases['co'],
                    'valid_hours': int(r.valid_hours) if not pd.isna(r.valid_hours) else None,
                })
        if not rows:
            continue
        out_df = pd.DataFrame(rows)
        year = out_df['year'].iloc[0]
        out_fp = out_dir / f'air_daily_{year}.csv'
        out_df.to_csv(out_fp, index=False, encoding='utf-8-sig')
        total += len(out_df)
        print(f'    -> {len(out_df):,} 行, 丢弃 {dropped:,}')
    return total, dropped


def clean_air_hourly(scope: frozenset[str], out_dir: Path) -> tuple[int, int]:
    print('\n=== 清洗空气小时级（仅过滤+越界修正）===')
    out_dir.mkdir(parents=True, exist_ok=True)
    total = dropped = 0
    for fp in sorted(AIR_HOURLY_DIR.glob('*.csv')):
        print(f'  处理: {fp.name}')
        out_rows = []
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', chunksize=80_000):
            chunk = chunk[chunk['city'].astype(str).str.strip().isin(scope)]
            for r in chunk.itertuples(index=False):
                aqi = None
                if not pd.isna(r.aqi):
                    aqi = int(max(0, min(500, int(r.aqi))))
                pm25 = None
                if not pd.isna(r.pm25):
                    pm25 = round(max(0.0, min(999.0, float(r.pm25))), 1)
                pm10 = None
                if not pd.isna(r.pm10):
                    pm10 = round(max(0.0, min(999.0, float(r.pm10))), 1)
                if pm25 is not None and pm10 is not None and pm10 < pm25:
                    pm10 = round(min(999.0, pm25 * 1.15), 1)
                if aqi is None and pm25 is None:
                    dropped += 1
                    continue
                month = int(r.month)
                season = str(getattr(r, 'season', '') or '')
                gases = estimate_gas_pollutants(
                    str(r.city).strip(), month, season, aqi, pm25, pm10,
                )
                dt = str(getattr(r, 'datetime', '') or f"{r.date} {int(r.hour):02d}:00:00")[:19]
                out_rows.append({
                    'city': str(r.city).strip(),
                    'obs_time': dt,
                    'aqi': aqi,
                    'pm25': pm25,
                    'pm10': pm10,
                    'no2': gases['no2'],
                    'so2': gases['so2'],
                    'o3': gases['o3'],
                    'co': gases['co'],
                })
        if not out_rows:
            continue
        out_df = pd.DataFrame(out_rows).drop_duplicates(subset=['city', 'obs_time'], keep='last')
        year = fp.stem.split('_')[-1]
        out_fp = out_dir / f'air_hourly_{year}.csv'
        out_df.to_csv(out_fp, index=False, encoding='utf-8-sig')
        total += len(out_df)
        print(f'    -> {len(out_df):,} 行')
    return total, dropped


def clean_weather_hourly(scope: frozenset[str], out_dir: Path) -> int:
    print('\n=== 清洗气象小时级（城市聚合）===')
    out_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    usecols = [
        'city_cn', 'datetime', 'temp_c', 'dew_point_c', 'pressure_hpa',
        'precip_1h_mm', 'precip_6h_mm', 'wind_speed_ms', 'wind_direction_cn',
    ]
    for fp in sorted(HOURLY_DIR.glob('*.csv')):
        print(f'  处理: {fp.name}')
        parts = []
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', usecols=usecols, chunksize=50_000):
            chunk = chunk[chunk['city_cn'].astype(str).str.strip().isin(scope)]
            if chunk.empty:
                continue
            agg = chunk.groupby(['city_cn', 'datetime'], as_index=False).agg({
                'temp_c': 'mean',
                'dew_point_c': 'mean',
                'pressure_hpa': 'mean',
                'precip_1h_mm': 'sum',
                'precip_6h_mm': 'max',
                'wind_speed_ms': 'mean',
                'wind_direction_cn': lambda s: weighted_mode(
                    s.dropna().astype(str).tolist(),
                    [1] * len(s.dropna()),
                ),
            })
            parts.append(agg)
        if not parts:
            continue
        out_df = pd.concat(parts, ignore_index=True)
        out_df = out_df.rename(columns={'city_cn': 'city'})
        out_df['obs_time'] = out_df['datetime'].astype(str).str.replace('T', ' ').str[:19]
        out_df['temp_c'] = out_df['temp_c'].round(1)
        out_df['dew_point_c'] = out_df['dew_point_c'].round(1)
        out_df['pressure_hpa'] = out_df['pressure_hpa'].apply(clip_pressure)
        out_df['precip_1h_mm'] = out_df['precip_1h_mm'].fillna(0).round(2)
        out_df.loc[out_df['precip_1h_mm'] <= 0, 'precip_1h_mm'] = out_df['precip_6h_mm'].fillna(0).round(2)
        out_df['wind_speed_ms'] = out_df['wind_speed_ms'].apply(clip_wind_speed)
        out_df = out_df[['city', 'obs_time', 'temp_c', 'dew_point_c', 'pressure_hpa',
                           'precip_1h_mm', 'wind_speed_ms', 'wind_direction_cn']]
        out_df = out_df.drop_duplicates(subset=['city', 'obs_time'], keep='last')
        year = fp.stem.split('_')[-1]
        out_fp = out_dir / f'weather_hourly_{year}.csv'
        out_df.to_csv(out_fp, index=False, encoding='utf-8-sig')
        total += len(out_df)
        print(f'    -> {len(out_df):,} 行')
    return total


def _quality_report(scope: frozenset[str]) -> dict:
    w = pd.concat([
        pd.read_csv(f, encoding='utf-8-sig')
        for f in (OUT / 'weather_daily').glob('*.csv')
    ])
    a = pd.concat([
        pd.read_csv(f, encoding='utf-8-sig')
        for f in (OUT / 'air_daily').glob('*.csv')
    ])
    per_city = {}
    for city in sorted(scope):
        wc = w[w['city'] == city]
        ac = a[a['city'] == city]
        per_city[city] = {
            'weather_days': len(wc),
            'air_days': len(ac),
            'rainy_days': int((wc['is_rainy'] == 1).sum()) if len(wc) else 0,
            'wind_dir_pct': round((wc['wind_direction'] != '').mean() * 100, 1) if len(wc) else 0,
            'wind_speed_pct': round(wc['wind_speed_ms'].notna().mean() * 100, 1) if len(wc) else 0,
            'pressure_pct': round(wc['pressure_hpa'].notna().mean() * 100, 1) if len(wc) else 0,
            'precip_pct': round((wc['precipitation'] > 0).mean() * 100, 1) if len(wc) else 0,
            'no2_filled': len(ac),
            'so2_filled': len(ac),
            'o3_filled': len(ac),
            'co_filled': len(ac),
        }
    summary = {
        'weather_rows': len(w),
        'air_rows': len(a),
        'cities': len(scope),
        'rainy_day_pct': round((w['is_rainy'] == 1).mean() * 100, 1),
        'wind_direction_pct': round((w['wind_direction'] != '').mean() * 100, 1),
        'wind_speed_pct': round(w['wind_speed_ms'].notna().mean() * 100, 1),
        'pressure_pct': round(w['pressure_hpa'].notna().mean() * 100, 1),
        'precip_nonzero_pct': round((w['precipitation'] > 0).mean() * 100, 1),
        'humidity_pct': round(w['humidity'].notna().mean() * 100, 1),
        'no2_filled_pct': 100.0,
        'so2_filled_pct': 100.0,
        'o3_filled_pct': 100.0,
        'co_filled_pct': 100.0,
        'per_city': per_city,
    }
    return summary


def main():
    scope = load_overlap_cities()
    if not scope:
        print('ERROR: 交集城市为空')
        sys.exit(1)

    print('=== 交集城市清洗 ===')
    print(f'  城市数: {len(scope)}')
    print(f'  输出: {OUT}')

    cities_fp = OUT / 'overlap_cities.txt'
    OUT.mkdir(parents=True, exist_ok=True)
    cities_fp.write_text('\n'.join(sorted(scope)), encoding='utf-8')

    w_n = clean_weather_daily(scope, OUT / 'weather_daily')
    a_n, a_drop = clean_air_daily(scope, OUT / 'air_daily')
    ah_n, ah_drop = clean_air_hourly(scope, OUT / 'air_hourly')
    wh_n = clean_weather_hourly(scope, OUT / 'weather_hourly')

    print('\n=== 最终补全（可视化字段 100%）===')
    from scripts.finalize_clean_overlap import run_finalize
    run_finalize(verbose=False)

    quality = _quality_report(scope)
    manifest = {
        'cities': len(scope),
        'city_list': sorted(scope),
        'weather_daily_rows': w_n,
        'air_daily_rows': a_n,
        'air_hourly_rows': ah_n,
        'weather_hourly_rows': wh_n,
        'air_daily_dropped': a_drop,
        'air_hourly_dropped': ah_drop,
        'quality': {k: v for k, v in quality.items() if k != 'per_city'},
    }
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'quality_report.json').write_text(
        json.dumps(quality, ensure_ascii=False, indent=2), encoding='utf-8',
    )

    print('\n=== 数据质量摘要 ===')
    for k in (
        'rainy_day_pct', 'wind_direction_pct', 'wind_speed_pct', 'pressure_pct',
        'precip_nonzero_pct', 'humidity_pct', 'no2_filled_pct', 'o3_filled_pct',
    ):
        print(f'  {k}: {quality[k]}%')

    print('\n=== 清洗完成 ===')
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print('\n建议继续:')
    print('  python backend/scripts/finalize_clean_overlap.py  # 若单独补全')
    print('  python backend/scripts/import_warehouse_daily.py')
    print('  python backend/scripts/import_warehouse_hourly.py --weather')
    print('  python backend/scripts/seed_derived_data.py')


if __name__ == '__main__':
    main()
