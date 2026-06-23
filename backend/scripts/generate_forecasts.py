"""为所有城市生成 7 天预测并写入 ads_weather_forecast_7d"""
import os
import sys
from datetime import timedelta

import joblib
import numpy as np
import pandas as pd
import pymysql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import FEATURE_COLS, MODEL_DIR, pymysql_config


def get_latest_features(conn, city):
    cursor = conn.cursor()
    cursor.execute("""
        SELECT date, max_temp, min_temp, humidity, precipitation
        FROM weather_data
        WHERE city = %s AND max_temp IS NOT NULL AND min_temp IS NOT NULL
        ORDER BY date DESC LIMIT 7
    """, (city,))
    wrows = cursor.fetchall()
    if len(wrows) < 7:
        cursor.close()
        return None

    cursor.execute("""
        SELECT date, aqi FROM air_quality_data
        WHERE city = %s AND aqi IS NOT NULL ORDER BY date DESC LIMIT 7
    """, (city,))
    arows = cursor.fetchall()
    cursor.close()

    base_date = wrows[0][0]
    month_num = int(base_date.month)
    season = 1 if month_num in (3, 4, 5) else 2 if month_num in (6, 7, 8) else 3 if month_num in (9, 10, 11) else 4

    state = {
        'month_num': month_num,
        'season_num': season,
        'weekday_num': int(base_date.weekday()) + 1,
        'max_temp_lag1': float(wrows[0][1]),
        'max_temp_lag2': float(wrows[1][1]),
        'max_temp_lag3': float(wrows[2][1]),
        'min_temp_lag1': float(wrows[0][2]),
        'min_temp_lag2': float(wrows[1][2]),
        'min_temp_lag3': float(wrows[2][2]),
        'avg_max_temp_7d': float(np.mean([r[1] for r in wrows])),
        'avg_min_temp_7d': float(np.mean([r[2] for r in wrows])),
        'avg_humidity_7d': float(np.mean([r[3] for r in wrows if r[3] is not None] or [0])),
        'sum_precipitation_7d': float(np.sum([r[4] for r in wrows if r[4] is not None] or [0])),
        'avg_aqi_7d': float(np.mean([r[1] for r in arows if r[1] is not None] or [50])),
    }
    return state, base_date


def predict_7days(model_max, model_min, state):
    forecasts = []
    for day in range(1, 8):
        X = pd.DataFrame([[state[c] for c in FEATURE_COLS]], columns=FEATURE_COLS)
        pred_max = float(model_max.predict(X)[0])
        pred_min = float(model_min.predict(X)[0])
        forecasts.append({
            'day': day,
            'pred_max': round(pred_max, 1),
            'pred_min': round(pred_min, 1),
            'pred_avg': round((pred_max + pred_min) / 2, 1),
        })
        state['max_temp_lag3'] = state['max_temp_lag2']
        state['max_temp_lag2'] = state['max_temp_lag1']
        state['max_temp_lag1'] = pred_max
        state['min_temp_lag3'] = state['min_temp_lag2']
        state['min_temp_lag2'] = state['min_temp_lag1']
        state['min_temp_lag1'] = pred_min
        state['weekday_num'] = 1 if state['weekday_num'] == 7 else state['weekday_num'] + 1
    return forecasts


def main():
    print('=' * 50)
    print('生成 7 天预测')
    print('=' * 50)

    model_max = joblib.load(os.path.join(MODEL_DIR, 'weather_model_max.pkl'))
    model_min = joblib.load(os.path.join(MODEL_DIR, 'weather_model_min.pkl'))
    model_info = joblib.load(os.path.join(MODEL_DIR, 'weather_model_info.pkl'))
    cities = model_info['cities']
    print(f'\n城市数: {len(cities)}')

    conn = pymysql.connect(**pymysql_config())
    total_saved = 0

    for city in cities:
        result = get_latest_features(conn, city)
        if result is None:
            print(f'  {city}: 数据不足，跳过')
            continue

        state, base_date = result
        forecasts = predict_7days(model_max, model_min, state.copy())
        cursor = conn.cursor()
        cursor.execute(
            'DELETE FROM ads_weather_forecast_7d WHERE city=%s AND base_date=%s',
            (city, base_date),
        )
        insert_sql = """
            INSERT INTO ads_weather_forecast_7d (
                city, base_date, target_date, day_offset,
                pred_max_temp, pred_min_temp, pred_avg_temp,
                risk_level, warning_type, model_name, model_version
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """
        for f in forecasts:
            cursor.execute(insert_sql, (
                city, base_date, base_date + timedelta(days=f['day']), f['day'],
                f['pred_max'], f['pred_min'], f['pred_avg'],
                '低', '正常', 'GradientBoosting', 'v3.0',
            ))
        conn.commit()
        cursor.close()
        total_saved += len(forecasts)
        print(f'  {city}: 已保存 {len(forecasts)} 条')

    conn.close()
    print(f'\n完成，共 {total_saved} 条预测')


if __name__ == '__main__':
    main()
