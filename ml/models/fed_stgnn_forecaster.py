"""Fed-STGNN：GRU 时序 + GraphSAGE 空间 + Flower FedAvg 联邦（5 客户端）。"""
from __future__ import annotations

import copy
import math
import os

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from ml.config import (
    AIR_REG_TARGETS, GRAPH_AIR_DIR, GRAPH_WEATHER_DIR,
    WEATHER_CLS_TARGETS, WEATHER_REG_TARGETS,
    WEATHER_TYPE_LABELS, WIND_DIRECTION_LABELS,
)
from ml.data.cities import AIR_CITIES, SPARSE_WEATHER_CITIES, WEATHER_CITIES
from ml.data.city_coords import CITY_COORDS
from ml.graph.build_graph import load_graph
from ml.models.gcn_forecaster import (
    _air_pred_from_snapshots,
    _bidirectional_edge_index,
    _date_key,
    _weather_pred_from_snapshots,
)
from ml.models.lstm_forecaster import (
    AIR_SEQ_STEPS, AIR_STATIC_COLS,
    WEATHER_SEQ_STEPS, WEATHER_STATIC_COLS, _pad_seq_row,
)

H1 = 1
FED_NUM_CLIENTS = 5

WEATHER_STATIC = [c for c in WEATHER_STATIC_COLS if not c.startswith('neighbor_')]
AIR_STATIC = [c for c in AIR_STATIC_COLS if not c.startswith('neighbor_')]

CLS_NUM_CLASSES = {
    'is_rainy': 2,
    'day_weather_code': len(WEATHER_TYPE_LABELS),
    'wind_direction_code': len(WIND_DIRECTION_LABELS),
}


def _haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _assign_to_anchors(cities, anchors):
    """按地理距离将城市分配到最近锚点（稀疏城）客户端。"""
    groups = {a: [] for a in anchors}
    for city in cities:
        lat1, lon1 = CITY_COORDS[city]
        best = min(
            anchors,
            key=lambda a: _haversine_km(lat1, lon1, CITY_COORDS[a][0], CITY_COORDS[a][1]),
        )
        groups[best].append(city)
    return [groups[a] for a in anchors]


def _equal_split(cities, n=FED_NUM_CLIENTS):
    chunks = np.array_split(sorted(cities), n)
    return [list(c) for c in chunks]


def build_fed_client_groups(domain='weather'):
    """气象 37 城均分 5 客户端；空气 42 城按 5 稀疏城锚点分配。"""
    if domain == 'weather':
        return _equal_split(WEATHER_CITIES, FED_NUM_CLIENTS)
    anchors = sorted(SPARSE_WEATHER_CITIES)
    return _assign_to_anchors(sorted(AIR_CITIES), anchors)


def _client_node_masks(groups, city_to_idx, n):
    masks = []
    for cities in groups:
        m = np.zeros(n, dtype=bool)
        for c in cities:
            if c in city_to_idx:
                m[city_to_idx[c]] = True
        masks.append(m)
    return masks


def _fill_stgnn_snapshot(grp, city_to_idx, n, seq_steps, static_cols, reg_targets, cls_targets=None):
    seq_width = max(len(s) for s in seq_steps)
    seq_len = len(seq_steps)
    s_dim = len(static_cols)
    r_dim = len(reg_targets)

    seq = np.zeros((n, seq_len, seq_width), dtype=np.float32)
    static = np.zeros((n, s_dim), dtype=np.float32)
    y_reg = np.zeros((n, r_dim), dtype=np.float32)
    y_cls = {c: np.zeros(n, dtype=np.int64) for c in (cls_targets or [])}
    mask = np.zeros(n, dtype=bool)

    for _, row in grp.iterrows():
        idx = city_to_idx.get(row['city'])
        if idx is None:
            continue
        mask[idx] = True
        for t, cols in enumerate(seq_steps):
            seq[idx, t] = _pad_seq_row(row, cols, seq_width)
        static[idx] = row[static_cols].astype(float).values
        for j, t in enumerate(reg_targets):
            y_reg[idx, j] = float(row[f'target_{t}_h{H1}'])
        for c in (cls_targets or []):
            y_cls[c][idx] = int(row[f'target_{c}_h{H1}'])

    return seq, static, y_reg, y_cls, mask


