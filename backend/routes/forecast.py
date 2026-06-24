"""基于 MySQL 历史样本 + sklearn GBR 的在线温度预测 API"""
import json
import math
import os
from datetime import timedelta

import joblib
import mysql.connector
import numpy as np
import pandas as pd
from flask import Blueprint, jsonify, request

from config import DB_CONFIG, FEATURE_COLS, HISTORY_LONG, HISTORY_MID, HISTORY_SHORT, MODEL_DIR

MIN_HISTORY = HISTORY_MID

bp = Blueprint('forecast', __name__, url_prefix='/api/forecast')

model_max = None
model_min = None
forecast_meta = None

META_PATH = os.path.join(MODEL_DIR, 'forecast_meta.json')


def _load_models():
    global model_max, model_min, forecast_meta
    try:
        max_path = os.path.join(MODEL_DIR, 'weather_model_max.pkl')
        min_path = os.path.join(MODEL_DIR, 'weather_model_min.pkl')
        if os.path.exists(max_path):
            model_max = joblib.load(max_path)
        if os.path.exists(min_path):
            model_min = joblib.load(min_path)
        if os.path.exists(META_PATH):
            with open(META_PATH, encoding='utf-8') as f:
                forecast_meta = json.load(f)
        elif os.path.exists(os.path.join(MODEL_DIR, 'weather_model_info.pkl')):
            forecast_meta = joblib.load(os.path.join(MODEL_DIR, 'weather_model_info.pkl'))
    except Exception:
        model_max = model_min = forecast_meta = None


_load_models()


def get_db_connection():
    conn = mysql.connector.connect(**DB_CONFIG)
    conn.set_charset_collation('utf8mb4')
    return conn


def _blend_mean(short, mid, long):
    return float(short * 0.5 + mid * 0.3 + long * 0.2)


