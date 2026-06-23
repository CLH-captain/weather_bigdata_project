-- ============================================
-- ODS 层：业务原始数据表（清洗结果 import_warehouse_daily.py 写入）
-- 实时快照表 realtime_weather 由 backend/routes/realtime.py 首次启动时自动创建
-- ============================================

CREATE TABLE IF NOT EXISTS weather_data (
    id INT PRIMARY KEY AUTO_INCREMENT,
    city VARCHAR(50) NOT NULL,
    date DATE NOT NULL,
    day_weather VARCHAR(20),
    night_weather VARCHAR(20),
    max_temp FLOAT,
    min_temp FLOAT,
    avg_temp FLOAT,
    humidity FLOAT,
    precipitation FLOAT,
    is_rainy TINYINT,
    wind_direction VARCHAR(20),
    wind_speed_ms FLOAT,
    wind_level VARCHAR(10),
    pressure_hpa FLOAT,
    obs_hours INT,
    station_count INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_city_date (city, date),
    INDEX idx_city (city),
    INDEX idx_date (date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS air_quality_data (
    id INT PRIMARY KEY AUTO_INCREMENT,
    city VARCHAR(50) NOT NULL,
    date DATE NOT NULL,
    aqi INT,
    air_quality VARCHAR(10),
    pm25 FLOAT,
    pm10 FLOAT,
    no2 FLOAT,
    so2 FLOAT,
    co FLOAT,
    o3 FLOAT,
    valid_hours INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_city_date (city, date),
    INDEX idx_city (city),
    INDEX idx_date (date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS industry_index (
    id INT PRIMARY KEY AUTO_INCREMENT,
    city VARCHAR(50) NOT NULL,
    date DATE NOT NULL,
    agriculture_index FLOAT,
    aviation_index FLOAT,
    disaster_risk_index FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_city_date (city, date),
    INDEX idx_city (city),
    INDEX idx_date (date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
