"""将 data/hive_export 与 data/spark_export 中的 CSV 导入 MySQL ADS 表（可视化数据源）"""
import os
import sys

import pandas as pd
import pymysql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import BIGDATA_HIVE_EXPORT, BIGDATA_SPARK_EXPORT, pymysql_config


def normalize_columns(df):
    df.columns = [c.split('.', 1)[-1] if '.' in str(c) else str(c) for c in df.columns]
    return df


def read_csv(path):
    if not os.path.exists(path):
        print(f'  跳过（文件不存在）: {path}')
        return None
    df = pd.read_csv(path, encoding='utf-8-sig')
    return normalize_columns(df)


def ensure_disaster_column(conn):
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=%s AND TABLE_NAME='ads_disaster_pattern' AND COLUMN_NAME='disaster_type'",
        (pymysql_config()['database'],),
    )
    if cur.fetchone()[0] == 0:
        cur.execute(
            "ALTER TABLE ads_disaster_pattern "
            "ADD COLUMN disaster_type VARCHAR(30) NULL AFTER season"
        )
        conn.commit()
        print('  已添加 ads_disaster_pattern.disaster_type 列')
    cur.close()


def import_monthly_trend(conn, df):
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE ads_city_monthly_trend')
    sql = """
        INSERT INTO ads_city_monthly_trend
        (city, stat_month, avg_max_temp, avg_min_temp, avg_temp, rainy_days, record_days)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
    """
    rows = 0
    ym_col = 'year_month' if 'year_month' in df.columns else 'stat_month'
    for _, r in df.iterrows():
        cur.execute(sql, (
            r['city'], r[ym_col],
            float(r['avg_max_temp']), float(r['avg_min_temp']), float(r['avg_temp']),
            int(r['rainy_days']), int(r['record_days']),
        ))
        rows += 1
    conn.commit()
    cur.close()
    return rows


def import_disaster_pattern(conn, df):
    ensure_disaster_column(conn)
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE ads_disaster_pattern')
    col = 'disaster_type' if 'disaster_type' in df.columns else 'day_weather'
    sql = """
        INSERT INTO ads_disaster_pattern
        (city, season, disaster_type, disaster_days, avg_max_temp, avg_min_temp)
        VALUES (%s,%s,%s,%s,%s,%s)
    """
    rows = 0
    for _, r in df.iterrows():
        cur.execute(sql, (
            r['city'], r['season'], r[col],
            int(r['disaster_days']), float(r['avg_max_temp']), float(r['avg_min_temp']),
        ))
        rows += 1
    conn.commit()
    cur.close()
    return rows


def import_weather_aqi_corr(conn, df):
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE ads_weather_aqi_corr')
    sql = """
        INSERT INTO ads_weather_aqi_corr
        (city, season, weather_group, sample_days, avg_aqi, avg_pm25, avg_max_temp)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
    """
    rows = 0
    for _, r in df.iterrows():
        cur.execute(sql, (
            r['city'], r['season'], r['weather_group'],
            int(r['sample_days']), float(r['avg_aqi']), float(r['avg_pm25']), float(r['avg_max_temp']),
        ))
        rows += 1
    conn.commit()
    cur.close()
    return rows


def import_extreme_events(conn, df):
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE ads_extreme_events')
    df['event_date'] = pd.to_datetime(df['date'], errors='coerce').dt.date
    df = df.dropna(subset=['event_date', 'city'])
    sql = """
        INSERT INTO ads_extreme_events
        (city, event_date, day_weather, max_temp, min_temp,
         rolling_7d_avg_max, rolling_7d_avg_min, p95_max_temp,
         is_extreme_heat, is_extreme_disaster)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """
    batch = []
    for _, r in df.iterrows():
        batch.append((
            r['city'], r['event_date'],
            '' if pd.isna(r.get('day_weather')) else str(r['day_weather']),
            float(r['max_temp']) if pd.notna(r.get('max_temp')) else None,
            float(r['min_temp']) if pd.notna(r.get('min_temp')) else None,
            float(r['rolling_7d_avg_max']) if pd.notna(r.get('rolling_7d_avg_max')) else None,
            float(r['rolling_7d_avg_min']) if pd.notna(r.get('rolling_7d_avg_min')) else None,
            float(r['p95_max_temp']) if pd.notna(r.get('p95_max_temp')) else None,
            int(r['is_extreme_heat']) if pd.notna(r.get('is_extreme_heat')) else 0,
            int(r['is_extreme_disaster']) if pd.notna(r.get('is_extreme_disaster')) else 0,
        ))
    cur.executemany(sql, batch)
    conn.commit()
    cur.close()
    return len(batch)


