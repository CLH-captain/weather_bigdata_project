"""Fed_STGNN 预测结果服务：读取 ml 离线预测 CSV，供预警/预报 API 使用。"""
from __future__ import annotations

import os
from datetime import timedelta

import pandas as pd

from config import PROJECT_ROOT
from utils.warning_rules import (
    LEVEL_META, TYPE_META,
    build_warning_stats, classify_air_row, classify_weather_row,
    filter_warnings, sort_warnings,
)

ML_MODEL_DIR = os.path.join(PROJECT_ROOT, 'ml', 'outputs', 'models')
W_PRED_PATH = os.path.join(ML_MODEL_DIR, 'fed_stgnn_weather_pred.csv')
A_PRED_PATH = os.path.join(ML_MODEL_DIR, 'fed_stgnn_air_pred.csv')

WEATHER_TYPE_LABELS = ['晴', '多云', '阴', '小雨', '中雨', '大雨', '阵雨', '其他']
WIND_DIRECTION_LABELS = ['北', '东北', '东', '东南', '南', '西南', '西', '西北', '其他']

_w_cache: pd.DataFrame | None = None
_a_cache: pd.DataFrame | None = None


def service_ok() -> bool:
    return os.path.exists(W_PRED_PATH) and os.path.exists(A_PRED_PATH)


def _decode_weather(code) -> str:
    idx = int(code) if code is not None and str(code) != 'nan' else len(WEATHER_TYPE_LABELS) - 1
    return WEATHER_TYPE_LABELS[idx] if 0 <= idx < len(WEATHER_TYPE_LABELS) else '其他'


def _decode_wind(code) -> str:
    idx = int(code) if code is not None and str(code) != 'nan' else len(WIND_DIRECTION_LABELS) - 1
    return WIND_DIRECTION_LABELS[idx] if 0 <= idx < len(WIND_DIRECTION_LABELS) else '其他'


def _aqi_label(aqi) -> str:
    aqi = int(round(float(aqi)))
    if aqi >= 300:
        return '严重污染'
    if aqi >= 200:
        return '重度污染'
    if aqi >= 150:
        return '中度污染'
    if aqi >= 100:
        return '轻度污染'
    if aqi >= 50:
        return '良'
    return '优'


def _load_predictions():
    global _w_cache, _a_cache
    if not service_ok():
        raise FileNotFoundError('Fed_STGNN 预测文件缺失，请先运行 ml/run_fed_stgnn.py')
    if _w_cache is None:
        _w_cache = pd.read_csv(W_PRED_PATH, parse_dates=['date'])
    if _a_cache is None:
        _a_cache = pd.read_csv(A_PRED_PATH, parse_dates=['date'])
    return _w_cache, _a_cache


def _weather_row_from_pred(city, base_date, row, prev_max=None):
    wx = _decode_weather(row.get('pred_day_weather_code'))
    target = pd.Timestamp(base_date) + pd.Timedelta(days=1)
    return {
        'city': city,
        'date': target,
        'day_weather': wx,
        'night_weather': wx,
        'max_temp': float(row.get('pred_max_temp', 0)),
        'min_temp': float(row.get('pred_min_temp', 0)),
        'humidity': float(row.get('pred_humidity', 50)),
        'precipitation': float(row.get('pred_precipitation', 0)),
        'wind_direction': _decode_wind(row.get('pred_wind_direction_code')),
        'wind_speed_ms': float(row.get('pred_wind_speed_ms', 0)),
        'wind_level': '',
        'prev_max_temp': prev_max,
    }


def _air_row_from_pred(city, base_date, row):
    target = pd.Timestamp(base_date) + pd.Timedelta(days=1)
    aqi = int(round(float(row.get('pred_aqi', 50))))
    return {
        'city': city,
        'date': target,
        'aqi': aqi,
        'air_quality': _aqi_label(aqi),
        'pm25': float(row.get('pred_pm25', 0)),
        'pm10': float(row.get('pred_pm10', 0)),
        'o3': float(row.get('pred_o3', 0)),
    }


def _tag_forecast_items(items):
    for w in items:
        w['source'] = 'fed_stgnn'
        w['source_tag'] = 'Fed_STGNN·预测'
        w['uid'] = f"fed|{w.get('uid', w.get('city'))}"