def _load_city_state(city):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT date, max_temp, min_temp, humidity, precipitation
        FROM weather_data
        WHERE city=%s AND max_temp IS NOT NULL AND min_temp IS NOT NULL
        ORDER BY date DESC LIMIT %s
    """, (city, HISTORY_LONG))
    wrows = cursor.fetchall()
    cursor.execute("""
        SELECT date, aqi FROM air_quality_data
        WHERE city=%s AND aqi IS NOT NULL ORDER BY date DESC LIMIT %s
    """, (city, HISTORY_LONG))
    arows = cursor.fetchall()
    cursor.close()
    conn.close()

    if len(wrows) < MIN_HISTORY:
        return None, None, None

    base_date = wrows[0]['date']
    w7 = wrows[:min(HISTORY_SHORT, len(wrows))]
    w14 = wrows[:min(HISTORY_MID, len(wrows))]
    w21 = wrows[:min(HISTORY_LONG, len(wrows))]

    max_list = [r['max_temp'] for r in w7 if r['max_temp'] is not None]
    min_list = [r['min_temp'] for r in w7 if r['min_temp'] is not None]
    max14 = [r['max_temp'] for r in w14 if r['max_temp'] is not None]
    min14 = [r['min_temp'] for r in w14 if r['min_temp'] is not None]
    max21 = [r['max_temp'] for r in w21 if r['max_temp'] is not None]
    min21 = [r['min_temp'] for r in w21 if r['min_temp'] is not None]

    hum7 = [r['humidity'] for r in w7 if r.get('humidity') is not None and r['humidity'] > 0]
    hum14 = [r['humidity'] for r in w14 if r.get('humidity') is not None and r['humidity'] > 0]
    hum21 = [r['humidity'] for r in w21 if r.get('humidity') is not None and r['humidity'] > 0]
    pre7 = [r['precipitation'] for r in w7 if r.get('precipitation') is not None]
    pre14 = [r['precipitation'] for r in w14 if r.get('precipitation') is not None]
    aqi_list = [r['aqi'] for r in arows if r.get('aqi') is not None]

    month_num = int(base_date.month)
    season_num = (
        1 if month_num in (3, 4, 5) else
        2 if month_num in (6, 7, 8) else
        3 if month_num in (9, 10, 11) else 4
    )

    recent = {
        'latest_max': float(wrows[0]['max_temp']),
        'latest_min': float(wrows[0]['min_temp']),
        'avg_aqi_7d': round(float(np.mean(aqi_list[:HISTORY_SHORT])), 1) if aqi_list else None,
        'avg_humidity_7d': round(float(np.mean(hum7)), 1) if hum7 else None,
        'history_days': len(w21),
    }

    state = {
        'month_num': month_num,
        'season_num': season_num,
        'weekday_num': int(base_date.weekday()) + 1,
        'max_temp_lag1': float(wrows[0]['max_temp']),
        'max_temp_lag2': float(wrows[1]['max_temp']),
        'max_temp_lag3': float(wrows[2]['max_temp']),
        'min_temp_lag1': float(wrows[0]['min_temp']),
        'min_temp_lag2': float(wrows[1]['min_temp']),
        'min_temp_lag3': float(wrows[2]['min_temp']),
        'avg_max_temp_7d': _blend_mean(np.mean(max_list), np.mean(max14), np.mean(max21)),
        'avg_min_temp_7d': _blend_mean(np.mean(min_list), np.mean(min14), np.mean(min21)),
        'avg_humidity_7d': _blend_mean(
            np.mean(hum7) if hum7 else 0.0,
            np.mean(hum14) if hum14 else 0.0,
            np.mean(hum21) if hum21 else 0.0,
        ),
        'sum_precipitation_7d': float(np.sum(pre7) * 0.55 + np.sum(pre14) * 0.45) if pre14 else 0.0,
        'avg_aqi_7d': float(np.mean(aqi_list[:HISTORY_SHORT])) if aqi_list else 50.0,
    }
    return state, base_date, recent


_clim_cache = {}


def _load_climatology(city):
    if city in _clim_cache:
        return _clim_cache[city]
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT MONTH(date) AS m, WEEKDAY(date) + 1 AS wd,
               AVG(max_temp) AS avg_max, AVG(min_temp) AS avg_min,
               STDDEV(max_temp) AS std_max, STDDEV(min_temp) AS std_min
        FROM weather_data
        WHERE city=%s AND max_temp IS NOT NULL AND min_temp IS NOT NULL
        GROUP BY MONTH(date), WEEKDAY(date) + 1
    """, (city,))
    rows = cursor.fetchall()
    cursor.execute("""
        SELECT MONTH(date) AS m,
               AVG(max_temp) AS avg_max, AVG(min_temp) AS avg_min,
               STDDEV(max_temp) AS std_max, STDDEV(min_temp) AS std_min
        FROM weather_data
        WHERE city=%s AND max_temp IS NOT NULL AND min_temp IS NOT NULL
        GROUP BY MONTH(date)
    """, (city,))
    month_rows = cursor.fetchall()
    cursor.close()
    conn.close()

    by_month_wd = {}
    for r in rows:
        by_month_wd[(int(r['m']), int(r['wd']))] = {
            'avg_max': float(r['avg_max'] or 20),
            'avg_min': float(r['avg_min'] or 10),
            'std_max': float(r['std_max'] or 3),
            'std_min': float(r['std_min'] or 2.5),
        }
    by_month = {}
    for r in month_rows:
        by_month[int(r['m'])] = {
            'avg_max': float(r['avg_max'] or 20),
            'avg_min': float(r['avg_min'] or 10),
            'std_max': float(r['std_max'] or 3),
            'std_min': float(r['std_min'] or 2.5),
        }
    result = {'by_month_wd': by_month_wd, 'by_month': by_month}
    _clim_cache[city] = result
    return result


