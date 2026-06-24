# ML 实验模块（智域天图 · 素质拓展特色项目）

## 任务范式

**先预测，后预警**：

1. **气象（37 城）**：未来 7 日最高温/最低温、降水量、降水概率、天气现象、风力等
2. **空气（42 城）**：未来 7 日 AQI、PM2.5、PM10、NO₂、SO₂、CO、O₃
3. **灾害预警**：将预测结果输入 `warning_rules` 规则引擎，推导灾害等级

## 城市范围

| 域 | 城市数 | 说明 |
|----|--------|------|
| 气象 | **37** | 剔除稀疏城：盐城、包头、兰州、南通、温州 |
| 空气 | **42** | 全集，含上述 5 城 |

## 7+1 模型

| # | 模型 | 说明 |
|---|------|------|
| 1 | LogisticRegression | Ridge 回归 + LR 分类 |
| 2 | RandomForest | 表格强基线 |
| 3 | DualGBR | 继承旧项目 GBR，扩展多气象目标 + 降水概率后处理 |
| 4 | XGBoost | 梯度提升 |
| 5 | LSTM | GRU 2-layer 时序（**训练用 clh GPU 环境**，见下方） |
| 6 | GCN/GraphSAGE | **GraphSAGE 2-layer**（PyG，**clh GPU 训练**） |
| 7 | **Fed_STGNN** | **GRU+GraphSAGE + FedAvg + 中心微调**（10 轮 × 4 local + 8 finetune） |

## Python 环境说明

本项目采用**双环境**策略：

| 用途 | 环境 | 解释器 | PyTorch |
|------|------|--------|---------|
| 后端 / 爬虫 / 表格模型 | 项目 `.venv` | `.\.venv\Scripts\python.exe` | CPU 版（轻量，清华源安装） |
| **深度学习训练**（LSTM / GCN / Fed_STGNN） | Conda **`clh`** | `D:\Anaconda\envs\clh\python.exe` | GPU 版（CUDA 12.4，RTX 4070） |

```powershell
# 表格模型 + 流水线（.venv）
python ml/run_pipeline.py

# 深度学习训练（clh，GPU）
conda activate clh
python ml/run_lstm.py --epochs 20
python ml/run_gcn.py --epochs 20
python ml/run_fed_stgnn.py --rounds 10 --local-epochs 4 --finetune-epochs 8
# Fed 分步跑（避免 GPU 长时间连续训练被中断）：
python ml/run_fed_stgnn.py --weather-only --rounds 10 --local-epochs 4 --finetune-epochs 8
python ml/run_fed_stgnn.py --air-only    --rounds 10 --local-epochs 4 --finetune-epochs 8
# 进度与预测缓存：ml/outputs/models/fed_stgnn_progress.json
# 或直接： D:\Anaconda\envs\clh\python.exe ml/run_gcn.py
```

`.venv` 保留 CPU 版 torch 是为避免下载 2.4GB CUDA 包；**训练脚本会自动检测 CUDA**，在 `clh` 中运行即可走 GPU。

**clh 额外依赖**（GraphSAGE 训练，已安装可跳过）：

```powershell
conda activate clh
pip install torch_geometric -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install pyg_lib torch_scatter torch_sparse -f https://data.pyg.org/whl/torch-2.5.0+cu124.html
pip install flwr -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 应用接入（Web API）

Fed_STGNN 预测结果通过 CSV 缓存供后端加载（无需在 `.venv` 安装 PyTorch）：

| API | 说明 |
|-----|------|
| `GET /api/data/warnings?mode=forecast` | 预测 → `warning_rules` → 未来预警列表 |
| `GET /api/forecast/7d?model=fed_stgnn&city=上海` | Fed_STGNN 7 日预报条 |
| `GET /api/forecast/stgnn/meta` | 模型缓存元数据 |
| `GET /api/health` | 含 `fed_stgnn: true/false` |

前端：`Warnings.vue` 未来预测预警、`Dashboard.vue` / `Prediction.vue` 7 日预报已切换为 Fed_STGNN。

重新训练后刷新缓存：运行 `ml/run_fed_stgnn.py`（会更新 `fed_stgnn_*_pred.csv`），重启后端即可。

## 一键运行

```powershell
python ml/run_pipeline.py
python ml/run_pipeline.py --build-only   # 只构建数据集
```

## 输出

```
ml/outputs/
├── eda/                    # 分域 EDA
├── graph/weather/          # 37 节点图
├── graph/air/              # 42 节点图
├── datasets/
│   ├── weather_forecast_h7.csv
│   └── air_forecast_h7.csv
└── models/
    └── all_models_comparison.json
```