def build_forecast_warnings(
    city='',
    warning_type='',
    level='',
    start='',
    end='',
    page=1,
    page_size=15,
    limit=None,
    days=90,
):
    """由 Fed_STGNN 预测 CSV 生成未来预测预警列表。"""
    wdf, adf = _load_predictions()
    max_date = wdf['date'].max()
    min_date = max_date - pd.Timedelta(days=days)
    wdf = wdf[wdf['date'] >= min_date].copy()
    adf = adf[adf['date'] >= min_date].copy()

    if city:
        wdf = wdf[wdf['city'] == city]
        adf = adf[adf['city'] == city]

    adf_map = {(r.city, r.date): r for r in adf.itertuples()}
    w_keys = set()

    prev_max_by_city = {}
    items = []

    for wrow in wdf.sort_values(['city', 'date']).itertuples():
        w_keys.add((wrow.city, wrow.date))
        prev_max = prev_max_by_city.get(wrow.city)
        row_dict = wrow._asdict()
        items.extend(classify_weather_row(_weather_row_from_pred(wrow.city, wrow.date, row_dict, prev_max)))
        prev_max_by_city[wrow.city] = float(wrow.pred_max_temp)
        if (wrow.city, wrow.date) in adf_map:
            arow = adf_map[(wrow.city, wrow.date)]
            items.extend(classify_air_row(_air_row_from_pred(wrow.city, wrow.date, arow._asdict())))

    for arow in adf.itertuples():
        if (arow.city, arow.date) in w_keys:
            continue
        items.extend(classify_air_row(_air_row_from_pred(arow.city, arow.date, arow._asdict())))

    _tag_forecast_items(items)
    items = sort_warnings(items)
    stats_all = build_warning_stats(items)
    items = filter_warnings(items, city, warning_type, level, start, end)

    total = len(items)
    use_pagination = limit is None
    if use_pagination:
        total_pages = max(1, (total + page_size - 1) // page_size)
        page = min(max(page, 1), total_pages) if total else 1
        offset = (page - 1) * page_size
        page_items = items[offset:offset + page_size]
    else:
        page_items = items[:limit]
        page, page_size, total_pages = 1, limit, 1
        offset = 0

    for i, row in enumerate(page_items):
        row['id'] = offset + i
        row['date'] = str(row['date'])[:10]

    return {
        'items': page_items,
        'stats': stats_all,
        'total': total,
        'pagination': {
            'page': page,
            'page_size': page_size,
            'total': total,
            'total_pages': total_pages,
        },
        'pred_date_range': {
            'min': str(min_date.date()),
            'max': str(max_date.date()),
            'horizon': 'h1（预测日 = 特征日 + 1 天）',
        },
    }


def get_stgnn_7d_forecast(city: str):
    """返回某城最近 7 条 Fed_STGNN h1 预测（按目标日排序）。"""
    wdf, _ = _load_predictions()
    sub = wdf[wdf['city'] == city].sort_values('date', ascending=False).head(7)
    if sub.empty:
        return None
    sub = sub.sort_values('date')
    data = []
    for _, row in sub.iterrows():
        target = pd.Timestamp(row['date']) + pd.Timedelta(days=1)
        max_t = float(row['pred_max_temp'])
        min_t = float(row['pred_min_temp'])
        precip = float(row.get('pred_precipitation', 0) or 0)
        prob = float(row.get('pred_precip_prob', 0) or 0)
        data.append({
            'target_date': str(target.date()),
            'base_date': str(pd.Timestamp(row['date']).date()),
            'pred_max_temp': round(max_t, 1),
            'pred_min_temp': round(min_t, 1),
            'pred_avg_temp': round((max_t + min_t) / 2, 1),
            'pred_precipitation_mm': round(precip, 1),
            'rain_probability': round(prob * 100, 1),
            'rain_level': '有雨' if int(row.get('pred_is_rainy', 0)) else '无雨',
            'humidity': round(float(row.get('pred_humidity', 0) or 0), 1),
        })
    base_date = str(sub.iloc[-1]['date'].date())
    return {
        'city': city,
        'base_date': base_date,
        'horizon_days': len(data),
        'model': 'Fed_STGNN',
        'data': data,
    }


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


def _load_comparison_metrics():
    import json
    path = os.path.join(ML_MODEL_DIR, 'all_models_comparison.json')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        report = json.load(f)
    for m in report.get('models', []):
        if m.get('model') != 'Fed_STGNN':
            continue
        w = m.get('weather', {})
        d = m.get('disaster', {})
        return {
            'model_type': 'Fed_STGNN',
            'model_version': m.get('architecture', 'GRU+GraphSAGE+FedAvg'),
            'mae_max': w.get('max_temp', {}).get('mae'),
            'mae_min': w.get('min_temp', {}).get('mae'),
            'r2_max': w.get('max_temp', {}).get('r2'),
            'r2_min': w.get('min_temp', {}).get('r2'),
            'precip_prob_mae': w.get('precip_prob', {}).get('mae'),
            'disaster_f1': d.get('disaster_f1'),
            'disaster_auc': d.get('disaster_auc'),
            'fed_rounds': m.get('fed_rounds'),
            'finetune_epochs': m.get('finetune_epochs'),
        }
    return {}


def build_stgnn_report(city: str):
    """基于 Fed_STGNN 7 日预测生成分析报告。"""
    payload = get_stgnn_7d_forecast(city)
    if not payload or not payload.get('data'):
        return None

    data = payload['data']
    metrics = _load_comparison_metrics()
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
        risk_tip = 'Fed_STGNN 预测可能出现高温时段，注意防暑降温与户外作业防护'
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
    rain_days = [d for d in data if (d.get('pred_precipitation_mm') or 0) > 0 or (d.get('rain_probability') or 0) >= 35]
    max_rain_day = max(data, key=lambda d: d.get('pred_precipitation_mm', 0))

    summary = (
        f'{city} 基于 Fed_STGNN（GRU+GraphSAGE 时空图网络 + 联邦学习）预测未来 {len(data)} 天：'
        f'最高温 {max(maxs):.1f}°C、最低温 {min(mins):.1f}°C，'
        f'首日体感「{first_label}」，整体{trend}。'
    )
    if rain_days:
        summary += f' 预计 {len(rain_days)} 天存在降水风险，最大降水量约 {max_rain_day.get("pred_precipitation_mm", 0)}mm。'
    else:
        summary += ' 未来一周降水概率整体偏低。'

    bullets = [
        f'特征基准日：{payload["base_date"]}；模型架构：{metrics.get("model_version", "Fed_STGNN")}',
        trend_desc,
        f'峰值预计出现在 {peak_day["target_date"]}（最高 {peak_day["pred_max_temp"]}°C，{peak_level}）',
        f'低谷预计出现在 {low_day["target_date"]}（最低 {low_day["pred_min_temp"]}°C，{low_level}）',
    ]
    if rain_days:
        bullets.append(
            f'降雨研判：{len(rain_days)} 天降水风险偏高，'
            f'主要关注日 {max_rain_day["target_date"]}（降水 {max_rain_day.get("pred_precipitation_mm")}mm，'
            f'概率 {max_rain_day.get("rain_probability")}%）'
        )
    else:
        bullets.append('降雨研判：未来一周整体降水概率较低')

    if metrics.get('disaster_f1'):
        bullets.append(
            f'模型灾害后处理 F1={metrics["disaster_f1"]:.4f}，'
            f'AUC={metrics.get("disaster_auc", 0):.4f}（测试集参考）'
        )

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
            'pred_avg_mean': round(float(sum(avgs) / len(avgs)), 1),
            'pred_avg_range': round(max(avgs) - min(avgs), 1),
            'max_precip_mm': max((d.get('pred_precipitation_mm') or 0) for d in data),
            'rain_risk_days': len(rain_days),
        },
        'bullets': bullets,
        'model': {
            'type': 'Fed_STGNN',
            'architecture': metrics.get('model_version', 'GRU+GraphSAGE+FedAvg'),
            'mae_max': metrics.get('mae_max'),
            'mae_min': metrics.get('mae_min'),
            'disaster_f1': metrics.get('disaster_f1'),
        },
    }


def get_meta():
    ok = service_ok()
    meta = {'loaded': ok, 'model': 'Fed_STGNN'}
    if ok:
        wdf, adf = _load_predictions()
        meta.update({
            'weather_pred_rows': len(wdf),
            'air_pred_rows': len(adf),
            'weather_cities': int(wdf['city'].nunique()),
            'air_cities': int(adf['city'].nunique()),
            'date_min': str(wdf['date'].min().date()),
            'date_max': str(wdf['date'].max().date()),
            'weather_pred_path': W_PRED_PATH,
            'air_pred_path': A_PRED_PATH,
        })
        meta.update(_load_comparison_metrics())
    return meta
