"""降水概率：由预测降水量 + 可选降雨分类概率融合得到。"""
import json
import os

import numpy as np
from sklearn.linear_model import LogisticRegression


class PrecipProbCalibrator:
    """
    基于历史 (降水量, 是否降雨) 拟合校准器，
    推理时用预测降水量映射为 P(降雨)，并与 is_rainy 分类概率融合。
    """

    def __init__(self, blend_reg_weight=0.65):
        self.blend_reg_weight = blend_reg_weight
        self._lr = LogisticRegression(max_iter=500, C=1.0)
        self._fitted = False
        self._bin_edges = None
        self._bin_rates = None

    def fit(self, precipitation, is_rainy):
        precip = np.asarray(precipitation, dtype=float).reshape(-1)
        rainy = np.asarray(is_rainy, dtype=int).reshape(-1)
        mask = np.isfinite(precip) & np.isfinite(rainy)
        precip, rainy = precip[mask], rainy[mask]

        # 分箱经验概率（用于 sigmoid 回退）
        edges = [0, 0.1, 0.5, 2, 5, 10, 25, 50, 9999]
        rates = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            m = (precip >= lo) & (precip < hi)
            rates.append(float(rainy[m].mean()) if m.sum() > 10 else (0.05 if hi <= 0.5 else 0.5))
        self._bin_edges = edges
        self._bin_rates = rates

        X = np.column_stack([precip, np.log1p(np.maximum(precip, 0))])
        self._lr.fit(X, rainy)
        self._fitted = True
        return self

    def _from_precip(self, precip_mm):
        p = np.asarray(precip_mm, dtype=float)
        if not self._fitted:
            return np.clip(p / 10.0, 0, 1)
        X = np.column_stack([p, np.log1p(np.maximum(p, 0))])
        return self._lr.predict_proba(X)[:, 1]

    def probability(self, precip_mm, rainy_cls_prob=None):
        """返回 0~1 降水概率。"""
        p_reg = self._from_precip(precip_mm)
        if rainy_cls_prob is None:
            return np.clip(p_reg, 0, 1)
        p_cls = np.asarray(rainy_cls_prob, dtype=float)
        w = self.blend_reg_weight
        return np.clip(w * p_reg + (1 - w) * p_cls, 0, 1)

    def save(self, path):
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        import joblib
        joblib.dump(self, path)

    @classmethod
    def load(cls, path):
        import joblib
        return joblib.load(path)


def add_precip_prob_targets(df, calibrator, horizon=7, precip_col_tpl='target_precipitation_h{}', rainy_col_tpl='target_is_rainy_h{}'):
    """为数据集各 horizon 添加 target_precip_prob_h* 列。"""
    df = df.copy()
    for h in range(1, horizon + 1):
        pc = precip_col_tpl.format(h)
        rc = rainy_col_tpl.format(h)
        if pc in df.columns:
            df[f'target_precip_prob_h{h}'] = calibrator.probability(
                df[pc].values,
                df[rc].values if rc in df.columns else None,
            )
    return df


def enrich_prediction_df(pred_df, calibrator):
    """预测结果 DataFrame 增加 pred_precip_prob。"""
    out = pred_df.copy()
    rainy_prob = None
    if 'pred_is_rainy' in out.columns:
        rainy_prob = out['pred_is_rainy'].astype(float).values
    out['pred_precip_prob'] = calibrator.probability(
        out['pred_precipitation'].values if 'pred_precipitation' in out.columns else 0,
        rainy_prob,
    )
    return out
