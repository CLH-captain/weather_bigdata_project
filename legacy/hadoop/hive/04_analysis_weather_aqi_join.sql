-- ==============================================================================
-- 分析任务 3：天气条件与空气质量关联分析
-- 功能：通过城市日级 JOIN 将气象数据与空气质量数据关联，按天气分组聚合分析 AQI 特征
-- 执行分为两步：
--   步骤 A：INNER JOIN 生成天气-AQI 宽表（dwd_weather_aqi_join）
--   步骤 B：按天气分组聚合得到关联分析结果（ads_weather_aqi_corr）
-- ==============================================================================
-- 天气分组定义：
--   rainy：当天有降水（总降水量 > 0mm）
--   hot：  高温天气（最高温 >= 30℃）
--   cold： 寒冷天气（最高温 <= 5℃）
--   mild： 温和天气（其他情况）
-- 执行方式：hive -f bigdata/hive/04_analysis_weather_aqi_join.sql
-- ==============================================================================
USE weather_dw;

-- ---------------------------------------------------------------------------
-- 步骤 A：气象 + 空气质量日级 JOIN 宽表
-- JOIN 键：city（城市） + data_date（日期）
-- INNER JOIN：仅保留气象和空气质量都有数据的城市-日期记录
-- 输出表：dwd_weather_aqi_join（DWD 层中间宽表，ORC 格式）
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS dwd_weather_aqi_join;
CREATE TABLE dwd_weather_aqi_join STORED AS ORC AS
SELECT
    w.city,                                                              -- 城市名称
    CAST(w.data_date AS DATE) AS dt,                                     -- 日期
    w.season,                                                            -- 季节
    w.max_temp,                                                          -- 最高气温
    w.min_temp,                                                          -- 最低气温
    CASE WHEN w.total_precip_1h > 0 THEN 1 ELSE 0 END AS is_rainy,      -- 是否降雨（降水量 > 0）
    a.aqi_mean AS aqi,                                                   -- 日均 AQI
    a.pm25_mean AS pm25,                                                 -- 日均 PM2.5
    a.pm10_mean AS pm10,                                                 -- 日均 PM10
    a.aqi_max                                                            -- 日最大 AQI
FROM ods_weather_daily_city w
INNER JOIN ods_air_daily a
    ON w.city = a.city AND w.data_date = a.data_date;                   -- 城市+日期关联

-- ---------------------------------------------------------------------------
-- 步骤 B：按天气分组聚合分析
-- 分组维度：city（城市） + season（季节） + weather_group（天气分组）
-- 聚合指标：样本数、平均 AQI、平均 PM2.5、平均最高气温
-- 过滤条件：剔除 AQI 为空的记录
-- 天气分组逻辑：
--   最高温 >= 30℃ → hot（高温）
--   最高温 <= 5℃  → cold（寒冷）
--   有降水         → rainy（降雨）
--   其他           → mild（温和）
-- 优先级说明：is_rainy 优先判断（即使高温天降雨也归为 rainy）
-- 输出表：ads_weather_aqi_corr（ADS 应用层，ORC 格式）
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS ads_weather_aqi_corr;
CREATE TABLE ads_weather_aqi_corr STORED AS ORC AS
SELECT
    city,                                                                -- 城市
    season,                                                              -- 季节
    CASE
        WHEN is_rainy = 1 THEN 'rainy'                                   -- 降雨天
        WHEN max_temp >= 30 THEN 'hot'                                   -- 高温天
        WHEN max_temp <= 5 THEN 'cold'                                   -- 寒冷天
        ELSE 'mild'                                                      -- 温和天
    END AS weather_group,                                                -- 天气分组标签
    COUNT(*) AS sample_days,                                             -- 样本天数
    ROUND(AVG(aqi), 2) AS avg_aqi,                                       -- 平均 AQI
    ROUND(AVG(pm25), 2) AS avg_pm25,                                     -- 平均 PM2.5
    ROUND(AVG(max_temp), 2) AS avg_max_temp                              -- 平均最高气温
FROM dwd_weather_aqi_join
WHERE aqi IS NOT NULL                                                    -- 过滤 AQI 缺失记录
GROUP BY city, season,
    CASE                                                                 -- GROUP BY 需重复 CASE 表达式
        WHEN is_rainy = 1 THEN 'rainy'
        WHEN max_temp >= 30 THEN 'hot'
        WHEN max_temp <= 5 THEN 'cold'
        ELSE 'mild'
    END
ORDER BY city, season, weather_group;

-- 预览前 10 行
SELECT * FROM ads_weather_aqi_corr LIMIT 10;
