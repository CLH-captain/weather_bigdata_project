"""单独训练/更新 Fed_STGNN 并写回对比报告（支持气象/空气分步跑）。"""
import argparse
import json
import os
import sys
from datetime import datetime

import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from ml.config import DATASET_DIR, MODEL_DIR
from ml.features.precip_probability import PrecipProbCalibrator, enrich_prediction_df
from ml.models.evaluate import eval_air_forecast, eval_disaster_pair, eval_weather_forecast
from ml.models.fed_stgnn_forecaster import save_models, train_air_fed_stgnn, train_weather_fed_stgnn
from ml.models.train_all import _load_datasets, _split

PROGRESS_PATH = os.path.join(MODEL_DIR, 'fed_stgnn_progress.json')
W_PRED_PATH = os.path.join(MODEL_DIR, 'fed_stgnn_weather_pred.csv')
A_PRED_PATH = os.path.join(MODEL_DIR, 'fed_stgnn_air_pred.csv')


def _load_progress():
    if os.path.exists(PROGRESS_PATH):
        with open(PROGRESS_PATH, encoding='utf-8') as f:
            return json.load(f)
    return {}


def _save_progress(data):
    os.makedirs(MODEL_DIR, exist_ok=True)
    with open(PROGRESS_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _hyperparams(args):
    return {
        'fed_rounds': args.rounds,
        'local_epochs': args.local_epochs,
        'finetune_epochs': args.finetune_epochs,
        'hidden': args.hidden,
        'batch_size': args.batch_size,
    }


def _merge_fed_result(progress, args):
    result = {
        'model': 'Fed_STGNN',
        'architecture': 'GRU+GraphSAGE ST-GNN, FedAvg(5 clients) + centralized finetune',
        **_hyperparams(args),
        'framework': 'flwr FedAvg + centralized finetune',
    }
    if 'weather' in progress:
        result['weather'] = progress['weather']
        result['weather_fed_clients'] = progress.get('weather_fed_clients')
        result['weather_trained_at'] = progress.get('weather_trained_at')
    if 'air' in progress:
        result['air'] = progress['air']
        result['air_fed_anchors'] = progress.get('air_fed_anchors')
        result['air_trained_at'] = progress.get('air_trained_at')
    if progress.get('disaster'):
        result['disaster'] = progress['disaster']
    return result


def _update_comparison_report(fed_result):
    report_path = os.path.join(MODEL_DIR, 'all_models_comparison.json')
    if os.path.exists(report_path):
        with open(report_path, encoding='utf-8') as f:
            report = json.load(f)
        models = [m for m in report.get('models', []) if m.get('model') != 'Fed_STGNN']
        new_models, inserted = [], False
        for m in models:
            new_models.append(m)
            if m.get('model') == 'GCN':
                new_models.append(fed_result)
                inserted = True
        if not inserted:
            new_models.append(fed_result)
        report['models'] = new_models
    else:
        report = {'models': [fed_result], 'full_train': True}

    report['fed_stgnn_updated_at'] = datetime.now().isoformat(timespec='seconds')
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report_path


def _maybe_disaster(progress, w_test, a_test, w_pred=None, a_pred=None):
    if w_pred is None and os.path.exists(W_PRED_PATH):
        w_pred = pd.read_csv(W_PRED_PATH, parse_dates=['date'])
    if a_pred is None and os.path.exists(A_PRED_PATH):
        a_pred = pd.read_csv(A_PRED_PATH, parse_dates=['date'])
    if w_pred is not None and a_pred is not None:
        progress['disaster'] = eval_disaster_pair(w_test, w_pred, a_test, a_pred, 1)
    return progress


def main():
    parser = argparse.ArgumentParser(description='训练 Fed-STGNN（可 --weather-only / --air-only 分步）')
    parser.add_argument('--rounds', type=int, default=10)
    parser.add_argument('--local-epochs', type=int, default=4)
    parser.add_argument('--finetune-epochs', type=int, default=8)
    parser.add_argument('--hidden', type=int, default=128)
    parser.add_argument('--batch-size', type=int, default=32)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--weather-only', action='store_true', help='仅训练气象域')
    mode.add_argument('--air-only', action='store_true', help='仅训练空气域')
    args = parser.parse_args()

    wdf, adf = _load_datasets()
    w_train, w_test = _split(wdf)
    a_train, a_test = _split(adf)
    progress = _load_progress()
    progress.update(_hyperparams(args))

    cal_path = os.path.join(DATASET_DIR, 'precip_prob_calibrator.pkl')
    calibrator = PrecipProbCalibrator.load(cal_path) if os.path.exists(cal_path) else PrecipProbCalibrator()

    w_pred, a_pred = None, None

    if not args.air_only:
        print('[Fed_STGNN] 训练气象域 (37 城, 5 联邦客户端)...', flush=True)
        w_model, w_pred, w_scalers, w_meta = train_weather_fed_stgnn(
            w_train, w_test,
            hidden=args.hidden, num_rounds=args.rounds,
            local_epochs=args.local_epochs, finetune_epochs=args.finetune_epochs,
            batch_size=args.batch_size,
        )
        w_pred = enrich_prediction_df(w_pred, calibrator)
        save_models(weather_model=w_model, weather_scalers=w_scalers, out_dir=MODEL_DIR)
        w_pred.to_csv(W_PRED_PATH, index=False)
        progress['weather'] = eval_weather_forecast(w_test, w_pred, 1)
        progress['weather_fed_clients'] = w_meta.get('fed_clients')
        progress['weather_trained_at'] = datetime.now().isoformat(timespec='seconds')
        _save_progress(progress)
        print('\n=== 气象域完成 ===')
        wm = progress['weather']
        print(f'  max_temp MAE={wm["max_temp"]["mae"]}')
        print(f'  wind_direction acc={wm.get("wind_direction_code", {}).get("accuracy", "-")}')
        print(f'  precip_prob MAE={wm.get("precip_prob", {}).get("mae", "-")}')
        print(f'  模型 → fed_stgnn_weather.pt')
        print(f'  进度 → {PROGRESS_PATH}')

    if not args.weather_only:
        print('[Fed_STGNN] 训练空气域 (42 城, 5 稀疏城锚点)...', flush=True)
        a_model, a_pred, a_scalers, a_meta = train_air_fed_stgnn(
            a_train, a_test,
            hidden=args.hidden, num_rounds=args.rounds,
            local_epochs=args.local_epochs, finetune_epochs=args.finetune_epochs,
            batch_size=args.batch_size,
        )
        save_models(air_model=a_model, air_scalers=a_scalers, out_dir=MODEL_DIR)
        a_pred.to_csv(A_PRED_PATH, index=False)
        progress['air'] = eval_air_forecast(a_test, a_pred, 1)
        progress['air_fed_anchors'] = a_meta.get('anchors')
        progress['air_trained_at'] = datetime.now().isoformat(timespec='seconds')

    progress = _maybe_disaster(progress, w_test, a_test, w_pred, a_pred)
    _save_progress(progress)

    fed_result = _merge_fed_result(progress, args)
    report_path = _update_comparison_report(fed_result)

    if progress.get('disaster'):
        print(f'\n  disaster F1={progress["disaster"]["disaster_f1"]}')
    print(f'  报告已更新 → {report_path}')

    if args.weather_only:
        print('\n--- GPU 冷却后执行 ---')
        print('  python ml/run_fed_stgnn.py --air-only --rounds 10 --local-epochs 4 --finetune-epochs 8')


if __name__ == '__main__':
    main()
