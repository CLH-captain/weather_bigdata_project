"""单独训练/更新 GCN/GraphSAGE 并写回对比报告。"""
import argparse
import json
import os
import sys
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from ml.config import DATASET_DIR, MODEL_DIR
from ml.features.precip_probability import PrecipProbCalibrator, enrich_prediction_df
from ml.models.evaluate import eval_air_forecast, eval_disaster_pair, eval_weather_forecast
from ml.models.gcn_forecaster import save_models, train_air_graphsage, train_weather_graphsage
from ml.models.train_all import _load_datasets, _split


def main():
    parser = argparse.ArgumentParser(description='训练 GraphSAGE 并更新 all_models_comparison.json')
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--hidden', type=int, default=128)
    parser.add_argument('--batch-size', type=int, default=32)
    args = parser.parse_args()

    wdf, adf = _load_datasets()
    w_train, w_test = _split(wdf)
    a_train, a_test = _split(adf)

    print('[GCN/GraphSAGE] 训练气象域 (37 城)...', flush=True)
    w_model, w_pred, w_scaler = train_weather_graphsage(
        w_train, w_test, hidden=args.hidden, epochs=args.epochs, batch_size=args.batch_size,
    )
    cal_path = os.path.join(DATASET_DIR, 'precip_prob_calibrator.pkl')
    calibrator = PrecipProbCalibrator.load(cal_path) if os.path.exists(cal_path) else PrecipProbCalibrator()
    w_pred = enrich_prediction_df(w_pred, calibrator)

    print('[GCN/GraphSAGE] 训练空气域 (42 城)...', flush=True)
    a_model, a_pred, a_scaler = train_air_graphsage(
        a_train, a_test, hidden=args.hidden, epochs=args.epochs, batch_size=args.batch_size,
    )

    save_models(w_model, a_model, MODEL_DIR, w_scaler, a_scaler)

    w_metrics = eval_weather_forecast(w_test, w_pred, 1)
    a_metrics = eval_air_forecast(a_test, a_pred, 1)
    disaster = eval_disaster_pair(w_test, w_pred, a_test, a_pred, 1)

    gcn_result = {
        'model': 'GCN',
        'architecture': 'GraphSAGE 2-layer, daily graph snapshot, multi-task (reg+cls)',
        'weather': w_metrics,
        'air': a_metrics,
        'disaster': disaster,
        'epochs': args.epochs,
        'hidden': args.hidden,
    }

    report_path = os.path.join(MODEL_DIR, 'all_models_comparison.json')
    if os.path.exists(report_path):
        with open(report_path, encoding='utf-8') as f:
            report = json.load(f)
        models = [m for m in report.get('models', []) if m.get('model') != 'GCN']
        inserted = False
        new_models = []
        for m in models:
            new_models.append(m)
            if m.get('model') in ('LSTM', 'LSTM(fallback-Ridge)'):
                new_models.append(gcn_result)
                inserted = True
        if not inserted:
            new_models.append(gcn_result)
        report['models'] = new_models
    else:
        report = {'models': [gcn_result], 'full_train': True}

    report['gcn_updated_at'] = datetime.now().isoformat(timespec='seconds')
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print('\n=== GCN/GraphSAGE 结果 ===')
    print(f'  max_temp MAE={w_metrics["max_temp"]["mae"]}')
    print(f'  wind_direction acc={w_metrics.get("wind_direction_code", {}).get("accuracy", "-")}')
    print(f'  precip_prob MAE={w_metrics.get("precip_prob", {}).get("mae", "-")}')
    print(f'  disaster F1={disaster["disaster_f1"]}')
    print(f'  报告已更新 → {report_path}')


if __name__ == '__main__':
    main()
