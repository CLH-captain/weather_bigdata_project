"""对 clean/overlap 做最终补全：所有可视化字段 100% 填满。

python backend/scripts/finalize_clean_overlap.py
"""
import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import PROJECT_ROOT
from scripts.cleaning_utils import (
    align_air_with_weather,
    finalize_air_hourly_df,
    finalize_weather_df,
    finalize_weather_hourly_df,
)

OUT = Path(PROJECT_ROOT) / 'data' / 'warehouse' / 'clean' / 'overlap'


def _audit_weather(df: pd.DataFrame) -> dict:
    cols = [
        'day_weather', 'night_weather', 'max_temp', 'min_temp', 'humidity',
        'precipitation', 'wind_direction', 'wind_speed_ms', 'wind_level', 'pressure_hpa',
    ]
    return {c: round((1 - df[c].isna().mean()) * 100, 1) for c in cols if c in df.columns}


def _audit_air(df: pd.DataFrame) -> dict:
    cols = ['aqi', 'air_quality', 'pm25', 'pm10', 'no2', 'so2', 'o3', 'co']
    return {c: round((1 - df[c].isna().mean()) * 100, 1) for c in cols}


def run_finalize(*, verbose: bool = True) -> dict:
    """补全 overlap CSV 并返回审计报告。可被 clean_overlap_data 复用。"""
    if verbose:
        print('=== 最终补全 clean/overlap ===')
    w_parts = []
    for fp in sorted((OUT / 'weather_daily').glob('*.csv')):
        df = pd.read_csv(fp, encoding='utf-8-sig')
        df = finalize_weather_df(df)
        df.to_csv(fp, index=False, encoding='utf-8-sig')
        w_parts.append(df)
        print(f'  气象日级 {fp.name}: {len(df):,} 行')
    weather_all = pd.concat(w_parts, ignore_index=True)

    a_parts = []
    air_all_raw = pd.concat([
        pd.read_csv(f, encoding='utf-8-sig') for f in sorted((OUT / 'air_daily').glob('*.csv'))
    ], ignore_index=True)
    air_all = align_air_with_weather(weather_all, air_all_raw)
    for year, grp in air_all.groupby('year'):
        fp = OUT / 'air_daily' / f'air_daily_{int(year)}.csv'
        cols = ['city', 'date', 'year', 'month', 'season', 'aqi', 'air_quality',
                'pm25', 'pm10', 'no2', 'so2', 'o3', 'co', 'valid_hours']
        grp[cols].to_csv(fp, index=False, encoding='utf-8-sig')
        a_parts.append(grp)
        print(f'  空气日级 air_daily_{int(year)}.csv: {len(grp):,} 行')

    for fp in sorted((OUT / 'weather_hourly').glob('*.csv')):
        print(f'  气象小时 {fp.name} ...')
        parts = []
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', chunksize=100_000):
            parts.append(finalize_weather_hourly_df(chunk))
        out = pd.concat(parts, ignore_index=True)
        out.to_csv(fp, index=False, encoding='utf-8-sig')

    for fp in sorted((OUT / 'air_hourly').glob('*.csv')):
        print(f'  空气小时 {fp.name} ...')
        parts = []
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', chunksize=100_000):
            parts.append(finalize_air_hourly_df(chunk))
        out = pd.concat(parts, ignore_index=True)
        out.to_csv(fp, index=False, encoding='utf-8-sig')

    air_final = pd.concat(a_parts, ignore_index=True)
    report = {
        'weather_field_pct': _audit_weather(weather_all),
        'air_field_pct': _audit_air(air_final),
        'weather_rows': len(weather_all),
        'air_rows': len(air_final),
        'weather_air_date_match': int(
            weather_all.merge(air_final, on=['city', 'date'], how='inner').shape[0]
        ),
    }
    (OUT / 'finalize_report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8',
    )
    if verbose:
        print('\n=== 补全完成 ===')
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main():
    run_finalize(verbose=True)


if __name__ == '__main__':
    main()
