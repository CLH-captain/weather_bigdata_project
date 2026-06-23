# Crawler（可选）

从 [天气后报](https://www.tianqihoubao.com/) 爬取历史**日级**气象与 AQI 数据，写入本地 CSV 并可选同步 MySQL。

> 说明：网站「实时监测站点」页面（各监测点 AQI）与本爬虫无关；爬虫抓取的是**历史月度汇总表**。

## 目录

```
crawler/
├── main.py              # 交互式入口
├── config.json          # 城市列表与爬虫参数
├── utils/field_mapper.py # 页面解析 → DB 字段对齐
├── spiders/
├── scripts/             # update_latest.py、sync_crawler_mysql.py 等
└── data_output/         # 本地 CSV（git 忽略）
```

## 页面与字段

### 气象（`lishi/{city}/month/{YYYYMM}.html`）

| 网站列 | DB 字段 |
|--------|---------|
| 日期 | `date` |
| 天气状况 白天/夜间 | `day_weather`, `night_weather` |
| 最高/最低气温 | `max_temp`, `min_temp` |
| 风力风向（取白天段） | `wind_direction`, `wind_level` |

网站未提供、入库填 **0**：`avg_temp`, `humidity`, `precipitation`, `is_rainy`, `wind_speed_ms`, `pressure_hpa`, `obs_hours`, `station_count`

### 空气质量（`aqi/{city}-{YYYYMM}.html`）

| 网站列 | DB 字段 |
|--------|---------|
| 日期 | `date` |
| AQI指数 | `aqi` |
| 质量等级 | `air_quality` |
| 当天AQI排名 | （跳过，不入库） |
| PM2.5 ~ O3 | `pm25`, `pm10`, `no2`, `so2`, `co`, `o3` |

网站未提供、入库填 **0**：`valid_hours`

## 城市范围

爬虫与 `backend/utils/city_scope.py` 均对齐 **MySQL 入库 42 城**（已移除不在库内的乌鲁木齐）。

- **完整样本 / 少样本**：由库内 `weather_data` 日级条数是否低于 100 天动态判定，少样本城市仍会爬取。
- slug 对照见 `crawler/utils/city_codes.py`。

## 使用

当前数据截止（可在 `config.py` 调整 `WEATHER_DATA_LAST_DATE` / `AIR_DATA_LAST_DATE`）：
- **气象**：2025-08-24 → 续爬从 **2025-08-25** 起
- **空气**：2026-06-06 → 续爬从 **2026-06-07** 起

```powershell
cd crawler

# 推荐：自动从 MySQL 或 merged CSV 末次日期续爬
python scripts/update_latest.py --auto --weather   # 仅补气象缺口（约 10 个月）
python scripts/update_latest.py --auto --air       # 仅补空气缺口（约 1 周）
python scripts/update_latest.py --auto --all         # 两者都补

python main.py                              # 交互：单城/全城爬取 + 合并
python scripts/sync_crawler_mysql.py --all  # merged CSV → MySQL（备用）
```

数据库配置复用 `backend/.env`（`MYSQL_DATABASE=hadoop_project`）。

## 与主项目的关系

```
天气后报 → crawler → data_output CSV → sync_crawler_mysql → MySQL → 前端
```

Web 可视化主数据源来自 `data/warehouse` 加工链；crawler 用于补充或增量更新 `weather_data` / `air_quality_data` 表。
