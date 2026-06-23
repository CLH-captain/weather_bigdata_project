-- ============================================
-- ADS 层：Hive/Spark 分析结果 + ML 表
-- ============================================

CREATE TABLE IF NOT EXISTS ads_weather_forecast_7d (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50),
    base_date DATE,
    target_date DATE,
    day_offset INT,
    pred_max_temp FLOAT,
    pred_min_temp FLOAT,
    pred_avg_temp FLOAT,
    risk_level VARCHAR(10),
    warning_type VARCHAR(50),
    model_name VARCHAR(50),
    model_version VARCHAR(20),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ads_weather_train_features (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50),
    feature_date DATE,
    month_num INT,
    season_num INT,
    weekday_num INT,
    max_temp_lag1 FLOAT,
    max_temp_lag2 FLOAT,
    max_temp_lag3 FLOAT,
    min_temp_lag1 FLOAT,
    min_temp_lag2 FLOAT,
    min_temp_lag3 FLOAT,
    avg_max_temp_7d FLOAT,
    avg_min_temp_7d FLOAT,
    avg_humidity_7d FLOAT,
    sum_precipitation_7d FLOAT,
    avg_aqi_7d FLOAT,
    target_max_temp FLOAT,
    target_min_temp FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Hive 分析任务 1：月度气温趋势
CREATE TABLE IF NOT EXISTS ads_city_monthly_trend (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50),
    stat_month VARCHAR(10) COMMENT '年月，如 2016-01（避免 YEAR_MONTH 保留字）',
    avg_max_temp FLOAT,
    avg_min_temp FLOAT,
    avg_temp FLOAT,
    rainy_days INT,
    record_days INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_city_month (city, stat_month)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Hive 分析任务 2：灾害天气规律
CREATE TABLE IF NOT EXISTS ads_disaster_pattern (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50),
    season VARCHAR(10),
    disaster_type VARCHAR(30),
    disaster_days INT,
    avg_max_temp FLOAT,
    avg_min_temp FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Hive 分析任务 3：天气-空气质量关联
CREATE TABLE IF NOT EXISTS ads_weather_aqi_corr (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50),
    season VARCHAR(10),
    weather_group VARCHAR(20),
    sample_days INT,
    avg_aqi FLOAT,
    avg_pm25 FLOAT,
    avg_max_temp FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Spark 任务 1：极端天气事件
CREATE TABLE IF NOT EXISTS ads_extreme_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50),
    event_date DATE,
    day_weather VARCHAR(20),
    max_temp FLOAT,
    min_temp FLOAT,
    rolling_7d_avg_max FLOAT,
    rolling_7d_avg_min FLOAT,
    p95_max_temp FLOAT,
    is_extreme_heat TINYINT,
    is_extreme_disaster TINYINT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
