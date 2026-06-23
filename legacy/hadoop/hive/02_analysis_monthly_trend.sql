-- ==============================================================================
-- 分析任务 1：各城市月度气温变化趋势
-- 功能：按城市和月份聚合气象日级数据，生成月度趋势汇总表
-- 数据源：ods_weather_daily_city（ODS 城市日级气象表）
-- 输出表：ads_city_monthly_trend（ADS 应用层，ORC 格式）
-- 聚合指标：
--   - avg_max_temp / avg_min_temp / avg_temp：月平均最高/最低/平均气温
--   - rainy_days：月降雨天数（降水量 > 0 的天数）
--   - record_days：当月有效数据天数
-- 分组维度：city（城市） + year（年份） + month（月份）
-- 排序规则：按城市、年月升序排列
-- 执行方式：hive -f bigdata/hive/02_analysis_monthly_trend.sql
-- ==============================================================================
USE weather_dw;

-- 删除旧表后重建，保证每次执行结果一致
DROP TABLE IF EXISTS ads_city_monthly_trend;
CREATE TABLE ads_city_monthly_trend STORED AS ORC AS
SELECT
    city,                                                                          -- 城市名称
    CONCAT(CAST(year AS STRING), '-', LPAD(CAST(month AS STRING), 2, '0')) AS year_month,  -- 年月（如 2023-01）
    ROUND(AVG(max_temp), 2) AS avg_max_temp,                                       -- 月平均最高气温
    ROUND(AVG(min_temp), 2) AS avg_min_temp,                                       -- 月平均最低气温
    ROUND(AVG(avg_temp), 2) AS avg_temp,                                           -- 月平均气温
    ROUND(SUM(CASE WHEN total_precip_1h > 0 THEN 1 ELSE 0 END), 0) AS rainy_days, -- 月降雨天数
    COUNT(*) AS record_days                                                        -- 当月记录天数
FROM ods_weather_daily_city
WHERE city IS NOT NULL AND city != ''                                              -- 过滤空城市记录
GROUP BY city, year, month
ORDER BY city, year_month;

-- 预览前 10 行结果
SELECT * FROM ads_city_monthly_trend LIMIT 10;
