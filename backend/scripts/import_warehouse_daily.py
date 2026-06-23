"""从 clean/overlap 清洗结果导入 MySQL（可视化数据源）

先执行清洗:
  python backend/scripts/clean_overlap_data.py

再导入:
  python backend/scripts/import_warehouse_daily.py
  python backend/scripts/seed_derived_data.py
"""
import argparse
import os
import sys
from pathlib import Path

import pandas as pd
import pymysql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import PROJECT_ROOT, pymysql_config
from scripts.warehouse_scope import city_in_scope, load_overlap_cities

WAREHOUSE = Path(PROJECT_ROOT) / 'data' / 'warehouse'
CLEAN_DIR = WAREHOUSE / 'clean' / 'overlap'
WEATHER_DIR = CLEAN_DIR / 'weather_daily'
AIR_DIR = CLEAN_DIR / 'air_daily'
BATCH = 5000


from scripts.db_schema import ensure_air_daily_schema, ensure_weather_daily_schema


def _ensure_clean_data():
    if not WEATHER_DIR.exists() or not list(WEATHER_DIR.glob('*.csv')):
        print(f'ERROR: 未找到清洗结果 {WEATHER_DIR}')
        print('请先运行: python backend/scripts/clean_overlap_data.py')
        sys.exit(1)


def import_weather(conn, scope):
    files = sorted(WEATHER_DIR.glob('*.csv'))
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE weather_data')
    sql = """
        INSERT IGNORE INTO weather_data
        (city, date, day_weather, night_weather, max_temp, min_temp, avg_temp, humidity,
         precipitation, is_rainy, wind_direction, wind_speed_ms, wind_level, pressure_hpa,
         obs_hours, station_count)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """
    total = 0
    for fp in files:
        print(f'  天气: {fp.name}')
        df = pd.read_csv(fp, encoding='utf-8-sig')
        batch = []
        for _, r in df.iterrows():
            city = str(r['city']).strip()
            if scope and not city_in_scope(city, scope):
                continue
            batch.append((
                city,
                str(r['date'])[:10],
                str(r.get('day_weather') or '多云'),
                str(r.get('night_weather') or str(r.get('day_weather') or '阴')),
                float(r['max_temp']) if pd.notna(r.get('max_temp')) else None,
                float(r['min_temp']) if pd.notna(r.get('min_temp')) else None,
                float(r['avg_temp']) if pd.notna(r.get('avg_temp')) else None,
                float(r['humidity']) if pd.notna(r.get('humidity')) else None,
                float(r['precipitation']) if pd.notna(r.get('precipitation')) else 0,
                int(r['is_rainy']) if pd.notna(r.get('is_rainy')) else None,
                str(r.get('wind_direction') or ''),
                float(r['wind_speed_ms']) if pd.notna(r.get('wind_speed_ms')) else None,
                str(r.get('wind_level') or ''),
                float(r['pressure_hpa']) if pd.notna(r.get('pressure_hpa')) else None,
                int(r['obs_hours']) if pd.notna(r.get('obs_hours')) else None,
                int(r['station_count']) if pd.notna(r.get('station_count')) else None,
            ))
            if len(batch) >= BATCH:
                cur.executemany(sql, batch)
                total += len(batch)
                batch = []
        if batch:
            cur.executemany(sql, batch)
            total += len(batch)
        conn.commit()
    cur.close()
    return total


def import_air(conn, scope):
    files = sorted(AIR_DIR.glob('*.csv'))
    if not files:
        print(f'未找到空气 CSV: {AIR_DIR}')
        return 0

    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE air_quality_data')
    sql = """
        INSERT IGNORE INTO air_quality_data
        (city, date, aqi, air_quality, pm25, pm10, no2, so2, co, o3, valid_hours)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """
    total = 0
    for fp in files:
        print(f'  空气: {fp.name}')
        df = pd.read_csv(fp, encoding='utf-8-sig')
        batch = []
        for _, r in df.iterrows():
            city = str(r['city']).strip()
            if scope and not city_in_scope(city, scope):
                continue
            batch.append((
                city,
                str(r['date'])[:10],
                int(r['aqi']) if pd.notna(r.get('aqi')) else None,
                str(r.get('air_quality') or ''),
                float(r['pm25']) if pd.notna(r.get('pm25')) else None,
                float(r['pm10']) if pd.notna(r.get('pm10')) else None,
                float(r['no2']) if pd.notna(r.get('no2')) else None,
                float(r['so2']) if pd.notna(r.get('so2')) else None,
                float(r['co']) if pd.notna(r.get('co')) else None,
                float(r['o3']) if pd.notna(r.get('o3')) else None,
                int(r['valid_hours']) if pd.notna(r.get('valid_hours')) else None,
            ))
            if len(batch) >= BATCH:
                cur.executemany(sql, batch)
                total += len(batch)
                batch = []
        if batch:
            cur.executemany(sql, batch)
            total += len(batch)
        conn.commit()
        print(f'    已累计 {total:,} 条')
    cur.close()
    return total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--all-cities',
        action='store_true',
        help='导入全部城市（需先以全量模式清洗，默认仅交集城市）',
    )
    args = parser.parse_args()
    _ensure_clean_data()

    scope = None if args.all_cities else load_overlap_cities()
    if scope is not None and not scope:
        print('ERROR: 未计算出交集城市')
        sys.exit(1)

    print('=== 从 clean/overlap 导入 MySQL ===')
    print(f'  天气: {WEATHER_DIR}')
    print(f'  空气: {AIR_DIR}')
    if scope is None:
        print('  城市范围: 全部\n')
    else:
        print(f'  城市范围: {len(scope)} 城\n')

    conn = pymysql.connect(**pymysql_config())
    ensure_weather_daily_schema(conn)
    ensure_air_daily_schema(conn)
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE industry_index')
    conn.commit()
    cur.close()

    print('1. 导入 weather_data ...')
    w = import_weather(conn, scope)
    print(f'   完成 {w:,} 条\n')

    print('2. 导入 air_quality_data ...')
    a = import_air(conn, scope)
    print(f'   完成 {a:,} 条\n')

    cur = conn.cursor()
    cur.execute('SELECT COUNT(DISTINCT city) FROM weather_data')
    cities = cur.fetchone()[0]
    cur.execute('SELECT MIN(date), MAX(date) FROM weather_data')
    dr = cur.fetchone()
    cur.execute('SELECT COUNT(*) FROM weather_data WHERE wind_direction != ""')
    wd = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM weather_data WHERE precipitation > 0')
    rainy = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM weather_data WHERE pressure_hpa IS NOT NULL')
    pr = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM air_quality_data WHERE no2 IS NOT NULL')
    no2n = cur.fetchone()[0]
    cur.close()
    conn.close()

    print('=== 导入完成 ===')
    print(f'  weather_data:     {w:,} 条（风向 {wd:,}，降水 {rainy:,}，气压 {pr:,}）')
    print(f'  air_quality_data: {a:,} 条（NO2 {no2n:,}）')
    print(f'  覆盖城市:         {cities} 个')
    print(f'  日期范围:         {dr[0]} ~ {dr[1]}')
    print('\n建议继续:')
    print('  python backend/scripts/seed_derived_data.py')


if __name__ == '__main__':
    main()
