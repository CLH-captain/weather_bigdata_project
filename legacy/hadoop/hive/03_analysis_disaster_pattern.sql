-- ==============================================================================
-- 分析任务 2：气象灾害日发生规律分析
-- 功能：统计各城市在不同季节的灾害日分布规律，识别高频灾害类型及对应温区
-- 数据源：dwd_weather_detail（DWD 天气明细表，已标记灾害类型）
-- 输出表：ads_disaster_pattern（ADS 应用层，ORC 格式）
-- 分析维度：city（城市） + season（季节） + disaster_type（灾害类型）
-- 聚合指标：
--   - disaster_days：该灾害类型在指定城市/季节的发生天数
--   - avg_max_temp / avg_min_temp：灾害日对应的平均最高/最低气温
-- 过滤条件：
--   - 仅统计已标记为灾害日（is_disaster = 1）且灾害类型非空的记录
--   - HAVING COUNT(*) >= 2 过滤掉仅出现 1 次的偶发灾害组合，保证统计显著性
-- 排序规则：按灾害发生天数降序，便于快速定位高频灾害
-- 灾害类型定义（来自 dwd_weather_detail 建表时 CASE WHEN 逻辑）：
--   - 极端低温：最低温 <= -20℃
--   - 极端高温：最高温 >= 40℃
--   - 暴雨/大雨/雷/冰雹/暴雪/大雾/霾/沙尘：从天气描述字段匹配
--   - 强降雨：降水量 >= 10mm
-- 执行方式：hive -f bigdata/hive/03_analysis_disaster_pattern.sql
-- ==============================================================================
USE weather_dw;

-- 删除旧表后重建
DROP TABLE IF EXISTS ads_disaster_pattern;
CREATE TABLE ads_disaster_pattern
STORED AS ORC
AS
SELECT
    city,                                                    -- 城市
    season,                                                  -- 季节
    disaster_type,                                           -- 灾害类型
    COUNT(*) AS disaster_days,                               -- 灾害发生天数
    ROUND(AVG(max_temp), 2) AS avg_max_temp,                 -- 灾害日平均最高气温
    ROUND(AVG(min_temp), 2) AS avg_min_temp                  -- 灾害日平均最低气温
FROM dwd_weather_detail
WHERE is_disaster = 1 AND disaster_type IS NOT NULL          -- 仅分析已标记的灾害记录
GROUP BY city, season, disaster_type
HAVING COUNT(*) >= 2                                         -- 过滤仅出现 1 次的偶发事件
ORDER BY disaster_days DESC, city;                           -- 按灾害频率降序

SELECT * FROM ads_disaster_pattern LIMIT 10;
