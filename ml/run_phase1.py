"""
第一阶段流水线：EDA → 图构建 → 数据集 → 基线模型

用法（项目根目录）:
  .venv\\Scripts\\python.exe ml/run_phase1.py
  .venv\\Scripts\\python.exe ml/run_phase1.py --skip-eda
"""
import argparse
import os
import sys
import time

# 确保项目根在 path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)


def main():
    parser = argparse.ArgumentParser(description='智域天图 ML 第一阶段流水线')
    parser.add_argument('--skip-eda', action='store_true', help='跳过 EDA（数据集已存在时加速）')
    parser.add_argument('--skip-train', action='store_true', help='只构建数据集，不训练')
    args = parser.parse_args()

    t0 = time.time()
    print('=' * 60)
    print('智域天图 · ML 第一阶段')
    print('  1. EDA  2. 图构建  3. 数据集  4. 基线模型 (LR + RF)')
    print('=' * 60)

    if not args.skip_eda:
        from ml.eda.run_eda import run_eda
        run_eda()

    from ml.graph.build_graph import build_city_graph, save_graph
    from ml.config import GRAPH_DIR
    from ml.data.loader import load_train_features

    cities = sorted(load_train_features()['city'].unique())
    graph = build_city_graph(cities)
    save_graph(graph, GRAPH_DIR)
    print(f'空间图: {graph["num_nodes"]} 节点, {graph["num_edges"]} 边')

    from ml.features.build_dataset import build_dataset
    build_dataset(rebuild_graph=False)

    if not args.skip_train:
        from ml.models.train_baselines import train_baselines
        report = train_baselines()
        print('\n--- 基线对比 ---')
        for m in report['models']:
            print(f'  {m["model"]:20s}  F1={m["f1"]:.4f}  AUC={m["roc_auc"]:.4f}  '
                  f'Prec={m["precision"]:.4f}  Rec={m["recall"]:.4f}')

    elapsed = time.time() - t0
    print(f'\n第一阶段完成，耗时 {elapsed:.1f}s')
    print(f'输出目录: ml/outputs/')


if __name__ == '__main__':
    main()
