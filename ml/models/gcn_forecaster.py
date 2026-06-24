"""GraphSAGE 图预测：按日全图快照 + 2 层 SAGEConv，气象/空气双域。"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from ml.config import (
    AIR_INPUT_COLS, AIR_REG_TARGETS, GRAPH_AIR_DIR, GRAPH_WEATHER_DIR,
    WEATHER_CLS_TARGETS, WEATHER_INPUT_COLS, WEATHER_REG_TARGETS,
    WEATHER_TYPE_LABELS, WIND_DIRECTION_LABELS,
)
from ml.graph.build_graph import load_graph

def _date_key(dt):
    return pd.Timestamp(dt).normalize()

H1 = 1

WEATHER_NODE_COLS = [c for c in WEATHER_INPUT_COLS if not c.startswith('neighbor_')]
AIR_NODE_COLS = [c for c in AIR_INPUT_COLS if not c.startswith('neighbor_')]

CLS_NUM_CLASSES = {
    'is_rainy': 2,
    'day_weather_code': len(WEATHER_TYPE_LABELS),
    'wind_direction_code': len(WIND_DIRECTION_LABELS),
}


def _bidirectional_edge_index(edge_index: np.ndarray) -> np.ndarray:
    ei = np.asarray(edge_index, dtype=np.int64)
    if ei.size == 0:
        return ei
    rev = ei[::-1].copy()
    combined = np.concatenate([ei, rev], axis=1)
    # 去重边
    pairs = {tuple(combined[:, i]) for i in range(combined.shape[1])}
    out = np.array(list(pairs), dtype=np.int64).T
    return out


def _fill_snapshot(grp, city_to_idx, n, feat_cols, reg_targets, cls_targets=None):
    f_dim = len(feat_cols)
    r_dim = len(reg_targets)
    x = np.zeros((n, f_dim), dtype=np.float32)
    y_reg = np.zeros((n, r_dim), dtype=np.float32)
    y_cls = {c: np.zeros(n, dtype=np.int64) for c in (cls_targets or [])}
    mask = np.zeros(n, dtype=bool)

    for _, row in grp.iterrows():
        idx = city_to_idx.get(row['city'])
        if idx is None:
            continue
        mask[idx] = True
        x[idx] = row[feat_cols].astype(float).values
        for j, t in enumerate(reg_targets):
            y_reg[idx, j] = float(row[f'target_{t}_h{H1}'])
        for c in (cls_targets or []):
            y_cls[c][idx] = int(row[f'target_{c}_h{H1}'])

    return x, y_reg, y_cls, mask


def _build_snapshots(df, graph_meta, feat_cols, reg_targets, cls_targets=None, scaler=None, fit_scaler=False):
    city_to_idx = graph_meta['city_to_idx']
    n = graph_meta['num_nodes']

    if fit_scaler:
        scaler = StandardScaler()
        scaler.fit(df[feat_cols].astype(float).values)

    snapshots = []
    for dt, grp in df.groupby('date', sort=True):
        x, y_reg, y_cls, mask = _fill_snapshot(grp, city_to_idx, n, feat_cols, reg_targets, cls_targets)
        if scaler is not None:
            x = scaler.transform(x).astype(np.float32)
        snapshots.append({
            'date': _date_key(dt), 'x': x, 'y_reg': y_reg, 'y_cls': y_cls, 'mask': mask,
        })
    return snapshots, scaler


def _weather_pred_from_snapshots(test_df, graph_meta, reg_pred_by_date, cls_pred_by_date):
    rows = []
    city_to_idx = graph_meta['city_to_idx']
    idx_to_city = graph_meta['cities']
    for dt, grp in test_df.groupby('date', sort=True):
        dk = _date_key(dt)
        rp = reg_pred_by_date[dk]
        for _, row in grp.iterrows():
            idx = city_to_idx.get(row['city'])
            if idx is None:
                continue
            rec = {'city': row['city'], 'date': dt}
            for j, t in enumerate(WEATHER_REG_TARGETS):
                rec[f'pred_{t}'] = float(rp[idx, j])
            for c in WEATHER_CLS_TARGETS:
                rec[f'pred_{c}'] = int(cls_pred_by_date[c][dk][idx])
            rows.append(rec)
    return pd.DataFrame(rows)


def _air_pred_from_snapshots(test_df, graph_meta, pred_by_date):
    rows = []
    city_to_idx = graph_meta['city_to_idx']
    for dt, grp in test_df.groupby('date', sort=True):
        dk = _date_key(dt)
        pp = pred_by_date[dk]
        for _, row in grp.iterrows():
            idx = city_to_idx.get(row['city'])
            if idx is None:
                continue
            rec = {'city': row['city'], 'date': dt}
            for j, t in enumerate(AIR_REG_TARGETS):
                rec[f'pred_{t}'] = float(pp[idx, j])
            rows.append(rec)
    return pd.DataFrame(rows)


def _train_graph_model(
    snapshots,
    edge_index,
    build_model,
    epochs,
    batch_size,
    lr,
    device,
    cls_targets=None,
    cls_weight=0.3,
):
    import torch
    import torch.nn as nn
    from torch_geometric.data import Batch, Data
    from torch_geometric.loader import DataLoader

    ei = torch.tensor(edge_index, dtype=torch.long, device=device)

    data_list = []
    for snap in snapshots:
        mask = snap['mask']
        if not mask.any():
            continue
        data = Data(
            x=torch.tensor(snap['x'], dtype=torch.float32),
            edge_index=ei,
            y_reg=torch.tensor(snap['y_reg'], dtype=torch.float32),
            mask=torch.tensor(mask, dtype=torch.bool),
        )
        for c in (cls_targets or []):
            setattr(data, f'y_{c}', torch.tensor(snap['y_cls'][c], dtype=torch.long))
        data_list.append(data)

    if not data_list:
        raise ValueError('无有效图快照')

    in_dim = data_list[0].x.shape[1]
    model = build_model(in_dim, ei).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    reg_loss_fn = nn.MSELoss()
    cls_loss_fn = nn.CrossEntropyLoss()
    loader = DataLoader(data_list, batch_size=batch_size, shuffle=True)

    model.train()
    for ep in range(epochs):
        total = 0.0
        for batch in loader:
            batch = batch.to(device)
            opt.zero_grad()
            reg_pred, cls_pred = model(batch.x, batch.edge_index, batch.batch)
            mask = batch.mask
            loss = reg_loss_fn(reg_pred[mask], batch.y_reg[mask])
            for c in (cls_targets or []):
                y_c = getattr(batch, f'y_{c}')
                loss = loss + cls_weight * cls_loss_fn(cls_pred[c][mask], y_c[mask])
            loss.backward()
            opt.step()
            total += float(loss.item())
        if (ep + 1) % 5 == 0:
            print(f'    GraphSAGE epoch {ep + 1}/{epochs} loss={total / len(loader):.4f}', flush=True)

    return model


def _predict_snapshots(model, snapshots, edge_index, device, cls_targets=None):
    import torch
    from torch_geometric.data import Data

    ei = torch.tensor(edge_index, dtype=torch.long, device=device)
    model.eval()
    reg_by_date, cls_by_date = {}, {c: {} for c in (cls_targets or [])}

    with torch.no_grad():
        for snap in snapshots:
            x = torch.tensor(snap['x'], dtype=torch.float32, device=device)
            reg_pred, cls_pred = model(x, ei, batch=None)
            reg_by_date[_date_key(snap['date'])] = reg_pred.cpu().numpy()
            for c in (cls_targets or []):
                cls_by_date[c][_date_key(snap['date'])] = cls_pred[c].argmax(dim=1).cpu().numpy()

    if cls_targets:
        cls_out = {c: cls_by_date[c] for c in cls_targets}
        return reg_by_date, cls_out
    return reg_by_date


def train_weather_graphsage(
    train_df, test_df,
    hidden=128, epochs=20, batch_size=32, lr=1e-3, device=None,
    graph_dir=GRAPH_WEATHER_DIR,
):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch_geometric.nn import SAGEConv

    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    graph = load_graph(graph_dir)
    edge_index = _bidirectional_edge_index(graph['edge_index'])

    train_snaps, scaler = _build_snapshots(
        train_df, graph, WEATHER_NODE_COLS, WEATHER_REG_TARGETS, WEATHER_CLS_TARGETS, fit_scaler=True,
    )
    test_snaps, _ = _build_snapshots(
        test_df, graph, WEATHER_NODE_COLS, WEATHER_REG_TARGETS, WEATHER_CLS_TARGETS, scaler=scaler,
    )

    def build_model(in_dim, ei):
        class WeatherGraphSAGE(nn.Module):
            def __init__(self):
                super().__init__()
                self.conv1 = SAGEConv(in_dim, hidden)
                self.conv2 = SAGEConv(hidden, hidden)
                fused = hidden + in_dim
                self.reg_head = nn.Sequential(
                    nn.Linear(fused, hidden // 2), nn.ReLU(), nn.Linear(hidden // 2, len(WEATHER_REG_TARGETS)),
                )
                self.cls_heads = nn.ModuleDict({
                    c: nn.Linear(fused, CLS_NUM_CLASSES[c]) for c in WEATHER_CLS_TARGETS
                })
                self._ei = ei

            def forward(self, x, edge_index, batch=None):
                h1 = F.relu(self.conv1(x, edge_index))
                h1 = F.dropout(h1, p=0.1, training=self.training)
                h2 = F.relu(self.conv2(h1, edge_index))
                h = torch.cat([h2, x], dim=1)
                reg = self.reg_head(h)
                cls = {c: head(h) for c, head in self.cls_heads.items()}
                return reg, cls

        return WeatherGraphSAGE()

    model = _train_graph_model(
        train_snaps, edge_index, build_model, epochs, batch_size, lr, device, WEATHER_CLS_TARGETS,
    )
    reg_pred, cls_pred = _predict_snapshots(model, test_snaps, edge_index, device, WEATHER_CLS_TARGETS)
    pred_df = _weather_pred_from_snapshots(test_df, graph, reg_pred, cls_pred)
    return model, pred_df, scaler


def train_air_graphsage(
    train_df, test_df,
    hidden=128, epochs=20, batch_size=32, lr=1e-3, device=None,
    graph_dir=GRAPH_AIR_DIR,
):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch_geometric.nn import SAGEConv

    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    graph = load_graph(graph_dir)
    edge_index = _bidirectional_edge_index(graph['edge_index'])

    train_snaps, scaler = _build_snapshots(
        train_df, graph, AIR_NODE_COLS, AIR_REG_TARGETS, fit_scaler=True,
    )
    test_snaps, _ = _build_snapshots(
        test_df, graph, AIR_NODE_COLS, AIR_REG_TARGETS, scaler=scaler,
    )

    def build_model(in_dim, ei):
        class AirGraphSAGE(nn.Module):
            def __init__(self):
                super().__init__()
                self.conv1 = SAGEConv(in_dim, hidden)
                self.conv2 = SAGEConv(hidden, hidden)
                fused = hidden + in_dim
                self.head = nn.Sequential(
                    nn.Linear(fused, hidden // 2), nn.ReLU(), nn.Linear(hidden // 2, len(AIR_REG_TARGETS)),
                )

            def forward(self, x, edge_index, batch=None):
                h1 = F.relu(self.conv1(x, edge_index))
                h1 = F.dropout(h1, p=0.1, training=self.training)
                h2 = F.relu(self.conv2(h1, edge_index))
                h = torch.cat([h2, x], dim=1)
                return self.head(h), {}

        return AirGraphSAGE()

    model = _train_graph_model(
        train_snaps, edge_index, build_model, epochs, batch_size, lr, device,
    )
    reg_pred = _predict_snapshots(model, test_snaps, edge_index, device)
    pred_df = _air_pred_from_snapshots(test_df, graph, reg_pred)
    return model, pred_df, scaler


def save_models(weather_model, air_model, out_dir, weather_scaler=None, air_scaler=None):
    import joblib
    import torch

    os.makedirs(out_dir, exist_ok=True)
    torch.save(weather_model.state_dict(), os.path.join(out_dir, 'gcn_weather_graphsage.pt'))
    torch.save(air_model.state_dict(), os.path.join(out_dir, 'gcn_air_graphsage.pt'))
    if weather_scaler is not None:
        joblib.dump(weather_scaler, os.path.join(out_dir, 'gcn_weather_scaler.pkl'))
    if air_scaler is not None:
        joblib.dump(air_scaler, os.path.join(out_dir, 'gcn_air_scaler.pkl'))
