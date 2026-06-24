"""构建城市空间图：基于地理距离的 K 近邻邻接。"""
import json
import math
import os

import numpy as np

from ml.config import GRAPH_K_NEIGHBORS, GRAPH_MAX_DISTANCE_KM, GRAPH_WEATHER_DIR
from ml.data.city_coords import CITY_COORDS


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def build_city_graph(cities=None, k=GRAPH_K_NEIGHBORS, max_dist_km=GRAPH_MAX_DISTANCE_KM):
    """
    返回:
      city_to_idx: dict
      idx_to_city: list
      edge_index: np.ndarray shape (2, E) — PyG 格式
      adj_list: dict[int, list[int]]
      distances: list of (i, j, km)
    """
    cities = sorted(cities or CITY_COORDS.keys())
    missing = [c for c in cities if c not in CITY_COORDS]
    if missing:
        raise ValueError(f'缺少坐标: {missing}')

    city_to_idx = {c: i for i, c in enumerate(cities)}
    n = len(cities)
    dist_matrix = np.full((n, n), np.inf)

    for i, c1 in enumerate(cities):
        lat1, lon1 = CITY_COORDS[c1]
        for j, c2 in enumerate(cities):
            if i == j:
                continue
            lat2, lon2 = CITY_COORDS[c2]
            dist_matrix[i, j] = haversine_km(lat1, lon1, lat2, lon2)

    edges = []
    edge_distances = []
    adj_list = {i: [] for i in range(n)}

    for i in range(n):
        neighbors = []
        for j in range(n):
            if i == j:
                continue
            d = dist_matrix[i, j]
            if d <= max_dist_km:
                neighbors.append((j, d))
        neighbors.sort(key=lambda x: x[1])
        for j, d in neighbors[:k]:
            edges.append((i, j))
            edge_distances.append({'source': cities[i], 'target': cities[j], 'distance_km': round(d, 1)})
            adj_list[i].append(j)

    edge_index = np.array(edges, dtype=np.int64).T if edges else np.zeros((2, 0), dtype=np.int64)

    return {
        'cities': cities,
        'city_to_idx': city_to_idx,
        'idx_to_city': cities,
        'edge_index': edge_index,
        'adj_list': adj_list,
        'edge_distances': edge_distances,
        'num_nodes': n,
        'num_edges': len(edges),
        'k_neighbors': k,
        'max_distance_km': max_dist_km,
    }


def save_graph(graph, out_dir):
    os.makedirs(out_dir, exist_ok=True)

    np.save(os.path.join(out_dir, 'edge_index.npy'), graph['edge_index'])

    meta = {
        'cities': graph['cities'],
        'city_to_idx': graph['city_to_idx'],
        'num_nodes': graph['num_nodes'],
        'num_edges': graph['num_edges'],
        'k_neighbors': graph['k_neighbors'],
        'max_distance_km': graph['max_distance_km'],
        'edge_distances': graph['edge_distances'],
    }
    with open(os.path.join(out_dir, 'graph_meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    return meta


def load_graph(graph_dir):
    edge_index = np.load(os.path.join(graph_dir, 'edge_index.npy'))
    with open(os.path.join(graph_dir, 'graph_meta.json'), encoding='utf-8') as f:
        meta = json.load(f)
    meta['edge_index'] = edge_index
    # 重建 adj_list
    n = meta['num_nodes']
    adj_list = {i: [] for i in range(n)}
    for src, dst in edge_index.T:
        adj_list[int(src)].append(int(dst))
    meta['adj_list'] = adj_list
    meta['idx_to_city'] = meta['cities']
    return meta
