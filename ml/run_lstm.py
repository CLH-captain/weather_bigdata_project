"""单独训练/更新 LSTM(GRU) 并写回对比报告。"""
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
from ml.models.lstm_forecaster import save_models, train_air_gru, train_weather_gru
from ml.models.train_all import _load_datasets, _split


def main():
    parser = argparse.ArgumentParser(description='训练 GRU/LSTM 并更新 all_models_comparison.json')
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--hidden', type=int, default=128)
    parser.add_argument('--batch-size', type=int, default=512)
    args = parser.parse_args()

    wdf, adf = _load_datasets()
    w_train, w_test = _split(wdf)
    a_train, a_test = _split(adf)

    print('[LSTM/GRU] 训练气象域 (37 城)...', flush=True)
    w_model, w_pred = train_weather_gru(
        w_train, w_test, hidden=args.hidden, epochs=args.epochs, batch_size=args.batch_size,
    )
    cal_path = os.path.join(DATASET_DIR, 'precip_prob_calibrator.pkl')
    calibrator = PrecipProbCalibrator.load(cal_path) if os.path.exists(cal_path) else PrecipProbCalibrator()
    w_pred = enrich_prediction_df(w_pred, calibrator)

    print('[LSTM/GRU] 训练空气域 (42 城)...', flush=True)
    a_model, a_pred = train_air_gru(
        a_train, a_test, hidden=args.hidden, epochs=args.epochs, batch_size=args.batch_size,
    )

    save_models(w_model, a_model, MODEL_DIR)

    w_metrics = eval_weather_forecast(w_test, w_pred, 1)
    a_metrics = eval_air_forecast(a_test, a_pred, 1)
    disaster = eval_disaster_pair(w_test, w_pred, a_test, a_pred, 1)

    lstm_result = {
        'model': 'LSTM',
        'architecture': 'GRU 2-layer, seq_len=3, multi-task (reg+cls)',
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
        models = [m for m in report.get('models', []) if m.get('model') not in ('LSTM', 'LSTM(fallback-Ridge)')]
        # 插在 XGBoost 之后
        inserted = False
        new_models = []
        for m in models:
            new_models.append(m)
            if m.get('model') == 'XGBoost':
                new_models.append(lstm_result)
                inserted = True
        if not inserted:
            new_models.append(lstm_result)
        report['models'] = new_models
    else:
        report = {'models': [lstm_result], 'full_train': True}

    report['lstm_updated_at'] = datetime.now().isoformat(timespec='seconds')
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print('\n=== LSTM/GRU 结果 ===')
    print(f'  max_temp MAE={w_metrics["max_temp"]["mae"]}')
    print(f'  wind_direction acc={w_metrics.get("wind_direction_code", {}).get("accuracy", "-")}')
    print(f'  precip_prob MAE={w_metrics.get("precip_prob", {}).get("mae", "-")}')
    print(f'  disaster F1={disaster["disaster_f1"]}')
    print(f'  报告已更新 → {report_path}')


if __name__ == '__main__':
    main()
