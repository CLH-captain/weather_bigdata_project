"""统一评估：预测精度 + 灾害后处理指标。"""
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score, f1_score, mean_absolute_error, mean_squared_error,
    precision_score, recall_score, roc_auc_score, r2_score,
)

from ml.config import AIR_REG_TARGETS, WEATHER_CLS_TARGETS, WEATHER_DERIVED_TARGETS, WEATHER_REG_TARGETS
from ml.labels.disaster_from_prediction import is_disaster_from_preds


def _safe_auc(y_true, y_score):
    if len(np.unique(y_true)) < 2:
        return 0.0
    return float(roc_auc_score(y_true, y_score))


def eval_regression(y_true, y_pred):
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = np.isfinite(y_true) & np.isfinite(y_pred)
    if mask.sum() == 0:
        return {'mae': 0, 'rmse': 0, 'r2': 0}
    yt, yp = y_true[mask], y_pred[mask]
    return {
        'mae': round(float(mean_absolute_error(yt, yp)), 4),
        'rmse': round(float(np.sqrt(mean_squared_error(yt, yp))), 4),
        'r2': round(float(r2_score(yt, yp)), 4),
    }


def eval_classification(y_true, y_pred):
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    return {'accuracy': round(float(accuracy_score(y_true, y_pred)), 4)}


def eval_weather_forecast(y_true_df, y_pred_df, horizon=1):
    metrics = {}
    for t in WEATHER_REG_TARGETS:
        tcol = f'target_{t}_h{horizon}'
        pcol = f'pred_{t}'
        if tcol in y_true_df.columns and pcol in y_pred_df.columns:
            metrics[t] = eval_regression(y_true_df[tcol], y_pred_df[pcol])
    for t in WEATHER_CLS_TARGETS:
        tcol = f'target_{t}_h{horizon}'
        pcol = f'pred_{t}'
        if tcol in y_true_df.columns and pcol in y_pred_df.columns:
            metrics[t] = eval_classification(y_true_df[tcol], y_pred_df[pcol])
    tcol = f'target_precip_prob_h{horizon}'
    if tcol in y_true_df.columns and 'pred_precip_prob' in y_pred_df.columns:
        metrics['precip_prob'] = eval_regression(y_true_df[tcol], y_pred_df['pred_precip_prob'])
    return metrics


def eval_air_forecast(y_true_df, y_pred_df, horizon=1):
    metrics = {}
    for t in AIR_REG_TARGETS:
        tcol = f'target_{t}_h{horizon}'
        pcol = f'pred_{t}'
        if tcol in y_true_df.columns and pcol in y_pred_df.columns:
            metrics[t] = eval_regression(y_true_df[tcol], y_pred_df[pcol])
    return metrics


def eval_disaster_pair(w_test, w_pred_df, a_test, a_pred_df, horizon=1):
    """
    对比：真实 h1 观测 vs 预测 h1 → 分别过规则引擎 → 灾害 F1。
    w_test/w_pred_df 按行对齐；空气按 (city, date) 关联。
    """
    a_pred_idx = a_pred_df.set_index(['city', 'date'])
    a_true_idx = a_test.set_index(['city', 'date'])
    y_true, y_pred = [], []

    for i in range(len(w_test)):
        row = w_test.iloc[i]
        pred = w_pred_df.iloc[i]
        city, dt = row['city'], row['date']

        w_actual = {t: row[f'target_{t}_h{horizon}'] for t in WEATHER_REG_TARGETS}
        w_actual['day_weather_code'] = int(row[f'target_day_weather_code_h{horizon}'])
        w_actual['wind_direction_code'] = int(row[f'target_wind_direction_code_h{horizon}'])
        w_p = {t: pred[f'pred_{t}'] for t in WEATHER_REG_TARGETS}
        w_p['day_weather_code'] = int(pred[f'pred_day_weather_code'])
        w_p['wind_direction_code'] = int(pred.get('pred_wind_direction_code', 8))

        a_actual, a_p = None, None
        if (city, dt) in a_true_idx.index:
            ar = a_true_idx.loc[(city, dt)]
            if isinstance(ar, pd.DataFrame):
                ar = ar.iloc[0]
            a_actual = {t: ar[f'target_{t}_h{horizon}'] for t in AIR_REG_TARGETS}
        if (city, dt) in a_pred_idx.index:
            pr = a_pred_idx.loc[(city, dt)]
            if isinstance(pr, pd.DataFrame):
                pr = pr.iloc[0]
            a_p = {t: pr[f'pred_{t}'] for t in AIR_REG_TARGETS}

        y_true.append(is_disaster_from_preds(w_actual, a_actual, city=city, date=dt))
        y_pred.append(is_disaster_from_preds(w_p, a_p, city=city, date=dt))

    y_true = np.array(y_true)
    y_pred = np.array(y_pred)
    return {
        'disaster_f1': round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        'disaster_precision': round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        'disaster_recall': round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        'disaster_auc': round(_safe_auc(y_true, y_pred.astype(float)), 4),
        'disaster_accuracy': round(float(accuracy_score(y_true, y_pred)), 4),
        'n_samples': len(y_true),
        'true_disaster_rate': round(float(y_true.mean()), 4),
        'pred_disaster_rate': round(float(y_pred.mean()), 4),
    }
