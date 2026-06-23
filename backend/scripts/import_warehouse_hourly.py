"""从 clean/overlap 清洗结果导入 MySQL 小时表。

先执行:
  python backend/scripts/clean_overlap_data.py

再导入:
  python backend/scripts/import_warehouse_hourly.py
  python backend/scripts/import_warehouse_hourly.py --weather
"""
import argparse
import os
import sys
from pathlib import Path

import pandas as pd
import pymysql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import PROJECT_ROOT, pymysql_config, SQL_DIR
from scripts.warehouse_scope import load_overlap_cities

WAREHOUSE = Path(PROJECT_ROOT) / 'data' / 'warehouse'
CLEAN_DIR = WAREHOUSE / 'clean' / 'overlap'
AIR_DIR = CLEAN_DIR / 'air_hourly'
WEATHER_DIR = CLEAN_DIR / 'weather_hourly'
BATCH = 8000


from scripts.db_schema import ensure_air_hourly_schema, ensure_weather_hourly_schema


def ensure_tables(conn):
    path = os.path.join(SQL_DIR, 'init_hourly_tables.sql')
    cur = conn.cursor()
    buf = []
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('--'):
            continue
        buf.append(line)
        if line.endswith(';'):
            stmt = ' '.join(buf).rstrip(';').strip()
            if stmt:
                cur.execute(stmt)
            buf = []
    conn.commit()
    cur.close()


def _ensure_clean_data():
    if not AIR_DIR.exists() or not list(AIR_DIR.glob('*.csv')):
        print(f'ERROR: 未找到 {AIR_DIR}')
        print('请先运行: python backend/scripts/clean_overlap_data.py')
        sys.exit(1)


def import_air(conn):
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE air_hourly')
    conn.commit()
    sql = """
        INSERT IGNORE INTO air_hourly
        (city, obs_time, aqi, air_quality, pm25, pm10, no2, so2, co, o3)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """
    total = 0
    for fp in sorted(AIR_DIR.glob('*.csv')):
        print(f'  空气小时: {fp.name}')
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', chunksize=80_000):
            batch = []
            for _, r in chunk.iterrows():
                batch.append((
                    str(r['city']).strip(),
                    str(r['obs_time']).replace('T', ' ')[:19],
                    int(r['aqi']) if pd.notna(r.get('aqi')) else None,
                    str(r.get('air_quality') or ''),
                    float(r['pm25']) if pd.notna(r.get('pm25')) else None,
                    float(r['pm10']) if pd.notna(r.get('pm10')) else None,
                    float(r['no2']) if pd.notna(r.get('no2')) else None,
                    float(r['so2']) if pd.notna(r.get('so2')) else None,
                    float(r['co']) if pd.notna(r.get('co')) else None,
                    float(r['o3']) if pd.notna(r.get('o3')) else None,
                ))
                if len(batch) >= BATCH:
                    cur.executemany(sql, batch)
                    total += len(batch)
                    batch = []
            if batch:
                cur.executemany(sql, batch)
                total += len(batch)
            conn.commit()
            print(f'    累计 {total:,}')
    cur.close()
    return total


def import_weather(conn):
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE weather_hourly')
    conn.commit()
    sql = """
        INSERT IGNORE INTO weather_hourly
        (city, obs_time, temp_c, dew_point_c, pressure_hpa, precip_1h_mm, wind_speed_ms, wind_direction_cn)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
    """
    total = 0
    for fp in sorted(WEATHER_DIR.glob('*.csv')):
        print(f'  气象小时: {fp.name}')
        for chunk in pd.read_csv(fp, encoding='utf-8-sig', chunksize=80_000):
            batch = []
            for _, r in chunk.iterrows():
                batch.append((
                    str(r['city']).strip(),
                    str(r['obs_time']).replace('T', ' ')[:19],
                    float(r['temp_c']) if pd.notna(r.get('temp_c')) else None,
                    float(r['dew_point_c']) if pd.notna(r.get('dew_point_c')) else None,
                    float(r['pressure_hpa']) if pd.notna(r.get('pressure_hpa')) else None,
                    float(r['precip_1h_mm']) if pd.notna(r.get('precip_1h_mm')) else None,
                    float(r['wind_speed_ms']) if pd.notna(r.get('wind_speed_ms')) else None,
                    str(r.get('wind_direction_cn') or ''),
                ))
                if len(batch) >= BATCH:
                    cur.executemany(sql, batch)
                    total += len(batch)
                    batch = []
            if batch:
                cur.executemany(sql, batch)
                total += len(batch)
            conn.commit()
            print(f'    累计 {total:,}')
    cur.close()
    return total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--weather', action='store_true', help='同时导入气象小时')
    args = parser.parse_args()
    _ensure_clean_data()

    conn = pymysql.connect(**pymysql_config())
    ensure_tables(conn)
    ensure_weather_hourly_schema(conn)
    ensure_air_hourly_schema(conn)

    print('=== 从 clean/overlap 导入小时数据 ===')
    print(f'  城市: {len(load_overlap_cities())} 城\n')

    print('1. 导入 air_hourly ...')
    air_n = import_air(conn)
    print(f'   完成 {air_n:,} 条\n')

    if args.weather:
        if not WEATHER_DIR.exists():
            print(f'ERROR: 未找到 {WEATHER_DIR}')
            sys.exit(1)
        print('2. 导入 weather_hourly ...')
        w_n = import_weather(conn)
        print(f'   完成 {w_n:,} 条\n')

    conn.close()
    print('完成。')


if __name__ == '__main__':
    main()
