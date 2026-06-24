# 基于时空图神经网络与联邦学习的气象灾害预警系统

素质拓展特色项目 · 在原有气象大数据 Web 平台基础上，升级引入 **时空图神经网络（ST-GNN）** 与 **联邦学习** 的灾害预警能力。

## 项目结构

```
├── backend/            # Flask API、特征工程、ML 模型
├── frontend/           # Vue 3 + ECharts 可视化
├── data/               # 本地数据仓库（42 城交集清洗数据 + 分析导出）
├── crawler/            # 可选：历史数据增量爬虫
├── scripts/            # 环境初始化（setup_venv / check_env）
├── docs/               # 课程文档与报告
│   └── assignment/     # 评分标准、任务书
├── legacy/             # 旧 Hadoop 期末作业归档（仅供参考）
│   ├── hadoop/         # HDFS / Hive / Spark VM 流水线
│   └── docs/           # 旧版开发/操作说明书
└── requirements.txt    # Python 统一依赖（根目录 .venv）
```

## 技术栈（当前基线）

| 层级 | 技术 |
|------|------|
| 数据源 | `data/warehouse`（清洗后 42 城交集） |
| 在线库 | MySQL（日级 + 小时级 + ADS + 预测） |
| 服务 | Flask REST API |
| 前端 | Vue 3 + Vite + ECharts |
| 待升级 | ST-GNN 灾害预警模型、联邦学习训练框架 |

## 快速开始

### 1. 环境

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_venv.ps1
powershell -ExecutionPolicy Bypass -File scripts/check_env.ps1
```

### 2. 配置 MySQL

```powershell
cd backend
copy .env.example .env   # 填写 MYSQL_PASSWORD、JWT_SECRET
```

```sql
CREATE DATABASE hadoop_project DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

依次执行 `backend/sql/`：

1. `init_data.sql` — 日级 ODS 表
2. `init_ads_tables.sql` — ADS / 预测表
3. `init_users_table.sql` — 用户表
4. `init_hourly_tables.sql` — 小时表

### 3. 数据入库

```powershell
# 项目根目录，已激活 .venv
python backend/scripts/import_warehouse_daily.py
python backend/scripts/import_warehouse_hourly.py --weather   # 可选
python backend/scripts/seed_derived_data.py
python backend/scripts/import_bigdata_exports.py              # 分析结果 → ads_* 表
python backend/scripts/rebuild_features.py
python backend/scripts/retrain_model.py
python backend/scripts/generate_forecasts.py
```

若需从 warehouse 重新清洗 CSV：

```powershell
python backend/scripts/clean_overlap_data.py
```

### 4. 启动服务

```powershell
cd backend && python app.py
# 新终端
cd frontend && npm install && npm run dev
```

- 前端：http://localhost:5173
- 后端：http://127.0.0.1:5000

## 数据流

```
Quotsoft 原始数据 → data/warehouse/dwd
        ↓ clean_overlap_data.py
   clean/overlap（42 城 CSV）
        ↓ import_warehouse_*.py
      MySQL → Flask API → Vue 可视化

data/hive_export + spark_export → import_bigdata_exports.py → ads_* 表
```

## 子模块文档

| 模块 | 说明 |
|------|------|
| [backend/README.md](backend/README.md) | API、脚本、数据库 |
| [frontend/README.md](frontend/README.md) | 页面路由 |
| [crawler/README.md](crawler/README.md) | 可选爬虫 |
| [docs/README.md](docs/README.md) | 课程文档索引 |
| [legacy/README.md](legacy/README.md) | 旧 Hadoop 流水线归档说明 |

## 升级路线（素质拓展特色项目）

对照 `docs/assignment/《素质拓展特色项目》课程设计评分标准.docx`：

1. **数据准备与探索** — 完善 42 城时空序列数据集与 EDA
2. **特征工程** — 图结构构建（城市邻接/气象关联）、时序特征
3. **模型对比** — ≥4 种模型（含 ST-GNN 与联邦学习方案）
4. **模型融合与优化** — 集成学习 / 超参优化
5. **系统与报告** — Web 预警展示 + 课程设计报告

### ML 流水线（气象 37 城 + 空气 42 城 + 7+1 模型）

```powershell
python ml/run_pipeline.py
python ml/run_pipeline.py --skip-build --max-train-rows 50000   # 加速训练
```

详见 [ml/README.md](ml/README.md)。

## 项目状态

- ✅ 数据仓库、MySQL 入库、Web 可视化平台（继承自 Hadoop 期末作业）
- ✅ 项目目录已整理，Hadoop VM 流水线归档至 `legacy/hadoop/`
- ✅ 品牌/UI 更新为「智域天图」
- ✅ ML 第一阶段：EDA + 图构建 + LR/RF 基线（见 `ml/`）
- 🔲 ST-GNN 灾害预警模型（待开发）
- 🔲 联邦学习训练框架（待开发）
- 🔲 课程设计报告（待编写）