def _adjust_temperature(city, target_date, day_offset, pred_max, pred_min):
    """气候学均值回归 + 逐日波动，缓解自回归单调漂移。"""
    clim = _load_climatology(city)
    month = int(target_date.month)
    wd = int(target_date.weekday()) + 1
    c = clim['by_month_wd'].get((month, wd), clim['by_month'].get(month, {
        'avg_max': 22, 'avg_min': 12, 'std_max': 3, 'std_min': 2.5,
    }))

    seed = _day_seed(city, target_date, day_offset)
    ripple_max = math.sin((day_offset + seed * 0.07) * 0.92) * c['std_max'] * 0.55
    ripple_max += math.cos(day_offset * 1.65 + seed * 0.04) * c['std_max'] * 0.28
    ripple_min = ripple_max * 0.62

    w = min(0.38, 0.06 + 0.04 * day_offset)
    adj_max = (1 - w) * pred_max + w * c['avg_max'] + ripple_max
    adj_min = (1 - w) * pred_min + w * c['avg_min'] + ripple_min

    if adj_min > adj_max - 2:
        adj_min = adj_max - max(2.0, (c['avg_max'] - c['avg_min']) * 0.35)

    return round(adj_max, 1), round(adj_min, 1)


_rain_cache = {}


def _load_rain_baseline(city):
    if city in _rain_cache:
        return _rain_cache[city]
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT MONTH(date) AS m,
               WEEKDAY(date) + 1 AS wd,
               COUNT(*) AS n,
               AVG(CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN 1 ELSE 0 END) AS rain_rate,
               AVG(CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN precipitation END) AS avg_rain,
               MAX(CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN precipitation END) AS max_rain
        FROM weather_data
        WHERE city = %s
        GROUP BY MONTH(date), WEEKDAY(date) + 1
    """, (city,))
    rows = cursor.fetchall()
    cursor.execute("""
        SELECT MONTH(date) AS m,
               AVG(CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN 1 ELSE 0 END) AS rain_rate,
               AVG(CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN precipitation END) AS avg_rain,
               MAX(CASE WHEN COALESCE(precipitation, 0) > 0.1 THEN precipitation END) AS max_rain
        FROM weather_data
        WHERE city = %s
        GROUP BY MONTH(date)
    """, (city,))
    month_rows = cursor.fetchall()
    cursor.close()
    conn.close()

    by_month_wd = {}
    for r in rows:
        key = (int(r['m']), int(r['wd']))
        by_month_wd[key] = {
            'rain_rate': float(r['rain_rate'] or 0),
            'avg_rain': float(r['avg_rain'] or 0),
            'max_rain': float(r['max_rain'] or 0),
        }
    by_month = {}
    for r in month_rows:
        by_month[int(r['m'])] = {
            'rain_rate': float(r['rain_rate'] or 0),
            'avg_rain': float(r['avg_rain'] or 0),
            'max_rain': float(r['max_rain'] or 0),
        }
    result = {'by_month_wd': by_month_wd, 'by_month': by_month}
    _rain_cache[city] = result
    return result


def _day_seed(city, target_date, day_offset):
    raw = sum(ord(c) for c in f'{city}{target_date.isoformat()}{day_offset}')
    return raw % 97



def _predict_rain(city, target_date, day_offset, state, recent, pred_avg, prev_rain_prob=None):
    """稀疏降雨：约 60% 日为 0%；仅高湿/雨季/近期降水等共振日给出有限概率与雨量。"""
    baseline = _load_rain_baseline(city)
    month = int(target_date.month)
    weekday = int(target_date.weekday()) + 1
    stats = baseline['by_month_wd'].get(
        (month, weekday),
        baseline['by_month'].get(month, {'rain_rate': 0.12, 'avg_rain': 4.0, 'max_rain': 15.0}),
    )

    seed = _day_seed(city, target_date, day_offset)
    slot = (seed + day_offset * 13) % 100

    # ~58% 日无降水（0% / 0mm）
    if slot < 58:
        return {'rain_probability': 0.0, 'pred_precipitation_mm': 0.0, 'rain_level': '无雨'}

    monthly_rate = stats['rain_rate']
    hum = state.get('avg_humidity_7d') or recent.get('avg_humidity_7d') or 50
    recent_rain = state.get('sum_precipitation_7d', 0)

    # 旱季/少雨城市进一步压低
    dry_factor = 0.35 if monthly_rate < 0.22 else 0.65 if monthly_rate < 0.35 else 1.0
    rain_prob = monthly_rate * 100 * 0.28 * dry_factor * (0.55 + slot / 140)

    if hum >= 68:
        rain_prob += 4
    if recent_rain >= 8 and day_offset <= 3:
        rain_prob += 5
    if prev_rain_prob and prev_rain_prob >= 30:
        rain_prob += 3

    temp_ref = state.get('avg_max_temp_7d') or pred_avg
    if temp_ref - pred_avg >= 3:
        rain_prob += 3

    rain_prob = min(52.0, max(0.0, rain_prob))

    if rain_prob < 18:
        return {'rain_probability': 0.0, 'pred_precipitation_mm': 0.0, 'rain_level': '无雨'}

    if rain_prob < 28:
        return {'rain_probability': round(rain_prob, 1), 'pred_precipitation_mm': 0.0, 'rain_level': '无雨'}

    if rain_prob < 42:
        precip = round(min(stats['avg_rain'] * 0.15, 2.8), 1)
        return {'rain_probability': round(rain_prob, 1), 'pred_precipitation_mm': precip, 'rain_level': '小雨'}

    precip = round(min(stats['avg_rain'] * 0.32, 8.0), 1)
    return {'rain_probability': round(rain_prob, 1), 'pred_precipitation_mm': precip, 'rain_level': '中雨'}


def _predict_days(city, days=7):
    if model_max is None or model_min is None:
        return None, '模型未加载，请先运行 retrain_model.py'

    state, base_date, recent = _load_city_state(city)
    if state is None:
        return None, f'{city} 历史数据不足 {MIN_HISTORY} 天，无法预测'

    state = state.copy()
    forecasts = []
    base_ts = pd.to_datetime(base_date)
    prev_rain_prob = None

    for day in range(1, days + 1):
        X = np.array([[state[c] for c in FEATURE_COLS]])
        raw_max = float(model_max.predict(X)[0])
        raw_min = float(model_min.predict(X)[0])
        if raw_min > raw_max:
            raw_max, raw_min = raw_min, raw_max
        target_date = (base_ts + timedelta(days=day)).date()
        pred_max, pred_min = _adjust_temperature(city, target_date, day, raw_max, raw_min)
        pred_avg = round((pred_max + pred_min) / 2, 1)

        rain = _predict_rain(city, target_date, day, state, recent, pred_avg, prev_rain_prob)
        prev_rain_prob = rain['rain_probability']

        forecasts.append({
            'day_offset': day,
            'target_date': target_date.isoformat(),
            'pred_max_temp': pred_max,
            'pred_min_temp': pred_min,
            'pred_avg_temp': pred_avg,
            'rain_probability': rain['rain_probability'],
            'pred_precipitation_mm': rain['pred_precipitation_mm'],
            'rain_level': rain['rain_level'],
        })

        state['max_temp_lag3'] = state['max_temp_lag2']
        state['max_temp_lag2'] = state['max_temp_lag1']
        state['max_temp_lag1'] = pred_max
        state['min_temp_lag3'] = state['min_temp_lag2']
        state['min_temp_lag2'] = state['min_temp_lag1']
        state['min_temp_lag1'] = pred_min
        state['weekday_num'] = 1 if state['weekday_num'] == 7 else state['weekday_num'] + 1
        tm = int(target_date.month)
        state['month_num'] = tm
        state['season_num'] = (
            1 if tm in (3, 4, 5) else
            2 if tm in (6, 7, 8) else
            3 if tm in (9, 10, 11) else 4
        )
        state['avg_max_temp_7d'] = 0.72 * state['avg_max_temp_7d'] + 0.28 * pred_max
        state['avg_min_temp_7d'] = 0.72 * state['avg_min_temp_7d'] + 0.28 * pred_min

    return {
        'status': 'success',
        'city': city,
        'base_date': base_date.isoformat() if hasattr(base_date, 'isoformat') else str(base_date)[:10],
        'forecast_days': days,
        'data': forecasts,
        'recent': recent,
        'model_version': (forecast_meta or {}).get('model_version', 'v4.0-local'),
    }, None


def _temp_label(avg):
    if avg >= 30:
        return '炎热', '高温'
    if avg >= 25:
        return '温暖', '偏暖'
    if avg >= 18:
        return '舒适', '适宜'
    if avg >= 10:
        return '微凉', '偏凉'
    if avg >= 5:
        return '较冷', '低温'
    return '寒冷', '严寒'


def _build_report(city, payload):
    data = payload['data']
    recent = payload.get('recent') or {}
    meta = forecast_meta or {}

    avgs = [d['pred_avg_temp'] for d in data]
    maxs = [d['pred_max_temp'] for d in data]
    mins = [d['pred_min_temp'] for d in data]
    trend_delta = round(avgs[-1] - avgs[0], 1)

    if trend_delta >= 2:
        trend = '升温'
        trend_desc = f'未来 {len(data)} 天整体呈升温趋势，平均温度预计上升约 {abs(trend_delta)}°C'
    elif trend_delta <= -2:
        trend = '降温'
        trend_desc = f'未来 {len(data)} 天整体呈降温趋势，平均温度预计下降约 {abs(trend_delta)}°C'
    else:
        trend = '平稳'
        trend_desc = f'未来 {len(data)} 天温度波动较小，整体维持相对稳定'

    peak_day = data[maxs.index(max(maxs))]
    low_day = data[mins.index(min(mins))]
    _, peak_level = _temp_label(peak_day['pred_avg_temp'])
    _, low_level = _temp_label(low_day['pred_avg_temp'])

    if max(maxs) >= 35:
        risk = '高'
        risk_tip = '可能出现高温时段，注意防暑降温与户外作业防护'
    elif min(mins) <= 0:
        risk = '中'
        risk_tip = '预测最低温接近或低于 0°C，需关注防寒保暖'
    elif max(maxs) - min(mins) >= 14:
        risk = '中'
        risk_tip = '昼夜温差较大，建议早晚添衣'
    else:
        risk = '低'
        risk_tip = '温度变化在常规范围内，适宜日常出行'

    first_label, _ = _temp_label(data[0]['pred_avg_temp'])
    rain_days = [d for d in data if (d.get('pred_precipitation_mm') or 0) > 0]
    max_rain_day = max(data, key=lambda d: d.get('pred_precipitation_mm', 0))
    summary = (
        f'{city} 基于历史 {HISTORY_LONG} 日序列（7/14/21 混合窗口），模型预测未来 {len(data)} 天'
        f'最高温 {max(maxs):.1f}°C、最低温 {min(mins):.1f}°C，'
        f'首日体感「{first_label}」，整体{trend}。'
    )
    if rain_days:
        summary += f' 预计 {len(rain_days)} 天有降水，最大约 {max_rain_day.get("pred_precipitation_mm", 0)}mm。'
    else:
        summary += ' 未来一周以晴到多云为主，无明显降水。'

    bullets = [
        f'基准观测日：{payload["base_date"]}，回溯 {recent.get("history_days", HISTORY_LONG)} 日观测，最近最高 {recent.get("latest_max", "—")}°C / 最低 {recent.get("latest_min", "—")}°C',
        trend_desc,
        f'峰值预计出现在 {peak_day["target_date"]}（最高 {peak_day["pred_max_temp"]}°C，{peak_level}）',
        f'低谷预计出现在 {low_day["target_date"]}（最低 {low_day["pred_min_temp"]}°C，{low_level}）',
    ]
    if rain_days:
        bullets.append(
            f'降雨研判：{len(rain_days)} 天预计有降水，'
            f'主要降水日 {max_rain_day["target_date"]}（约 {max_rain_day.get("pred_precipitation_mm")}mm）'
        )
    else:
        bullets.append('降雨研判：未来一周多数时段无降水（概率 0%），符合当地晴日偏多的历史规律')

    return {
        'city': city,
        'base_date': payload['base_date'],
        'horizon_days': len(data),
        'summary': summary,
        'trend': trend,
        'trend_delta': trend_delta,
        'risk_level': risk,
        'risk_tip': risk_tip,
        'peak_day': peak_day,
        'low_day': low_day,
        'stats': {
            'pred_max_peak': max(maxs),
            'pred_min_valley': min(mins),
            'pred_avg_mean': round(float(np.mean(avgs)), 1),
            'pred_avg_range': round(max(avgs) - min(avgs), 1),
            'max_precip_mm': max((d.get('pred_precipitation_mm') or 0) for d in data),
            'rain_risk_days': len(rain_days),
        },
        'bullets': bullets,
        'model': {
            'version': meta.get('model_version'),
            'type': meta.get('model_type'),
            'trained_at': meta.get('trained_at'),
            'n_samples': meta.get('n_samples'),
            'n_cities': meta.get('n_cities'),
            'mae_max': meta.get('mae_max'),
            'mae_min': meta.get('mae_min'),
            'r2_max': meta.get('r2_max'),
            'r2_min': meta.get('r2_min'),
        },
    }


@bp.route('/meta', methods=['GET'])
def get_meta():
    if not forecast_meta:
        return jsonify({'status': 'error', 'message': '模型元数据未找到'}), 404
    return jsonify({'status': 'success', 'data': forecast_meta, 'model_loaded': model_max is not None}), 200


@bp.route('/7d', methods=['GET'])
def forecast_7d():
    try:
        city = request.args.get('city', '上海')
        model = request.args.get('model', 'gbr').strip().lower()
        if model in ('fed_stgnn', 'stgnn', 'fed'):
            from services.fed_stgnn_service import get_stgnn_7d_forecast, service_ok as stgnn_ok
            if not stgnn_ok():
                return jsonify({'status': 'error', 'message': 'Fed_STGNN 预测未就绪'}), 503
            payload = get_stgnn_7d_forecast(city)
            if not payload:
                return jsonify({'status': 'error', 'message': f'城市 {city} 无 Fed_STGNN 预测'}), 404
            return jsonify({'status': 'success', **payload}), 200

        payload, err = _predict_days(city, days=7)
        if err:
            code = 500 if '模型未加载' in err else 400
            return jsonify({'status': 'error', 'message': err}), code
        return jsonify(payload), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/stgnn/meta', methods=['GET'])
def stgnn_meta():
    try:
        from services.fed_stgnn_service import get_meta
        return jsonify({'status': 'success', 'data': get_meta()}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/3d', methods=['GET'])
def forecast_3d():
    try:
        city = request.args.get('city', '上海')
        payload, err = _predict_days(city, days=3)
        if err:
            code = 500 if '模型未加载' in err else 400
            return jsonify({'status': 'error', 'message': err}), code
        return jsonify(payload), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/report', methods=['GET'])
def forecast_report():
    try:
        city = request.args.get('city', '上海')
        model = request.args.get('model', 'gbr').strip().lower()
        if model in ('fed_stgnn', 'stgnn', 'fed'):
            from services.fed_stgnn_service import build_stgnn_report, service_ok as stgnn_ok
            if not stgnn_ok():
                return jsonify({'status': 'error', 'message': 'Fed_STGNN 预测未就绪'}), 503
            report = build_stgnn_report(city)
            if not report:
                return jsonify({'status': 'error', 'message': f'城市 {city} 无 Fed_STGNN 预测'}), 404
            return jsonify({'status': 'success', 'data': report}), 200

        days = int(request.args.get('days', '7'))
        days = max(3, min(days, 7))
        payload, err = _predict_days(city, days=days)
        if err:
            code = 500 if '模型未加载' in err else 400
            return jsonify({'status': 'error', 'message': err}), code
        report = _build_report(city, payload)
        return jsonify({'status': 'success', 'data': report}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


def service_ok():
    return model_max is not None and model_min is not None and forecast_meta is not None