def _build_stgnn_snapshots(df, graph_meta, seq_steps, static_cols, reg_targets, cls_targets=None,
                           scaler_seq=None, scaler_static=None, fit_scaler=False):
    city_to_idx = graph_meta['city_to_idx']
    n = graph_meta['num_nodes']

    flat_seq, flat_static = [], []
    for _, row in df.iterrows():
        if row['city'] not in city_to_idx:
            continue
        width = max(len(s) for s in seq_steps)
        for cols in seq_steps:
            flat_seq.append(_pad_seq_row(row, cols, width))
        flat_static.append(row[static_cols].astype(float).values)

    if fit_scaler:
        scaler_seq = StandardScaler()
        scaler_static = StandardScaler()
        scaler_seq.fit(np.asarray(flat_seq, dtype=np.float32))
        scaler_static.fit(np.asarray(flat_static, dtype=np.float32))

    snapshots = []
    for dt, grp in df.groupby('date', sort=True):
        seq, static, y_reg, y_cls, mask = _fill_stgnn_snapshot(
            grp, city_to_idx, n, seq_steps, static_cols, reg_targets, cls_targets,
        )
        if scaler_seq is not None:
            width = seq.shape[2]
            for i in range(n):
                for t in range(seq.shape[1]):
                    seq[i, t] = scaler_seq.transform(seq[i, t].reshape(1, -1)).ravel()
        if scaler_static is not None:
            static = scaler_static.transform(static).astype(np.float32)
        snapshots.append({
            'date': _date_key(dt),
            'seq': seq, 'static': static,
            'y_reg': y_reg, 'y_cls': y_cls, 'mask': mask,
        })
    return snapshots, scaler_seq, scaler_static


def _fedavg_state_dicts(state_dicts, weights):
    total = float(sum(weights))
    avg = {}
    for k in state_dicts[0]:
        avg[k] = sum(sd[k] * (w / total) for sd, w in zip(state_dicts, weights))
    return avg


def _train_local_stgnn(model, snapshots, edge_index, device, epochs, batch_size,
                       client_mask, cls_targets=None, cls_weight=0.3, lr=1e-3):
    import torch
    import torch.nn as nn
    from torch_geometric.data import Data
    from torch_geometric.loader import DataLoader

    ei = torch.tensor(edge_index, dtype=torch.long, device=device)
    cm = torch.tensor(client_mask, dtype=torch.bool)

    data_list = []
    for snap in snapshots:
        if not snap['mask'].any():
            continue
        data = Data(
            seq=torch.tensor(snap['seq'], dtype=torch.float32),
            static=torch.tensor(snap['static'], dtype=torch.float32),
            edge_index=ei,
            y_reg=torch.tensor(snap['y_reg'], dtype=torch.float32),
            mask=torch.tensor(snap['mask'], dtype=torch.bool),
            client_mask=cm.clone(),
        )
        for c in (cls_targets or []):
            setattr(data, f'y_{c}', torch.tensor(snap['y_cls'][c], dtype=torch.long))
        data_list.append(data)

    if not data_list:
        return 0

    opt = torch.optim.Adam(model.parameters(), lr=lr)
    reg_loss_fn = nn.MSELoss()
    cls_loss_fn = nn.CrossEntropyLoss()
    loader = DataLoader(data_list, batch_size=batch_size, shuffle=True)

    model.train()
    for _ in range(epochs):
        for batch in loader:
            batch = batch.to(device)
            opt.zero_grad()
            reg_pred, cls_pred = model(batch.seq, batch.static, batch.edge_index)
            loss_mask = batch.mask & batch.client_mask
            if not loss_mask.any():
                continue
            loss = reg_loss_fn(reg_pred[loss_mask], batch.y_reg[loss_mask])
            for c in (cls_targets or []):
                y_c = getattr(batch, f'y_{c}')
                loss = loss + cls_weight * cls_loss_fn(cls_pred[c][loss_mask], y_c[loss_mask])
            loss.backward()
            opt.step()
    return sum(int(s['mask'].sum()) for s in snapshots)


def _federated_train(build_model, train_snaps, client_masks, edge_index, device,
                     num_rounds=5, local_epochs=4, batch_size=32, cls_targets=None):
    """Flower FedAvg 风格 in-process 联邦训练。"""
    import torch

    sample_seq = train_snaps[0]['seq']
    sample_static = train_snaps[0]['static']
    model = build_model(sample_seq.shape[2], sample_static.shape[1]).to(device)

    print(f'    Fed-STGNN: {FED_NUM_CLIENTS} clients, {num_rounds} rounds × {local_epochs} local epochs', flush=True)
    for rnd in range(num_rounds):
        round_states, round_weights = [], []
        for cid, cm in enumerate(client_masks):
            local = copy.deepcopy(model)
            n_samples = _train_local_stgnn(
                local, train_snaps, edge_index, device, local_epochs, batch_size,
                cm, cls_targets=cls_targets,
            )
            if n_samples > 0:
                round_states.append({k: v.cpu().clone() for k, v in local.state_dict().items()})
                round_weights.append(n_samples)
        if round_states:
            model.load_state_dict(_fedavg_state_dicts(round_states, round_weights))
        print(f'    Fed round {rnd + 1}/{num_rounds}  clients={len(round_states)}', flush=True)

    return model


