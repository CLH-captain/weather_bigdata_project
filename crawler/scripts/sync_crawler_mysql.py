# -*- coding: utf-8 -*-
"""将爬虫合并 CSV 同步到 MySQL（weather_data / air_quality_data）。"""
import argparse
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import mysql.connector
import pandas as pd
from mysql.connector import Error

from config import DB_CONFIG, MERGED_AIR_QUALITY_CSV, MERGED_WEATHER_CSV, OUTPUT_ENCODING
from utils.field_mapper import AIR_COLUMNS, WEATHER_COLUMNS, normalize_air_df, normalize_weather_df


def connect_db():
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except Error as e:
        print(f'数据库连接失败: {e}')
        return None


def sync_weather(conn, csv_path):
    if not os.path.exists(csv_path):
        print(f'跳过天气：文件不存在 {csv_path}')
        return 0
    df = pd.read_csv(csv_path, encoding=OUTPUT_ENCODING)
    df = normalize_weather_df(df)
    sql = """
    INSERT INTO weather_data
    (city, date, day_weather, night_weather, max_temp, min_temp, avg_temp, humidity,
     precipitation, is_rainy, wind_direction, wind_speed_ms, wind_level, pressure_hpa,
     obs_hours, station_count)
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    ON DUPLICATE KEY UPDATE
        day_weather=VALUES(day_weather), night_weather=VALUES(night_weather),
        max_temp=VALUES(max_temp), min_temp=VALUES(min_temp), avg_temp=VALUES(avg_temp),
        humidity=VALUES(humidity), precipitation=VALUES(precipitation), is_rainy=VALUES(is_rainy),
        wind_direction=VALUES(wind_direction), wind_speed_ms=VALUES(wind_speed_ms),
        wind_level=VALUES(wind_level), pressure_hpa=VALUES(pressure_hpa),
        obs_hours=VALUES(obs_hours), station_count=VALUES(station_count)
    """
    cur = conn.cursor()
    ok = 0
    for _, r in df.iterrows():
        cur.execute(sql, tuple(r[c] for c in WEATHER_COLUMNS))
        ok += 1
    conn.commit()
    cur.close()
    print(f'天气同步完成: {ok} 条')
    return ok


def sync_air(conn, csv_path):
    if not os.path.exists(csv_path):
        print(f'跳过空气：文件不存在 {csv_path}')
        return 0
    df = pd.read_csv(csv_path, encoding=OUTPUT_ENCODING)
    df = normalize_air_df(df)
    sql = """
    INSERT INTO air_quality_data
    (city, date, aqi, air_quality, pm25, pm10, no2, so2, co, o3, valid_hours)
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    ON DUPLICATE KEY UPDATE
        aqi=VALUES(aqi), air_quality=VALUES(air_quality),
        pm25=VALUES(pm25), pm10=VALUES(pm10), no2=VALUES(no2), so2=VALUES(so2),
        co=VALUES(co), o3=VALUES(o3), valid_hours=VALUES(valid_hours)
    """
    cur = conn.cursor()
    ok = 0
    for _, r in df.iterrows():
        cur.execute(sql, tuple(r[c] for c in AIR_COLUMNS))
        ok += 1
    conn.commit()
    cur.close()
    print(f'空气同步完成: {ok} 条')
    return ok


def main():
    parser = argparse.ArgumentParser(description='爬虫合并 CSV → MySQL')
    parser.add_argument('--weather', action='store_true', help='同步天气')
    parser.add_argument('--air', action='store_true', help='同步空气质量')
    parser.add_argument('--all', action='store_true', help='同步全部')
    args = parser.parse_args()
    if not (args.weather or args.air or args.all):
        args.all = True

    conn = connect_db()
    if not conn:
        sys.exit(1)
    if args.all or args.weather:
        sync_weather(conn, MERGED_WEATHER_CSV)
    if args.all or args.air:
        sync_air(conn, MERGED_AIR_QUALITY_CSV)
    conn.close()


if __name__ == '__main__':
    main()
