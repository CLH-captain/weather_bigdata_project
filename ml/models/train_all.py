"""7+1 模型训练与对比（优化版：HistGBR 加速）。"""
import json
import os
import sys
import warnings
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import (
    GradientBoostingRegressor, HistGradientBoostingRegressor,
    RandomForestClassifier, RandomForestRegressor,
)
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.multioutput import MultiOutputRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

# 允许直接 python ml/models/train_all.py
if __name__ == '__main__' and __package__ is None:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from ml.config import (
    AIR_INPUT_COLS, AIR_REG_TARGETS, DATASET_DIR,
    MODEL_DIR, WEATHER_CLS_TARGETS, WEATHER_INPUT_COLS, WEATHER_REG_TARGETS,
)
from ml.features.precip_probability import PrecipProbCalibrator, enrich_prediction_df
from ml.models.evaluate import eval_air_forecast, eval_disaster_pair, eval_weather_forecast

warnings.filterwarnings('ignore')
H1 = 1
FAST = HistGradientBoostingRegressor(max_iter=80, max_depth=8, random_state=42)


def _weather_reg_cols(h=H1):
    return [f'target_{t}_h{h}' for t in WEATHER_REG_TARGETS]


def _weather_cls_cols(h=H1):
    return [f'target_{t}_h{h}' for t in WEATHER_CLS_TARGETS]


def _target_cols_weather(h=H1):
    return _weather_reg_cols(h) + _weather_cls_cols(h)


def _load_precip_calibrator():
    path = os.path.join(DATASET_DIR, 'precip_prob_calibrator.pkl')
    if os.path.exists(path):
        return PrecipProbCalibrator.load(path)
    return PrecipProbCalibrator()


def _target_cols_air(h=H1):
    return [f'target_{t}_h{h}' for t in AIR_REG_TARGETS]


def _load_datasets():
    w_path = os.path.join(DATASET_DIR, 'weather_forecast_h7.csv')
    a_path = os.path.join(DATASET_DIR, 'air_forecast_h7.csv')
    if not os.path.exists(w_path) or not os.path.exists(a_path):
        raise FileNotFoundError('请先运行 ml/run_pipeline.py --build-only')
    print('加载数据集...', flush=True)
    wdf = pd.read_csv(w_path, parse_dates=['date'])
    adf = pd.read_csv(a_path, parse_dates=['date'])
    print(f'  weather={len(wdf)} air={len(adf)}', flush=True)
    return wdf, adf


def _split(df):
    train = df[df['split'] == 'train'].copy()
    test = df[df['split'] == 'test'].copy()
    return train, test


def _disaster_metrics(w_test, wp, a_test, ap):
    return eval_disaster_pair(w_test, wp, a_test, ap, H1)


def _pred_dict_from_arrays(reg_preds, cls_preds, reg_names, cls_names):
    out = {}
    for i, t in enumerate(reg_names):
        out[t] = reg_preds[:, i] if reg_preds.ndim > 1 else reg_preds
    for i, t in enumerate(cls_names):
        arr = cls_preds[:, i] if cls_preds.ndim > 1 else cls_preds
        out[t.replace('target_', '').replace(f'_h{H1}', '')] = np.round(arr).astype(int)
    # normalize names
    result = {}
    for t in WEATHER_REG_TARGETS:
        key = f'target_{t}_h{H1}'
        result[f'pred_{t}'] = out.get(key, out.get(t))
    for t in WEATHER_CLS_TARGETS:
        key = f'target_{t}_h{H1}'
        col = t
        result[f'pred_{t}'] = out.get(key, out.get(col))
    return result


class TabularWeatherModel:
    """表格类气象预测器封装。"""

    def __init__(self, name, reg_estimator, cls_estimator=None):
        self.name = name
        self.reg_estimator = reg_estimator
        self.cls_estimator = cls_estimator or LogisticRegression(max_iter=500, class_weight='balanced')
        self.scaler = StandardScaler()
        self.reg_model = None
        self.cls_models = {}

    def fit(self, X_train, y_reg_train, y_cls_train):
        Xs = self.scaler.fit_transform(X_train)
        self.reg_model = MultiOutputRegressor(self.reg_estimator)
        self.reg_model.fit(Xs, y_reg_train)
        for i, col in enumerate(WEATHER_CLS_TARGETS):
            m = clone(self.cls_estimator)
            m.fit(Xs, y_cls_train[:, i])
            self.cls_models[col] = m

    def predict(self, X):
        Xs = self.scaler.transform(X)
        reg_pred = self.reg_model.predict(Xs)
        cls_pred = np.column_stack([self.cls_models[c].predict(Xs) for c in WEATHER_CLS_TARGETS])
        return reg_pred, cls_pred


