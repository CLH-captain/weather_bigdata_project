"""根据已清洗的 weather_data / air_quality_data 生成行业指数（连续计分，区分度更高）。"""
import argparse
import os
import sys

import pymysql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import pymysql_config

# 农业 / 航空：连续加权（0–100）；灾害风险：分级 + 降水微调（越高风险越大）
INDUSTRY_SQL = """
    INSERT INTO industry_index (city, date, agriculture_index, aviation_index, disaster_risk_index)
    SELECT
        w.city,
        w.date,
        ROUND(GREATEST(0, LEAST(100,
            GREATEST(0, 100 - ABS(COALESCE(w.max_temp, 20) - 22) * 4.0) * 0.38 +
            GREATEST(0, 100 - ABS(COALESCE(w.humidity, 60) - 58) * 2.0) * 0.32 +
            (CASE
                WHEN COALESCE(w.precipitation, 0) BETWEEN 2 AND 18
                    THEN GREATEST(20, 92 - ABS(w.precipitation - 9) * 4.2)
                WHEN COALESCE(w.precipitation, 0) = 0 THEN 62
                WHEN w.precipitation < 2 THEN 48
                WHEN w.precipitation <= 35
                    THEN GREATEST(12, 48 - (w.precipitation - 18) * 1.5)
                ELSE GREATEST(5, 22 - (w.precipitation - 35) * 0.6)
            END) * 0.30
        )), 1) AS agriculture_index,
        ROUND(GREATEST(0, LEAST(100,
            (CASE
                WHEN COALESCE(w.wind_speed_ms,
                    CASE
                        WHEN w.wind_level LIKE '%%1%%' THEN 3
                        WHEN w.wind_level LIKE '%%2%%' THEN 5
                        WHEN w.wind_level LIKE '%%3%%' THEN 8
                        WHEN w.wind_level LIKE '%%4%%' THEN 12
                        WHEN w.wind_level LIKE '%%5%%' THEN 18
                        WHEN w.wind_level LIKE '%%6%%' THEN 24
                        ELSE 10
                    END
                ) BETWEEN 4 AND 14
                    THEN GREATEST(55, 92 - ABS(COALESCE(w.wind_speed_ms, 10) - 9) * 4.2)
                WHEN COALESCE(w.wind_speed_ms, 10) < 4
                    THEN GREATEST(25, 68 - (4 - COALESCE(w.wind_speed_ms, 3)) * 10)
                ELSE GREATEST(8, 62 - (COALESCE(w.wind_speed_ms, 15) - 14) * 4.5)
            END) * 0.50 +
            GREATEST(0, LEAST(100, 96 - GREATEST(0, COALESCE(a.aqi, 80) - 25) * 0.95)) * 0.50
        )), 1) AS aviation_index,
        ROUND(GREATEST(15, LEAST(95,
            (CASE
                WHEN w.day_weather LIKE '%%暴雨%%' OR w.day_weather LIKE '%%特大%%' THEN 88
                WHEN w.day_weather LIKE '%%冰雹%%' THEN 85
                WHEN w.day_weather LIKE '%%雷%%' THEN 74
                WHEN w.day_weather LIKE '%%大雨%%' THEN 66
                WHEN w.day_weather LIKE '%%雾%%' THEN 48
                WHEN w.day_weather LIKE '%%霾%%' THEN 52
                WHEN COALESCE(w.precipitation, 0) >= 25 THEN 58
                WHEN COALESCE(w.precipitation, 0) > 0 THEN 38
                ELSE 22
            END) + LEAST(12, COALESCE(w.precipitation, 0) * 0.35)
        )), 1) AS disaster_risk_index
    FROM weather_data w
    LEFT JOIN air_quality_data a ON w.city = a.city AND w.date = a.date
    WHERE NOT EXISTS (
        SELECT 1 FROM industry_index i WHERE i.city = w.city AND i.date = w.date
    )
"""


def main():
    parser = argparse.ArgumentParser(description='生成 industry_index 衍生表')
    parser.add_argument(
        '--rebuild',
        action='store_true',
        help='清空 industry_index 后按新计分规则全量重算',
    )
    args = parser.parse_args()

    conn = pymysql.connect(**pymysql_config())
    cursor = conn.cursor()
    if args.rebuild:
        print('清空 industry_index ...')
        cursor.execute('TRUNCATE TABLE industry_index')
    print('生成 industry_index（连续计分规则）...')
    cursor.execute(INDUSTRY_SQL)
    print(f'   写入 {cursor.rowcount} 行')
    conn.commit()
    cursor.close()
    conn.close()
    print('完成')


if __name__ == '__main__':
    main()