def import_train_features(conn, df):
    cur = conn.cursor()
    cur.execute('TRUNCATE TABLE ads_weather_train_features')
    conn.commit()
    df['feature_date'] = pd.to_datetime(df['feature_date'], errors='coerce').dt.date
    df = df.dropna(subset=['feature_date', 'city'])
    sql = """
        INSERT INTO ads_weather_train_features (
            city, feature_date, month_num, season_num, weekday_num,
            max_temp_lag1, max_temp_lag2, max_temp_lag3,
            min_temp_lag1, min_temp_lag2, min_temp_lag3,
            avg_max_temp_7d, avg_min_temp_7d, avg_aqi_7d,
            target_max_temp, target_min_temp
        ) VALUES (
            %(city)s, %(feature_date)s, %(month_num)s, %(season_num)s, %(weekday_num)s,
            %(max_temp_lag1)s, %(max_temp_lag2)s, %(max_temp_lag3)s,
            %(min_temp_lag1)s, %(min_temp_lag2)s, %(min_temp_lag3)s,
            %(avg_max_temp_7d)s, %(avg_min_temp_7d)s, %(avg_aqi_7d)s,
            %(target_max_temp)s, %(target_min_temp)s
        )
    """
    batch_size = 5000
    total = 0
    records = []
    for _, r in df.iterrows():
        records.append({
            'city': r['city'],
            'feature_date': r['feature_date'],
            'month_num': int(r['month_num']),
            'season_num': int(r['season_num']),
            'weekday_num': int(r['weekday_num']),
            'max_temp_lag1': float(r['max_temp_lag1']) if pd.notna(r.get('max_temp_lag1')) else None,
            'max_temp_lag2': float(r['max_temp_lag2']) if pd.notna(r.get('max_temp_lag2')) else None,
            'max_temp_lag3': float(r['max_temp_lag3']) if pd.notna(r.get('max_temp_lag3')) else None,
            'min_temp_lag1': float(r['min_temp_lag1']) if pd.notna(r.get('min_temp_lag1')) else None,
            'min_temp_lag2': float(r['min_temp_lag2']) if pd.notna(r.get('min_temp_lag2')) else None,
            'min_temp_lag3': float(r['min_temp_lag3']) if pd.notna(r.get('min_temp_lag3')) else None,
            'avg_max_temp_7d': float(r['avg_max_temp_7d']) if pd.notna(r.get('avg_max_temp_7d')) else None,
            'avg_min_temp_7d': float(r['avg_min_temp_7d']) if pd.notna(r.get('avg_min_temp_7d')) else None,
            'avg_aqi_7d': float(r['avg_aqi_7d']) if pd.notna(r.get('avg_aqi_7d')) else None,
            'target_max_temp': float(r['target_max_temp']) if pd.notna(r.get('target_max_temp')) else None,
            'target_min_temp': float(r['target_min_temp']) if pd.notna(r.get('target_min_temp')) else None,
        })
        if len(records) >= batch_size:
            cur.executemany(sql, records)
            conn.commit()
            total += len(records)
            records = []
    if records:
        cur.executemany(sql, records)
        conn.commit()
        total += len(records)
    cur.close()
    return total


def main():
    conn = pymysql.connect(**pymysql_config())
    print('导入 Hive / Spark 分析结果到 MySQL ADS 表')
    print(f'  Hive 目录: {BIGDATA_HIVE_EXPORT}')
    print(f'  Spark 目录: {BIGDATA_SPARK_EXPORT}')

    jobs = [
        ('ads_city_monthly_trend', 'ads_city_monthly_trend.csv', import_monthly_trend),
        ('ads_disaster_pattern', 'ads_disaster_pattern.csv', import_disaster_pattern),
        ('ads_weather_aqi_corr', 'ads_weather_aqi_corr.csv', import_weather_aqi_corr),
        ('ads_extreme_events', 'ads_extreme_events.csv', import_extreme_events, BIGDATA_SPARK_EXPORT),
        ('ads_weather_train_features', 'train_features.csv', import_train_features, BIGDATA_SPARK_EXPORT),
    ]

    for name, filename, func, *extra in jobs:
        base = extra[0] if extra else BIGDATA_HIVE_EXPORT
        path = os.path.join(base, filename)
        print(f'\n==> {name}')
        df = read_csv(path)
        if df is None:
            continue
        n = func(conn, df)
        print(f'  写入 {n} 条')

    conn.close()
    print('\n导入完成。ADS 数据已写入 MySQL，可在各分析页面中使用。')


if __name__ == '__main__':
    main()
