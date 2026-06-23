-- ==============================================================================
-- 步骤 01：ODS / DWD 建表
-- 功能：创建数据仓库的 ODS（操作数据层）和 DWD（数据仓库明细层）全部表
-- 架构说明：
--   本项目采用分层数仓架构：
--     ODS 层：外部表，直接映射 HDFS 上的 CSV 源文件，不复制数据
--     DWD 层：ORC 格式物化表，经过清洗和转换，供分析任务使用
-- 执行方式：hive -hiveconf hdfs_user=你的用户名 -f bigdata/hive/01_create_ods.sql
-- 注意事项：
--   - 所有 ODS 表使用 STORED AS TEXTFILE + ROW FORMAT DELIMITED
--   - skip.header.line.count='1' 跳过 CSV 第一行的列名标题
--   - DWD 表使用 STORED AS ORC 实现列式存储和压缩
--   - dwd_weather_detail 中通过 CASE WHEN 判定灾害类型和灾害标志位
-- ==============================================================================

USE weather_dw;

-- ==========================================================================
-- ODS 层：6 张外部表，直接映射 HDFS CSV 文件
-- ==========================================================================

-- ========== 气象：小时级（每小时一条记录，含温度/气压/风速/降水等） ==========
DROP TABLE IF EXISTS ods_weather_hourly;
CREATE EXTERNAL TABLE ods_weather_hourly (
    station_key         STRING,       -- 站点唯一键
    station_usaf        STRING,       -- USAF 站点编号
    station_wban        STRING,       -- WBAN 站点编号
    station_name        STRING,       -- 站点名称
    country             STRING,       -- 国家
    city_cn             STRING,       -- 中文城市名
    datetime            STRING,       -- 完整日期时间
    data_date           STRING,       -- 日期（YYYY-MM-DD）
    hour                INT,          -- 小时（0-23）
    year                INT,          -- 年份
    month               INT,          -- 月份
    season              STRING,       -- 季节（春/夏/秋/冬）
    temp_c              DOUBLE,       -- 气温（℃）
    dew_point_c         DOUBLE,       -- 露点温度（℃）
    pressure_hpa        DOUBLE,       -- 气压（hPa）
    wind_direction_deg  DOUBLE,       -- 风向角度（0-360）
    wind_direction_cn   STRING,       -- 风向中文描述
    wind_speed_ms       DOUBLE,       -- 风速（m/s）
    wind_level          STRING,       -- 风力等级
    sky_code            DOUBLE,       -- 天空状态编码
    precip_1h_mm        DOUBLE,       -- 1小时降水量（mm）
    precip_6h_mm        DOUBLE,       -- 6小时降水量（mm）
    data_source         STRING        -- 数据来源
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','  -- CSV 逗号分隔
STORED AS TEXTFILE
LOCATION '/user/${hiveconf:hdfs_user}/weather/dwd/weather/hourly'
TBLPROPERTIES ('skip.header.line.count'='1');  -- 跳过第一行列名

-- ========== 气象：站点日级（按站点聚合的日统计值） ==========
DROP TABLE IF EXISTS ods_weather_daily_station;
CREATE EXTERNAL TABLE ods_weather_daily_station (
    station_key      STRING,
    station_name     STRING,
    country          STRING,
    city_cn          STRING,
    data_date        STRING,
    year             INT,
    month            INT,
    season           STRING,
    max_temp         DOUBLE,        -- 日最高气温
    min_temp         DOUBLE,        -- 日最低气温
    avg_temp         DOUBLE,        -- 日平均气温
    avg_dew_point    DOUBLE,        -- 日均露点温度
    avg_pressure     DOUBLE,        -- 日均气压
    total_precip_1h  DOUBLE,        -- 日总降水量（1小时累计）
    avg_wind_speed   DOUBLE,        -- 日均风速
    wind_direction_deg DOUBLE,      -- 日平均风向角度
    sky_code         DOUBLE,        -- 天空状态编码
    obs_hours        INT,           -- 有效观测小时数
    temp_range       DOUBLE,        -- 日温差（max_temp - min_temp）
    wind_direction_cn STRING,       -- 风向中文描述
    wind_level       STRING,        -- 风力等级
    day_weather      STRING         -- 日天气描述（晴/阴/雨等）
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/${hiveconf:hdfs_user}/weather/dwd/weather/daily_station'
TBLPROPERTIES ('skip.header.line.count'='1');

-- ========== 气象：城市日级（按城市聚合的日统计值） ==========
DROP TABLE IF EXISTS ods_weather_daily_city;
CREATE EXTERNAL TABLE ods_weather_daily_city (
    data_date        STRING,
    year             INT,
    month            INT,
    season           STRING,
    max_temp         DOUBLE,        -- 城市日最高气温
    min_temp         DOUBLE,        -- 城市日最低气温
    avg_temp         DOUBLE,        -- 城市日平均气温
    total_precip_1h  DOUBLE,        -- 城市日总降水量
    avg_wind_speed   DOUBLE,        -- 城市日均风速
    obs_hours        INT,           -- 有效观测小时数
    station_count    INT,           -- 该城市纳入统计的站点数
    city             STRING         -- 城市名称
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/${hiveconf:hdfs_user}/weather/dwd/weather/daily_city'
TBLPROPERTIES ('skip.header.line.count'='1');

-- ========== 空气质量：小时级 ==========
DROP TABLE IF EXISTS ods_air_hourly;
CREATE EXTERNAL TABLE ods_air_hourly (
    city         STRING,           -- 城市名称
    data_date    STRING,           -- 日期
    hour         INT,              -- 小时
    datetime     STRING,           -- 完整日期时间
    year         INT,              -- 年份
    month        INT,              -- 月份
    season       STRING,           -- 季节
    aqi          INT,              -- AQI 指数
    aqi_level    STRING,           -- AQI 等级（优/良/轻度污染/中度污染/重度污染/严重污染）
    pm25         DOUBLE,           -- PM2.5（μg/m³）
    pm10         DOUBLE,           -- PM10（μg/m³）
    pm25_24h     DOUBLE,           -- PM2.5 24小时滑动均值
    data_source  STRING            -- 数据来源
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/${hiveconf:hdfs_user}/weather/dwd/air/hourly'
TBLPROPERTIES ('skip.header.line.count'='1');

-- ========== 空气质量：日级（按城市聚合的日统计值） ==========
DROP TABLE IF EXISTS ods_air_daily;
CREATE EXTERNAL TABLE ods_air_daily (
    city            STRING,        -- 城市名称
    data_date       STRING,        -- 日期
    year            INT,           -- 年份
    month           INT,           -- 月份
    season          STRING,        -- 季节
    aqi_mean        DOUBLE,        -- 日均 AQI
    aqi_max         INT,           -- 日最大 AQI
    aqi_min         INT,           -- 日最小 AQI
    pm25_mean       DOUBLE,        -- 日均 PM2.5
    pm25_max        DOUBLE,        -- 日最大 PM2.5
    pm10_mean       DOUBLE,        -- 日均 PM10
    pm10_max        DOUBLE,        -- 日最大 PM10
    pm25_24h_mean   DOUBLE,        -- PM2.5 24小时均值
    valid_hours     INT,           -- 有效数据小时数
    data_source     STRING         -- 数据来源
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/${hiveconf:hdfs_user}/weather/dwd/air/daily'
TBLPROPERTIES ('skip.header.line.count'='1');

-- ========== 维表：气象站点信息 ==========
DROP TABLE IF EXISTS dim_station;
CREATE EXTERNAL TABLE dim_station (
    station_key  STRING,           -- 站点唯一键
    station_usaf STRING,           -- USAF 编号
    station_wban STRING,           -- WBAN 编号
    station_name STRING,           -- 站点名称
    country      STRING,           -- 国家
    icao         STRING,           -- ICAO 机场代码
    lat          DOUBLE,           -- 纬度
    lon          DOUBLE,           -- 经度
    elev_m       DOUBLE,           -- 海拔（米）
    city_cn      STRING,           -- 中文城市名
    begin_date   STRING,           -- 站点观测起始日期
    end_date     STRING,           -- 站点观测结束日期
    data_source  STRING            -- 数据来源
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/${hiveconf:hdfs_user}/weather/dim/station'
TBLPROPERTIES ('skip.header.line.count'='1');

-- ==========================================================================
-- DWD 层：2 张物化明细表（ORC 压缩格式，供分析 SQL 直接使用）
-- ==========================================================================

-- DWD-1：天气明细表（含灾害类型判定和灾害标志位）
-- 说明：从站点日级数据中提取城市维度，通过 CASE WHEN 逻辑判定灾害类型
-- 灾害分类逻辑：
--   - 极端低温：日最低温 <= -20℃
--   - 极端高温：日最高温 >= 40℃
--   - 暴雨/大雨/雷/冰雹/暴雪/大雾/霾/沙尘：从 day_weather 字段正则匹配
--   - 强降雨：日总降水量 >= 10mm
--   - is_rainy：降水量 > 0 或天气描述含"雨"（用于后续分析中判定雨天）
DROP TABLE IF EXISTS dwd_weather_detail;
CREATE TABLE dwd_weather_detail STORED AS ORC AS
SELECT
    city_cn AS city,                                                             -- 城市名称
    CAST(data_date AS DATE) AS dt,                                               -- 日期（转为 DATE 类型）
    year,
    month,
    season,
    day_weather,                                                                 -- 日天气描述
    day_weather AS night_weather,                                                -- 夜间天气（复用日天气）
    max_temp,                                                                    -- 最高气温
    min_temp,                                                                    -- 最低气温
    avg_temp,                                                                    -- 平均气温
    temp_range AS temp_diff,                                                     -- 温差
    wind_direction_cn AS wind_direction,                                         -- 风向
    wind_level,                                                                  -- 风力等级
    CASE WHEN total_precip_1h > 0 OR day_weather LIKE '%雨%' THEN 1 ELSE 0 END AS is_rainy,  -- 是否下雨
    -- 灾害类型判定（按优先级：极端低温 > 极端高温 > 气象灾害关键词 > 强降雨）
    CASE
        WHEN min_temp <= -20 THEN '极端低温'
        WHEN max_temp >= 40 THEN '极端高温'
        WHEN day_weather RLIKE '暴雨|大雨|雷|冰雹|暴雪|大雾|霾|沙尘' THEN day_weather
        WHEN total_precip_1h >= 10 THEN '强降雨'
        ELSE NULL
    END AS disaster_type,
    -- 灾害标志位（任何灾害条件满足即为 1）
    CASE
        WHEN min_temp <= -20 OR max_temp >= 40
            OR day_weather RLIKE '暴雨|大雨|雷|冰雹|暴雪|大雾|霾|沙尘'
            OR total_precip_1h >= 10 THEN 1
        ELSE 0
    END AS is_disaster
FROM ods_weather_daily_station
WHERE city_cn IS NOT NULL AND city_cn != '' AND data_date IS NOT NULL;           -- 过滤空值

-- DWD-2：空气质量明细表
DROP TABLE IF EXISTS dwd_air_detail;
CREATE TABLE dwd_air_detail STORED AS ORC AS
SELECT
    city,
    CAST(data_date AS DATE) AS dt,                                               -- 日期
    year,
    month,
    season,
    CAST(aqi_mean AS INT) AS aqi,                                                -- 日均 AQI（转整数）
    pm25_mean AS pm25,                                                           -- 日均 PM2.5
    pm10_mean AS pm10,                                                           -- 日均 PM10
    aqi_max,                                                                     -- 日最大 AQI
    valid_hours                                                                  -- 有效观测小时数
FROM ods_air_daily
WHERE city IS NOT NULL AND data_date IS NOT NULL;                                -- 过滤空值