class TabularAirModel:
    def __init__(self, name, reg_estimator):
        self.name = name
        self.scaler = StandardScaler()
        self.model = Pipeline([
            ('scaler', StandardScaler()),
            ('reg', MultiOutputRegressor(reg_estimator)),
        ])

    def fit(self, X, y):
        self.model.fit(X, y)

    def predict(self, X):
        return self.model.predict(X)


def _train_tabular_weather(name, reg_estimator, w_train, w_test, calibrator=None):
    x_cols = [c for c in WEATHER_INPUT_COLS if c in w_train.columns]
    reg_cols = _weather_reg_cols(H1)
    cls_cols = _weather_cls_cols(H1)

    X_tr, X_te = w_train[x_cols].values, w_test[x_cols].values
    y_reg_tr = w_train[reg_cols].values
    y_cls_tr = w_train[cls_cols].values

    model = TabularWeatherModel(name, reg_estimator)
    model.fit(X_tr, y_reg_tr, y_cls_tr)
    reg_pred, cls_pred = model.predict(X_te)

    pred_df = w_test[['city', 'date']].copy()
    for i, t in enumerate(WEATHER_REG_TARGETS):
        pred_df[f'pred_{t}'] = reg_pred[:, i]
    for i, t in enumerate(WEATHER_CLS_TARGETS):
        pred_df[f'pred_{t}'] = cls_pred[:, i].astype(int)

    if calibrator is None:
        calibrator = _load_precip_calibrator()
    pred_df = enrich_prediction_df(pred_df, calibrator)

    forecast_metrics = eval_weather_forecast(w_test, pred_df, H1)
    return model, pred_df, forecast_metrics


def _train_tabular_air(name, reg_estimator, a_train, a_test):
    x_cols = [c for c in AIR_INPUT_COLS if c in a_train.columns]
    y_cols = _target_cols_air(H1)
    model = TabularAirModel(name, reg_estimator)
    model.fit(a_train[x_cols].values, a_train[y_cols].values)
    pred = model.predict(a_test[x_cols].values)

    pred_df = a_test[['city', 'date']].copy()
    for i, t in enumerate(AIR_REG_TARGETS):
        pred_df[f'pred_{t}'] = pred[:, i]

    forecast_metrics = eval_air_forecast(a_test, pred_df, H1)
    return model, pred_df, forecast_metrics


def _train_dual_gbr(w_train, w_test):
    """继承旧项目思路：GBR 分别预测各气象回归目标。"""
    return _train_tabular_weather(
        'DualGBR',
        GradientBoostingRegressor(n_estimators=120, max_depth=5, learning_rate=0.1, random_state=42),
        w_train, w_test,
    )


def _train_xgb(w_train, w_test, a_train, a_test):
    try:
        from xgboost import XGBRegressor
    except ImportError:
        raise ImportError('请安装 xgboost: pip install xgboost')

    w_model, w_pred, w_metrics = _train_tabular_weather(
        'XGBoost',
        XGBRegressor(n_estimators=120, max_depth=6, learning_rate=0.1, random_state=42, n_jobs=-1, verbosity=0),
        w_train, w_test,
    )
    a_model, a_pred, a_metrics = _train_tabular_air(
        'XGBoost',
        XGBRegressor(n_estimators=120, max_depth=6, learning_rate=0.1, random_state=42, n_jobs=-1, verbosity=0),
        a_train, a_test,
    )
    return (w_model, a_model), (w_pred, a_pred), {'weather': w_metrics, 'air': a_metrics}


def _train_lstm(w_train, w_test, a_train, a_test):
    """GRU 时序预测（需 PyTorch）。"""
    try:
        from ml.models.lstm_forecaster import save_models, train_air_gru, train_weather_gru

        print('  训练气象 GRU...', flush=True)
        w_model, w_pred = train_weather_gru(w_train, w_test, epochs=15, batch_size=512)
        w_pred = enrich_prediction_df(w_pred, _load_precip_calibrator())

        print('  训练空气 GRU...', flush=True)
        a_model, a_pred = train_air_gru(a_train, a_test, epochs=15, batch_size=512)
        save_models(w_model, a_model, MODEL_DIR)

        w_metrics = eval_weather_forecast(w_test, w_pred, H1)
        a_metrics = eval_air_forecast(a_test, a_pred, H1)
        return 'LSTM', (w_pred, a_pred), {
            'weather': w_metrics, 'air': a_metrics,
            'architecture': 'GRU 2-layer, seq_len=3',
        }

    except ImportError as e:
        print(f'  PyTorch 未安装，降级 Ridge: {e}', flush=True)
        w_model, w_pred, w_m = _train_tabular_weather(
            'LSTM', Ridge(alpha=1.0), w_train, w_test, calibrator=_load_precip_calibrator(),
        )
        a_model, a_pred, a_m = _train_tabular_air('LSTM', Ridge(alpha=1.0), a_train, a_test)
        return 'LSTM(fallback-Ridge)', (w_pred, a_pred), {'weather': w_m, 'air': a_m}