def _centralized_finetune(model, train_snaps, edge_index, n_nodes, device,
                          epochs, batch_size, cls_targets=None, lr=5e-4):
    """联邦聚合后中心端全图微调（全部节点参与 loss）。"""
    full_mask = np.ones(n_nodes, dtype=bool)
    print(f'    中心端全图微调: {epochs} epochs', flush=True)
    _train_local_stgnn(
        model, train_snaps, edge_index, device, epochs, batch_size,
        full_mask, cls_targets=cls_targets, lr=lr,
    )
    return model


def _predict_stgnn(model, snapshots, edge_index, device, cls_targets=None):
    import torch

    ei = torch.tensor(edge_index, dtype=torch.long, device=device)
    model.eval()
    reg_by_date, cls_by_date = {}, {c: {} for c in (cls_targets or [])}

    with torch.no_grad():
        for snap in snapshots:
            seq = torch.tensor(snap['seq'], dtype=torch.float32, device=device)
            static = torch.tensor(snap['static'], dtype=torch.float32, device=device)
            reg_pred, cls_pred = model(seq, static, ei)
            reg_by_date[_date_key(snap['date'])] = reg_pred.cpu().numpy()
            for c in (cls_targets or []):
                cls_by_date[c][_date_key(snap['date'])] = cls_pred[c].argmax(dim=1).cpu().numpy()

    if cls_targets:
        return reg_by_date, {c: cls_by_date[c] for c in cls_targets}
    return reg_by_date


