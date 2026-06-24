"""
智域天图 ML 流水线：EDA → 双域特征 → 7+1 模型

用法（项目根目录）:
  python ml/run_pipeline.py
  python ml/run_pipeline.py --build-only
  python ml/run_pipeline.py --skip-eda --skip-train
"""
import argparse
import os
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)


def main():
    parser = argparse.ArgumentParser(description='智域天图 ML 流水线（气象37 + 空气42 + 7+1模型）')
    parser.add_argument('--skip-eda', action='store_true')
    parser.add_argument('--skip-build', action='store_true', help='跳过数据集构建（已有时加速）')
    parser.add_argument('--max-train-rows', type=int, default=None, help='训练子采样行数（加速）')
    parser.add_argument('--build-only', action='store_true', help='只构建数据集，不训练')
    parser.add_argument('--skip-train', action='store_true')
    args = parser.parse_args()

    t0 = time.time()
    print('=' * 64)
    print('智域天图 · ML 流水线')
    print('  气象 37 城 | 空气 42 城 | 7日预测 | 灾害后处理 | 7+1 模型')
    print('=' * 64)

    if not args.skip_eda:
        from ml.eda.run_eda import run_eda
        run_eda()

    if not args.skip_build:
        from ml.features.weather_features import build_weather_forecast_dataset
        from ml.features.air_features import build_air_forecast_dataset
        build_weather_forecast_dataset(rebuild_graph=True)
        build_air_forecast_dataset(rebuild_graph=True)
    else:
        print('跳过数据集构建（使用已有 csv）')

    if not args.build_only and not args.skip_train:
        from ml.models.train_all import train_all_models
        train_all_models(max_train_rows=args.max_train_rows)

    elapsed = time.time() - t0
    print(f'\n流水线完成，耗时 {elapsed:.1f}s')
    print('输出: ml/outputs/')


if __name__ == '__main__':
    main()