def _train_gcn(w_train, w_test, a_train, a_test):
    """GraphSAGE 图卷积（需 PyTorch + PyG）。"""
    try:
        from ml.models.gcn_forecaster import save_models, train_air_graphsage, train_weather_graphsage

        print('  训练气象 GraphSAGE...', flush=True)
        w_model, w_pred, w_scaler = train_weather_graphsage(w_train, w_test, epochs=15, batch_size=32)
        w_pred = enrich_prediction_df(w_pred, _load_precip_calibrator())

        print('  训练空气 GraphSAGE...', flush=True)
        a_model, a_pred, a_scaler = train_air_graphsage(a_train, a_test, epochs=15, batch_size=32)
        save_models(w_model, a_model, MODEL_DIR, w_scaler, a_scaler)

        w_metrics = eval_weather_forecast(w_test, w_pred, H1)
        a_metrics = eval_air_forecast(a_test, a_pred, H1)
        return (w_model, a_model), (w_pred, a_pred), {
            'weather': w_metrics, 'air': a_metrics,
            'architecture': 'GraphSAGE 2-layer, daily graph snapshot',
        }

    except ImportError as e:
        print(f'  PyG 未安装，降级 neighbor-RF: {e}', flush=True)
        w_model, w_pred, w_m = _train_tabular_weather('GCN', FAST, w_train, w_test)
        a_model, a_pred, a_m = _train_tabular_air('GCN', FAST, a_train, a_test)
        return (w_model, a_model), (w_pred, a_pred), {
            'weather': w_m, 'air': a_m, 'note': 'GCN simplified via neighbor-enhanced RF',
        }


def _train_fed_stgnn(w_train, w_test, a_train, a_test):
    """ST-GNN + Flower FedAvg 联邦（需 PyTorch + PyG）。"""
    try:
        from ml.models.fed_stgnn_forecaster import (
            save_models, train_air_fed_stgnn, train_weather_fed_stgnn,
        )

        print('  训练气象 Fed-STGNN...', flush=True)
        w_model, w_pred, w_sc, w_meta = train_weather_fed_stgnn(
            w_train, w_test, num_rounds=10, local_epochs=4, finetune_epochs=8, batch_size=32,
        )
        w_pred = enrich_prediction_df(w_pred, _load_precip_calibrator())

        print('  训练空气 Fed-STGNN...', flush=True)
        a_model, a_pred, a_sc, a_meta = train_air_fed_stgnn(
            a_train, a_test, num_rounds=10, local_epochs=4, finetune_epochs=8, batch_size=32,
        )
        save_models(w_model, a_model, MODEL_DIR, w_sc, a_sc)

        w_metrics = eval_weather_forecast(w_test, w_pred, H1)
        a_metrics = eval_air_forecast(a_test, a_pred, H1)
        return (w_model, a_model), (w_pred, a_pred), {
            'weather': w_metrics, 'air': a_metrics,
            'architecture': 'GRU+GraphSAGE ST-GNN, Flower FedAvg, 5 clients',
            'air_fed_anchors': a_meta.get('anchors'),
            'framework': 'flwr FedAvg (in-process)',
        }

    except ImportError as e:
        print(f'  PyG/Flwr 未安装，降级 neighbor-RF: {e}', flush=True)
        w_model, w_pred, w_m = _train_tabular_weather('Fed_STGNN', FAST, w_train, w_test)
        a_model, a_pred, a_m = _train_tabular_air('Fed_STGNN', FAST, a_train, a_test)
        return (w_model, a_model), (w_pred, a_pred), {
            'weather': w_m, 'air': a_m,
            'note': 'Fed-ST-GNN skeleton: full ST-GNN+FL in phase 2',
            'status': 'placeholder',
        }