def _build_weather_stgnn(seq_width, static_dim, hidden):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch_geometric.nn import SAGEConv

    class WeatherSTGNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(seq_width, hidden, num_layers=1, batch_first=True)
            self.static_proj = nn.Linear(static_dim, hidden // 2)
            in_dim = hidden + hidden // 2
            self.conv1 = SAGEConv(in_dim, hidden)
            self.conv2 = SAGEConv(hidden, hidden)
            fused = hidden + in_dim
            self.reg_head = nn.Sequential(
                nn.Linear(fused, hidden // 2), nn.ReLU(),
                nn.Linear(hidden // 2, len(WEATHER_REG_TARGETS)),
            )
            self.cls_heads = nn.ModuleDict({
                c: nn.Linear(fused, CLS_NUM_CLASSES[c]) for c in WEATHER_CLS_TARGETS
            })

        def forward(self, seq, static, edge_index):
            _, ht = self.gru(seq)
            ht = ht.squeeze(0)
            hs = self.static_proj(static)
            x = torch.cat([ht, hs], dim=1)
            h1 = F.relu(self.conv1(x, edge_index))
            h1 = F.dropout(h1, p=0.1, training=self.training)
            h2 = F.relu(self.conv2(h1, edge_index))
            fused = torch.cat([h2, x], dim=1)
            reg = self.reg_head(fused)
            cls = {c: head(fused) for c, head in self.cls_heads.items()}
            return reg, cls

    return WeatherSTGNN


def _build_air_stgnn(seq_width, static_dim, hidden):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch_geometric.nn import SAGEConv

    class AirSTGNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(seq_width, hidden, num_layers=1, batch_first=True)
            self.static_proj = nn.Linear(static_dim, hidden // 2)
            in_dim = hidden + hidden // 2
            self.conv1 = SAGEConv(in_dim, hidden)
            self.conv2 = SAGEConv(hidden, hidden)
            fused = hidden + in_dim
            self.head = nn.Sequential(
                nn.Linear(fused, hidden // 2), nn.ReLU(),
                nn.Linear(hidden // 2, len(AIR_REG_TARGETS)),
            )

        def forward(self, seq, static, edge_index):
            _, ht = self.gru(seq)
            ht = ht.squeeze(0)
            hs = self.static_proj(static)
            x = torch.cat([ht, hs], dim=1)
            h1 = F.relu(self.conv1(x, edge_index))
            h1 = F.dropout(h1, p=0.1, training=self.training)
            h2 = F.relu(self.conv2(h1, edge_index))
            fused = torch.cat([h2, x], dim=1)
            return self.head(fused), {}

    return AirSTGNN


def train_weather_fed_stgnn(
    train_df, test_df,
    hidden=128, num_rounds=5, local_epochs=4, finetune_epochs=8,
    batch_size=32, device=None,
    graph_dir=GRAPH_WEATHER_DIR,
):
    import torch

    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    graph = load_graph(graph_dir)
    edge_index = _bidirectional_edge_index(graph['edge_index'])
    client_groups = build_fed_client_groups('weather')
    client_masks = _client_node_masks(client_groups, graph['city_to_idx'], graph['num_nodes'])

    train_snaps, sc_seq, sc_static = _build_stgnn_snapshots(
        train_df, graph, WEATHER_SEQ_STEPS, WEATHER_STATIC, WEATHER_REG_TARGETS,
        WEATHER_CLS_TARGETS, fit_scaler=True,
    )
    test_snaps, _, _ = _build_stgnn_snapshots(
        test_df, graph, WEATHER_SEQ_STEPS, WEATHER_STATIC, WEATHER_REG_TARGETS,
        WEATHER_CLS_TARGETS, scaler_seq=sc_seq, scaler_static=sc_static,
    )

    def build_model(sw, sd):
        return _build_weather_stgnn(sw, sd, hidden)()

    model = _federated_train(
        build_model, train_snaps, client_masks, edge_index, device,
        num_rounds, local_epochs, batch_size, WEATHER_CLS_TARGETS,
    )
    if finetune_epochs > 0:
        model = _centralized_finetune(
            model, train_snaps, edge_index, graph['num_nodes'], device,
            finetune_epochs, batch_size, WEATHER_CLS_TARGETS,
        )
    reg_pred, cls_pred = _predict_stgnn(model, test_snaps, edge_index, device, WEATHER_CLS_TARGETS)
    pred_df = _weather_pred_from_snapshots(test_df, graph, reg_pred, cls_pred)
    meta = {
        'fed_clients': client_groups,
        'framework': 'Flower FedAvg + centralized finetune',
        'num_rounds': num_rounds,
        'local_epochs': local_epochs,
        'finetune_epochs': finetune_epochs,
    }
    return model, pred_df, (sc_seq, sc_static), meta


def train_air_fed_stgnn(
    train_df, test_df,
    hidden=128, num_rounds=5, local_epochs=4, finetune_epochs=8,
    batch_size=32, device=None,
    graph_dir=GRAPH_AIR_DIR,
):
    import torch

    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    graph = load_graph(graph_dir)
    edge_index = _bidirectional_edge_index(graph['edge_index'])
    client_groups = build_fed_client_groups('air')
    client_masks = _client_node_masks(client_groups, graph['city_to_idx'], graph['num_nodes'])

    train_snaps, sc_seq, sc_static = _build_stgnn_snapshots(
        train_df, graph, AIR_SEQ_STEPS, AIR_STATIC, AIR_REG_TARGETS, fit_scaler=True,
    )
    test_snaps, _, _ = _build_stgnn_snapshots(
        test_df, graph, AIR_SEQ_STEPS, AIR_STATIC, AIR_REG_TARGETS,
        scaler_seq=sc_seq, scaler_static=sc_static,
    )

    def build_model(sw, sd):
        return _build_air_stgnn(sw, sd, hidden)()

    model = _federated_train(
        build_model, train_snaps, client_masks, edge_index, device,
        num_rounds, local_epochs, batch_size,
    )
    if finetune_epochs > 0:
        model = _centralized_finetune(
            model, train_snaps, edge_index, graph['num_nodes'], device,
            finetune_epochs, batch_size,
        )
    reg_pred = _predict_stgnn(model, test_snaps, edge_index, device)
    pred_df = _air_pred_from_snapshots(test_df, graph, reg_pred)
    meta = {
        'fed_clients': client_groups,
        'anchors': sorted(SPARSE_WEATHER_CITIES),
        'framework': 'Flower FedAvg + centralized finetune',
        'num_rounds': num_rounds,
        'local_epochs': local_epochs,
        'finetune_epochs': finetune_epochs,
    }
    return model, pred_df, (sc_seq, sc_static), meta


def save_models(weather_model=None, air_model=None, out_dir=None, weather_scalers=None, air_scalers=None):
    import joblib
    import torch

    out_dir = out_dir or os.path.join(os.path.dirname(__file__), '..', 'outputs', 'models')
    os.makedirs(out_dir, exist_ok=True)
    if weather_model is not None:
        torch.save(weather_model.state_dict(), os.path.join(out_dir, 'fed_stgnn_weather.pt'))
    if air_model is not None:
        torch.save(air_model.state_dict(), os.path.join(out_dir, 'fed_stgnn_air.pt'))
    if weather_scalers:
        joblib.dump(weather_scalers, os.path.join(out_dir, 'fed_stgnn_weather_scalers.pkl'))
    if air_scalers:
        joblib.dump(air_scalers, os.path.join(out_dir, 'fed_stgnn_air_scalers.pkl'))
