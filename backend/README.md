# Backend

Flask + MySQL 气象灾害预警系统后端（素质拓展特色项目）。

## 目录结构

```
backend/
├── app.py              # 服务入口
├── config.py           # 配置（读取 .env）
├── routes/             # API 蓝图
├── models/             # ML 模型 (.pkl)
├── scripts/            # 数据清洗 / 导入 / 训练
└── sql/                # 建表脚本
```

## 配置（`.env`）

| 变量 | 说明 |
|------|------|
| `MYSQL_*` | 数据库连接（库名默认 `hadoop_project`） |
| `JWT_SECRET` | 登录 Token 签名 |
| `QWEATHER_ENABLED` | 是否启用和风天气（默认 `false`） |
| `QWEATHER_API_KEY` / `QWEATHER_API_HOST` | 和风天气 |
| `LLM_PROVIDER` | 智能问答引擎（`ollama` / `deepseek`） |
| `OLLAMA_*` | 本地模型参数 |
| `LLM_API_*` | 云端模型 API（OpenAI 兼容） |
| `FLASK_DEBUG` | 开发模式 |

## 启动

```powershell
# 项目根目录
.\.venv\Scripts\activate
cd backend
python app.py
```

## 数据库（新库按顺序执行 sql/）

1. `init_data.sql` — 日级 ODS
2. `init_ads_tables.sql` — ADS / 预测
3. `init_users_table.sql` — 用户
4. `init_hourly_tables.sql` — 小时表

已有库：导入脚本会通过 `db_schema.py` 自动补列。

## 数据流水线

```powershell
python backend/scripts/clean_overlap_data.py              # 可选：重新清洗 warehouse
python backend/scripts/import_warehouse_daily.py          # 日级 → MySQL
python backend/scripts/import_warehouse_hourly.py --weather # 小时级
python backend/scripts/seed_derived_data.py               # 行业指数
python backend/scripts/import_bigdata_exports.py          # Hive/Spark ADS
python backend/scripts/rebuild_features.py
python backend/scripts/retrain_model.py
python backend/scripts/generate_forecasts.py
```

## API

| 前缀 | 说明 |
|------|------|
| `/api/auth` | 注册 / 登录 |
| `/api/data` | 图表、查询、概览 |
| `/api/forecast` | 3/7 日温度预测、模型元信息 |
| `/api/realtime` | 实时天气快照（和风 API） |
| `/api/ai` | 智能问答（Ollama / 云端 LLM） |
| `/api/health` | 健康检查 |

## scripts/ 说明

| 脚本 | 用途 |
|------|------|
| `clean_overlap_data.py` | warehouse → clean/overlap CSV |
| `finalize_clean_overlap.py` | 单独补全 overlap（通常由 clean 自动调用） |
| `import_warehouse_daily.py` | 日级入库 |
| `import_warehouse_hourly.py` | 小时入库 |
| `import_bigdata_exports.py` | 分析 CSV（data/hive_export、spark_export）→ ads_* |
| `seed_derived_data.py` | industry_index |
| `rebuild_features.py` / `retrain_model.py` / `generate_forecasts.py` | 预测链路 |