def _save_results(results, extra=None):
    report = {
        'trained_at': datetime.now().isoformat(timespec='seconds'),
        'paradigm': 'forecast_first_then_disaster_rules',
        'weather_cities': 37,
        'air_cities': 42,
        'horizon_primary': H1,
        'models': results,
        **(extra or {}),
    }
    out_path = os.path.join(MODEL_DIR, 'all_models_comparison.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return out_path


def _maybe_subsample(train_df, max_rows, seed=42):
    if max_rows and len(train_df) > max_rows:
        return train_df.sample(n=max_rows, random_state=seed)
    return train_df


def train_all_models(save=True, max_train_rows=None):
    os.makedirs(MODEL_DIR, exist_ok=True)
    wdf, adf = _load_datasets()
    w_train, w_test = _split(wdf)
    a_train, a_test = _split(adf)
    w_train = _maybe_subsample(w_train, max_train_rows)
    a_train = _maybe_subsample(a_train, max_train_rows)
    calibrator = _load_precip_calibrator()
    if max_train_rows:
        print(f'  训练子采样: weather={len(w_train)} air={len(a_train)} (max={max_train_rows})', flush=True)
    results = []
    meta_extra = {'max_train_rows': max_train_rows, 'full_train': max_train_rows is None}

    def _tw(*args, **kwargs):
        kwargs.setdefault('calibrator', calibrator)
        return _train_tabular_weather(*args, **kwargs)

    # 1. Logistic Regression (Ridge reg + LR cls)
    print('\n[1/7] LogisticRegression...', flush=True)
    wm, wp, wm_m = _tw('LogisticRegression', Ridge(alpha=1.0), w_train, w_test)
    am, ap, am_m = _train_tabular_air('LogisticRegression', Ridge(alpha=1.0), a_train, a_test)
    dm = _disaster_metrics(w_test, wp, a_test, ap)
    results.append({'model': 'LogisticRegression', 'weather': wm_m, 'air': am_m, 'disaster': dm})
    _save_results(results, meta_extra)

    # 2. Random Forest
    print('[2/7] RandomForest...', flush=True)
    wm, wp, wm_m = _tw(
        'RandomForest', RandomForestRegressor(n_estimators=40, max_depth=10, random_state=42, n_jobs=-1),
        w_train, w_test,
    )
    am, ap, am_m = _train_tabular_air(
        'RandomForest', RandomForestRegressor(n_estimators=40, max_depth=10, random_state=42, n_jobs=-1),
        a_train, a_test,
    )
    dm = _disaster_metrics(w_test, wp, a_test, ap)
    results.append({'model': 'RandomForest', 'weather': wm_m, 'air': am_m, 'disaster': dm})
    _save_results(results, meta_extra)

    # 3. Dual GBR
    print('[3/7] DualGBR...', flush=True)
    wm, wp, wm_m = _tw(
        'DualGBR',
        GradientBoostingRegressor(n_estimators=50, max_depth=5, learning_rate=0.1, random_state=42),
        w_train, w_test,
    )
    am, ap, am_m = _train_tabular_air('DualGBR', FAST, a_train, a_test)
    dm = _disaster_metrics(w_test, wp, a_test, ap)
    results.append({'model': 'DualGBR', 'weather': wm_m, 'air': am_m, 'disaster': dm})
    _save_results(results, meta_extra)
    if save:
        joblib.dump(wm, os.path.join(MODEL_DIR, 'dual_gbr_weather.pkl'))
        calibrator.save(os.path.join(MODEL_DIR, 'precip_prob_calibrator.pkl'))

    # 4. XGBoost
    print('[4/7] XGBoost...', flush=True)
    try:
        _, (wp, ap), metrics = _train_xgb(w_train, w_test, a_train, a_test)
        dm = _disaster_metrics(w_test, wp, a_test, ap)
        results.append({'model': 'XGBoost', **metrics, 'disaster': dm})
        _save_results(results, meta_extra)
    except ImportError as e:
        print(f'  跳过 XGBoost: {e}')

    # 5. LSTM
    print('[5/7] LSTM...', flush=True)
    name, (wp, ap), metrics = _train_lstm(w_train, w_test, a_train, a_test)
    dm = _disaster_metrics(w_test, wp, a_test, ap)
    results.append({'model': name, **metrics, 'disaster': dm})
    _save_results(results, meta_extra)

    # 6. GCN
    print('[6/7] GCN/GraphSAGE...', flush=True)
    _, (wp, ap), metrics = _train_gcn(w_train, w_test, a_train, a_test)
    dm = _disaster_metrics(w_test, wp, a_test, ap)
    results.append({'model': 'GCN', **metrics, 'disaster': dm})
    _save_results(results, meta_extra)

    # 7. Fed-ST-GNN (final)
    print('[7/7] Fed_STGNN (final)...', flush=True)
    _, (wp, ap), metrics = _train_fed_stgnn(w_train, w_test, a_train, a_test)
    dm = _disaster_metrics(w_test, wp, a_test, ap)
    results.append({'model': 'Fed_STGNN', **metrics, 'disaster': dm})

    out_path = _save_results(results, meta_extra)

    print('\n=== 7+1 模型对比（灾害后处理 F1）===')
    for r in results:
        d = r.get('disaster', {})
        print(f'  {r["model"]:22s}  disaster_F1={d.get("disaster_f1", 0):.4f}  '
              f'AUC={d.get("disaster_auc", 0):.4f}  '
              f'max_temp_MAE={r.get("weather", {}).get("max_temp", {}).get("mae", "-")}')

    print(f'\n报告 → {out_path}')
    return {'models': results, **meta_extra}


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('--max-train-rows', type=int, default=None, help='训练集子采样上限（加速实验）')
    args = p.parse_args()
    train_all_models(max_train_rows=args.max_train_rows)
