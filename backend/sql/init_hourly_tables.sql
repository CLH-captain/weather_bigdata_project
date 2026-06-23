-- 小时级事实表（Web 小时曲线）

CREATE TABLE IF NOT EXISTS weather_hourly (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50) NOT NULL,
    obs_time DATETIME NOT NULL,
    temp_c FLOAT,
    dew_point_c FLOAT,
    pressure_hpa FLOAT,
    precip_1h_mm FLOAT,
    wind_speed_ms FLOAT,
    wind_direction_cn VARCHAR(20),
    UNIQUE KEY uk_city_time (city, obs_time),
    INDEX idx_city_time (city, obs_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS air_hourly (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50) NOT NULL,
    obs_time DATETIME NOT NULL,
    aqi INT,
    air_quality VARCHAR(10),
    pm25 FLOAT,
    pm10 FLOAT,
    no2 FLOAT,
    so2 FLOAT,
    co FLOAT,
    o3 FLOAT,
    UNIQUE KEY uk_city_time (city, obs_time),
    INDEX idx_city_time (city, obs_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
