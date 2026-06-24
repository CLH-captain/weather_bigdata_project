"""ML 模块配置：双域（气象37城/空气42城）、7日预测、7+1 模型。"""
import os

ML_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(ML_DIR)
BACKEND_DIR = os.path.join(PROJECT_ROOT, 'backend')
OUTPUT_DIR = os.path.join(ML_DIR, 'outputs')

EDA_DIR = os.path.join(OUTPUT_DIR, 'eda')
GRAPH_WEATHER_DIR = os.path.join(OUTPUT_DIR, 'graph', 'weather')
GRAPH_AIR_DIR = os.path.join(OUTPUT_DIR, 'graph', 'air')
DATASET_DIR = os.path.join(OUTPUT_DIR, 'datasets')
MODEL_DIR = os.path.join(OUTPUT_DIR, 'models')

# 预测 horizon
FORECAST_HORIZON = 7
HISTORY_SHORT = 7
HISTORY_MID = 14
HISTORY_LONG = 21

# 时序划分
TEST_START_DATE = '2024-01-01'

# 图参数
GRAPH_K_NEIGHBORS = 5
GRAPH_MAX_DISTANCE_KM = 800

# 天气现象编码（day_weather）
WEATHER_TYPE_LABELS = ['晴', '多云', '阴', '小雨', '中雨', '大雨', '阵雨', '其他']

# 风向编码（8 方位 + 其他）
WIND_DIRECTION_LABELS = ['北', '东北', '东', '东南', '南', '西南', '西', '西北', '其他']

# 回归 / 分类预测目标
WEATHER_REG_TARGETS = [
    'max_temp', 'min_temp', 'precipitation', 'humidity', 'wind_speed_ms',
]
WEATHER_CLS_TARGETS = ['is_rainy', 'day_weather_code', 'wind_direction_code']
# 由降水量后处理得到，不参与回归训练
WEATHER_DERIVED_TARGETS = ['precip_prob']
WEATHER_ALL_TARGETS = WEATHER_REG_TARGETS + WEATHER_CLS_TARGETS + WEATHER_DERIVED_TARGETS

# ── 空气预测目标（42 城）──
AIR_REG_TARGETS = ['aqi', 'pm25', 'pm10', 'no2', 'so2', 'co', 'o3']

# ── 输入特征列 ──
WEATHER_INPUT_COLS = [
    'month_num', 'season_num', 'weekday_num',
    'max_temp_lag1', 'max_temp_lag2', 'max_temp_lag3',
    'min_temp_lag1', 'min_temp_lag2', 'min_temp_lag3',
    'humidity_lag1', 'precipitation_lag1',
    'avg_max_temp_7d', 'avg_min_temp_7d', 'avg_humidity_7d',
    'sum_precipitation_7d', 'rainy_ratio_7d',
    'wind_speed_lag1', 'avg_wind_speed_7d',
    'wind_direction_lag1',
    'neighbor_avg_max_temp', 'neighbor_avg_precip_7d',
]

AIR_INPUT_COLS = [
    'month_num', 'season_num', 'weekday_num',
    'aqi_lag1', 'aqi_lag2', 'aqi_lag3',
    'pm25_lag1', 'pm25_lag2', 'pm25_lag3',
    'pm10_lag1', 'o3_lag1',
    'avg_aqi_7d', 'avg_pm25_7d', 'avg_pm10_7d', 'avg_o3_7d',
    'neighbor_avg_aqi', 'neighbor_avg_pm25',
]

# 7+1 模型清单
MODEL_REGISTRY = [
    'LogisticRegression',
    'RandomForest',
    'DualGBR',
    'XGBoost',
    'LSTM',
    'GCN',
    'Fed_STGNN',  # 最终模型
]
