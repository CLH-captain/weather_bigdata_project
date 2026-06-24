"""GRU/LSTM 时序预测：3 步 lag 序列 + 静态特征，气象/空气双域。"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from ml.config import (
    AIR_INPUT_COLS, AIR_REG_TARGETS,
    WEATHER_CLS_TARGETS, WEATHER_INPUT_COLS, WEATHER_REG_TARGETS,
    WEATHER_TYPE_LABELS, WIND_DIRECTION_LABELS,
)

H1 = 1

# 3 日 lag 序列：t-3, t-2, t-1
WEATHER_SEQ_STEPS = [
    ['max_temp_lag3', 'min_temp_lag3'],
    ['max_temp_lag2', 'min_temp_lag2'],
    ['max_temp_lag1', 'min_temp_lag1', 'humidity_lag1', 'precipitation_lag1', 'wind_speed_lag1', 'wind_direction_lag1'],
]

WEATHER_STATIC_COLS = [
    'month_num', 'season_num', 'weekday_num',
    'avg_max_temp_7d', 'avg_min_temp_7d', 'avg_humidity_7d',
    'sum_precipitation_7d', 'rainy_ratio_7d', 'avg_wind_speed_7d',
    'neighbor_avg_max_temp', 'neighbor_avg_precip_7d',
]

AIR_SEQ_STEPS = [
    ['aqi_lag3', 'pm25_lag3', 'pm10_lag1', 'o3_lag1'],
    ['aqi_lag2', 'pm25_lag2', 'pm10_lag1', 'o3_lag1'],
    ['aqi_lag1', 'pm25_lag1', 'pm10_lag1', 'o3_lag1'],
]

AIR_STATIC_COLS = [
    'month_num', 'season_num', 'weekday_num',
    'avg_aqi_7d', 'avg_pm25_7d', 'avg_pm10_7d', 'avg_o3_7d',
    'neighbor_avg_aqi', 'neighbor_avg_pm25',
]

CLS_NUM_CLASSES = {
    'is_rainy': 2,
    'day_weather_code': len(WEATHER_TYPE_LABELS),
    'wind_direction_code': len(WIND_DIRECTION_LABELS),
}


def _weather_reg_cols(h=H1):
    return [f'target_{t}_h{h}' for t in WEATHER_REG_TARGETS]


def _weather_cls_cols(h=H1):
    return [f'target_{t}_h{h}' for t in WEATHER_CLS_TARGETS]


def _air_target_cols(h=H1):
    return [f'target_{t}_h{h}' for t in AIR_REG_TARGETS]


def _pad_seq_row(row, step_cols, width):
    vals = [float(row.get(c, 0) or 0) for c in step_cols]
    if len(vals) < width:
        vals = vals + [vals[-1] if vals else 0.0] * (width - len(vals))
    return vals[:width]


def build_weather_arrays(df):
    width = max(len(s) for s in WEATHER_SEQ_STEPS)
    seq, static, y_reg, y_cls = [], [], [], {c: [] for c in WEATHER_CLS_TARGETS}
    for _, row in df.iterrows():
        steps = [_pad_seq_row(row, cols, width) for cols in WEATHER_SEQ_STEPS]
        seq.append(steps)
        static.append([float(row.get(c, 0) or 0) for c in WEATHER_STATIC_COLS if c in row])
        y_reg.append([float(row[f'target_{t}_h{H1}']) for t in WEATHER_REG_TARGETS])
        for c in WEATHER_CLS_TARGETS:
            y_cls[c].append(int(row[f'target_{c}_h{H1}']))
    return (
        np.asarray(seq, dtype=np.float32),
        np.asarray(static, dtype=np.float32),
        np.asarray(y_reg, dtype=np.float32),
        {k: np.asarray(v, dtype=np.int64) for k, v in y_cls.items()},
    )


def build_air_arrays(df):
    width = max(len(s) for s in AIR_SEQ_STEPS)
    seq, static, y = [], [], []
    for _, row in df.iterrows():
        steps = [_pad_seq_row(row, cols, width) for cols in AIR_SEQ_STEPS]
        seq.append(steps)
        static.append([float(row.get(c, 0) or 0) for c in AIR_STATIC_COLS if c in row])
        y.append([float(row[f'target_{t}_h{H1}']) for t in AIR_REG_TARGETS])
    return (
        np.asarray(seq, dtype=np.float32),
        np.asarray(static, dtype=np.float32),
        np.asarray(y, dtype=np.float32),
    )


def _weather_pred_df(test_df, reg_pred, cls_pred):
    pred_df = test_df[['city', 'date']].copy().reset_index(drop=True)
    for i, t in enumerate(WEATHER_REG_TARGETS):
        pred_df[f'pred_{t}'] = reg_pred[:, i]
    for c in WEATHER_CLS_TARGETS:
        pred_df[f'pred_{c}'] = cls_pred[c]
    return pred_df


def _air_pred_df(test_df, pred):
    pred_df = test_df[['city', 'date']].copy().reset_index(drop=True)
    for i, t in enumerate(AIR_REG_TARGETS):
        pred_df[f'pred_{t}'] = pred[:, i]
    return pred_df


def train_weather_gru(train_df, test_df, hidden=128, epochs=20, batch_size=512, lr=1e-3, device=None):
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')

    X_seq, X_static, y_reg, y_cls = build_weather_arrays(train_df)
    X_seq_te, X_static_te, _, _ = build_weather_arrays(test_df)

    class WeatherGRU(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(X_seq.shape[2], hidden, num_layers=2, batch_first=True, dropout=0.1)
            fused = hidden + X_static.shape[1]
            self.reg_head = nn.Sequential(nn.Linear(fused, hidden // 2), nn.ReLU(), nn.Linear(hidden // 2, len(WEATHER_REG_TARGETS)))
            self.cls_heads = nn.ModuleDict({
                c: nn.Linear(fused, CLS_NUM_CLASSES[c]) for c in WEATHER_CLS_TARGETS
            })

        def forward(self, seq, static):
            out, _ = self.gru(seq)
            h = torch.cat([out[:, -1, :], static], dim=1)
            reg = self.reg_head(h)
            cls = {c: head(h) for c, head in self.cls_heads.items()}
            return reg, cls

    model = WeatherGRU().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    reg_loss_fn = nn.MSELoss()
    cls_loss_fn = nn.CrossEntropyLoss()

    t_seq = torch.tensor(X_seq, device=device)
    t_static = torch.tensor(X_static, device=device)
    t_reg = torch.tensor(y_reg, device=device)
    t_cls = {c: torch.tensor(y_cls[c], device=device) for c in WEATHER_CLS_TARGETS}

    loader = DataLoader(TensorDataset(t_seq, t_static, t_reg, *[t_cls[c] for c in WEATHER_CLS_TARGETS]),
                        batch_size=batch_size, shuffle=True)

    model.train()
    for ep in range(epochs):
        total = 0.0
        for batch in loader:
            bs, bst, br = batch[0], batch[1], batch[2]
            bc = {c: batch[3 + i] for i, c in enumerate(WEATHER_CLS_TARGETS)}
            opt.zero_grad()
            pr, pc = model(bs, bst)
            loss = reg_loss_fn(pr, br)
            for c in WEATHER_CLS_TARGETS:
                loss = loss + 0.3 * cls_loss_fn(pc[c], bc[c])
            loss.backward()
            opt.step()
            total += float(loss.item())
        if (ep + 1) % 5 == 0:
            print(f'    weather GRU epoch {ep + 1}/{epochs} loss={total / len(loader):.4f}', flush=True)

    model.eval()
    with torch.no_grad():
        te_seq = torch.tensor(X_seq_te, device=device)
        te_static = torch.tensor(X_static_te, device=device)
        pr, pc = model(te_seq, te_static)
        reg_pred = pr.cpu().numpy()
        cls_pred = {c: pc[c].argmax(dim=1).cpu().numpy() for c in WEATHER_CLS_TARGETS}

    return model, _weather_pred_df(test_df, reg_pred, cls_pred)


def train_air_gru(train_df, test_df, hidden=128, epochs=20, batch_size=512, lr=1e-3, device=None):
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')

    X_seq, X_static, y = build_air_arrays(train_df)
    X_seq_te, X_static_te, _ = build_air_arrays(test_df)

    class AirGRU(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(X_seq.shape[2], hidden, num_layers=2, batch_first=True, dropout=0.1)
            fused = hidden + X_static.shape[1]
            self.head = nn.Sequential(nn.Linear(fused, hidden // 2), nn.ReLU(), nn.Linear(hidden // 2, len(AIR_REG_TARGETS)))

        def forward(self, seq, static):
            out, _ = self.gru(seq)
            h = torch.cat([out[:, -1, :], static], dim=1)
            return self.head(h)

    model = AirGRU().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    t_seq = torch.tensor(X_seq, device=device)
    t_static = torch.tensor(X_static, device=device)
    t_y = torch.tensor(y, device=device)
    loader = DataLoader(TensorDataset(t_seq, t_static, t_y), batch_size=batch_size, shuffle=True)

    model.train()
    for ep in range(epochs):
        total = 0.0
        for bs, bst, by in loader:
            opt.zero_grad()
            loss = loss_fn(model(bs, bst), by)
            loss.backward()
            opt.step()
            total += float(loss.item())
        if (ep + 1) % 5 == 0:
            print(f'    air GRU epoch {ep + 1}/{epochs} loss={total / len(loader):.4f}', flush=True)

    model.eval()
    with torch.no_grad():
        pred = model(torch.tensor(X_seq_te, device=device), torch.tensor(X_static_te, device=device)).cpu().numpy()

    return model, _air_pred_df(test_df, pred)


def save_models(weather_model, air_model, out_dir):
    import torch
    os.makedirs(out_dir, exist_ok=True)
    torch.save(weather_model.state_dict(), os.path.join(out_dir, 'lstm_weather_gru.pt'))
    torch.save(air_model.state_dict(), os.path.join(out_dir, 'lstm_air_gru.pt'))
