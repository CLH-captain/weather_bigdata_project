"""根据 weather_data 重建 ads_weather_train_features 特征表（14/21 日混合窗口）"""
import os
import sys

import pandas as pd
import pymysql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import HISTORY_LONG, HISTORY_MID, HISTORY_SHORT, pymysql_config


def get_season(month):
    if month in (3, 4, 5):
        return 1
    if month in (6, 7, 8):
        return 2
    if month in (9, 10, 11):
        return 3
    return 4


def _blend_mean(short, mid, long):
    return float(short * 0.5 + mid * 0.3 + long * 0.2)


def generate_features(conn, city):
    cursor = conn.cursor()
    cursor.execute("""
        SELECT date, max_temp, min_temp, humidity, precipitation
        FROM weather_data
        WHERE city = %s AND max_temp IS NOT NULL AND min_temp IS NOT NULL
        ORDER BY date
    """, (city,))
    data = cursor.fetchall()
    if len(data) < HISTORY_LONG + 1:
        cursor.close()
        return []

    df = pd.DataFrame(data, columns=['date', 'max_temp', 'min_temp', 'humidity', 'precipitation'])
    cursor.execute("""
        SELECT date, aqi FROM air_quality_data
        WHERE city = %s AND aqi IS NOT NULL ORDER BY date
    """, (city,))
    aqi_df = pd.DataFrame(cursor.fetchall(), columns=['date', 'aqi'])
    df = df.merge(aqi_df, on='date', how='left')

    features = []
    for i in range(HISTORY_LONG, len(df)):
        row = df.iloc[i]
        h7 = df.iloc[i - HISTORY_SHORT:i]
        h14 = df.iloc[i - HISTORY_MID:i]
        h21 = df.iloc[i - HISTORY_LONG:i]
        features.append({
            'city': city,
            'feature_date': row['date'],
            'month_num': row['date'].month,
            'season_num': get_season(row['date'].month),
            'weekday_num': row['date'].weekday() + 1,
            'max_temp_lag1': float(df.iloc[i - 1]['max_temp']),
            'max_temp_lag2': float(df.iloc[i - 2]['max_temp']),
            'max_temp_lag3': float(df.iloc[i - 3]['max_temp']),
            'min_temp_lag1': float(df.iloc[i - 1]['min_temp']),
            'min_temp_lag2': float(df.iloc[i - 2]['min_temp']),
            'min_temp_lag3': float(df.iloc[i - 3]['min_temp']),
            'avg_max_temp_7d': _blend_mean(h7['max_temp'].mean(), h14['max_temp'].mean(), h21['max_temp'].mean()),
            'avg_min_temp_7d': _blend_mean(h7['min_temp'].mean(), h14['min_temp'].mean(), h21['min_temp'].mean()),
            'avg_humidity_7d': _blend_mean(
                h7['humidity'].mean() if h7['humidity'].notna().any() else 0.0,
                h14['humidity'].mean() if h14['humidity'].notna().any() else 0.0,
                h21['humidity'].mean() if h21['humidity'].notna().any() else 0.0,
            ),
            'sum_precipitation_7d': float(
                h7['precipitation'].sum() * 0.55 + h14['precipitation'].sum() * 0.45
            ) if h14['precipitation'].notna().any() else 0.0,
            'avg_aqi_7d': _blend_mean(
                h7['aqi'].dropna().mean() if h7['aqi'].notna().any() else 50.0,
                h14['aqi'].dropna().mean() if h14['aqi'].notna().any() else 50.0,
                h21['aqi'].dropna().mean() if h21['aqi'].notna().any() else 50.0,
            ),
            'target_max_temp': float(row['max_temp']),
            'target_min_temp': float(row['min_temp']),
        })

    cursor.close()
    return features


def main():
    conn = pymysql.connect(**pymysql_config())
    cursor = conn.cursor()
    cursor.execute('SELECT DISTINCT city FROM weather_data ORDER BY city')
    cities = [row[0] for row in cursor.fetchall()]
    print(f'城市数量: {len(cities)} (窗口 {HISTORY_SHORT}/{HISTORY_MID}/{HISTORY_LONG} 日)')

    cursor.execute('TRUNCATE TABLE ads_weather_train_features')
    conn.commit()

    total = 0
    insert_sql = """
        INSERT INTO ads_weather_train_features (
            city, feature_date, month_num, season_num, weekday_num,
            max_temp_lag1, max_temp_lag2, max_temp_lag3,
            min_temp_lag1, min_temp_lag2, min_temp_lag3,
            avg_max_temp_7d, avg_min_temp_7d, avg_humidity_7d,
            sum_precipitation_7d, avg_aqi_7d,
            target_max_temp, target_min_temp
        ) VALUES (
            %(city)s, %(feature_date)s, %(month_num)s, %(season_num)s, %(weekday_num)s,
            %(max_temp_lag1)s, %(max_temp_lag2)s, %(max_temp_lag3)s,
            %(min_temp_lag1)s, %(min_temp_lag2)s, %(min_temp_lag3)s,
            %(avg_max_temp_7d)s, %(avg_min_temp_7d)s, %(avg_humidity_7d)s,
            %(sum_precipitation_7d)s, %(avg_aqi_7d)s,
            %(target_max_temp)s, %(target_min_temp)s
        )
    """
    for city in cities:
        features = generate_features(conn, city)
        if features:
            cursor.executemany(insert_sql, features)
            conn.commit()
            total += len(features)
            print(f'  {city}: {len(features)} 条')

    cursor.close()
    conn.close()
    print(f'\n完成，共 {total} 条特征')


if __name__ == '__main__':
    main()
