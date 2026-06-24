"""基线模型训练：逻辑回归 + 随机森林（灾害二分类）。"""
import json
import os
from datetime import datetime

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, classification_report, confusion_matrix,
    f1_score, precision_score, recall_score, roc_auc_score, roc_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.config import ALL_FEATURE_COLS, DATASET_DIR, MODEL_DIR

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


def _evaluate(name, model, X_test, y_test):
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, 'predict_proba') else y_pred.astype(float)

    metrics = {
        'model': name,
        'accuracy': round(float(accuracy_score(y_test, y_pred)), 4),
        'precision': round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        'recall': round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        'f1': round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        'roc_auc': round(float(roc_auc_score(y_test, y_prob)), 4) if len(np.unique(y_test)) > 1 else 0.0,
        'confusion_matrix': confusion_matrix(y_test, y_pred).tolist(),
        'classification_report': classification_report(y_test, y_pred, zero_division=0),
    }
    return metrics, y_prob


def _plot_roc(results, y_test, out_dir):
    fig, ax = plt.subplots(figsize=(7, 5))
    for name, y_prob in results:
        if len(np.unique(y_test)) <= 1:
            continue
        fpr, tpr, _ = roc_curve(y_test, y_prob)
        auc = roc_auc_score(y_test, y_prob)
        ax.plot(fpr, tpr, label=f'{name} (AUC={auc:.3f})')
    ax.plot([0, 1], [0, 1], 'k--', alpha=0.4)
    ax.set_xlabel('False Positive Rate')
    ax.set_ylabel('True Positive Rate')
    ax.set_title('基线模型 ROC 曲线')
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'baseline_roc.png'), dpi=120)
    plt.close(fig)


def _plot_feature_importance(rf_model, feature_cols, out_dir):
    """随机森林特征重要性。"""
    importances = rf_model.named_steps['clf'].feature_importances_
    idx = np.argsort(importances)[::-1][:12]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh([feature_cols[i] for i in idx[::-1]], importances[idx[::-1]], color='#10b981')
    ax.set_xlabel('Importance')
    ax.set_title('随机森林特征重要性 Top 12')
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'rf_feature_importance.png'), dpi=120)
    plt.close(fig)


def train_baselines(dataset_dir=DATASET_DIR, out_dir=MODEL_DIR):
    os.makedirs(out_dir, exist_ok=True)

    csv_path = os.path.join(dataset_dir, 'disaster_dataset.csv')
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f'请先运行 build_dataset.py: {csv_path}')

    df = pd.read_csv(csv_path, parse_dates=['feature_date'])
    feature_cols = [c for c in ALL_FEATURE_COLS if c in df.columns]

    train_df = df[df['split'] == 'train']
    test_df = df[df['split'] == 'test']

    X_train = train_df[feature_cols].values
    y_train = train_df['is_disaster'].values
    X_test = test_df[feature_cols].values
    y_test = test_df['is_disaster'].values

    print(f'训练集: {len(X_train)} (灾害 {y_train.sum()}), 测试集: {len(X_test)} (灾害 {y_test.sum()})')

    models = {
        'LogisticRegression': Pipeline([
            ('scaler', StandardScaler()),
            ('clf', LogisticRegression(max_iter=1000, class_weight='balanced', random_state=42)),
        ]),
        'RandomForest': Pipeline([
            ('scaler', StandardScaler()),
            ('clf', RandomForestClassifier(
                n_estimators=200, max_depth=12, class_weight='balanced',
                random_state=42, n_jobs=-1,
            )),
        ]),
    }

    all_metrics = []
    roc_data = []

    for name, model in models.items():
        print(f'\n训练 {name}...')
        model.fit(X_train, y_train)
        metrics, y_prob = _evaluate(name, model, X_test, y_test)
        all_metrics.append(metrics)
        roc_data.append((name, y_prob))

        joblib.dump(model, os.path.join(out_dir, f'baseline_{name.lower()}.pkl'))
        print(f'  F1={metrics["f1"]:.4f}  AUC={metrics["roc_auc"]:.4f}  Recall={metrics["recall"]:.4f}')

        if name == 'RandomForest':
            _plot_feature_importance(model, feature_cols, out_dir)

    _plot_roc(roc_data, y_test, out_dir)

    report = {
        'trained_at': datetime.now().isoformat(timespec='seconds'),
        'feature_cols': feature_cols,
        'train_size': len(X_train),
        'test_size': len(X_test),
        'test_pos_rate': round(float(y_test.mean()), 4),
        'models': all_metrics,
    }
    with open(os.path.join(out_dir, 'baseline_metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f'\n基线训练完成 → {out_dir}')
    return report


if __name__ == '__main__':
    train_baselines()
